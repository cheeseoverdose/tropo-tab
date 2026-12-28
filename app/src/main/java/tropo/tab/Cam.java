package tropo.tab;

import android.Manifest;
import android.content.Context;
import android.graphics.Bitmap;
import android.graphics.SurfaceTexture;
import android.hardware.Camera;
import android.opengl.EGL14;
import android.opengl.EGLConfig;
import android.opengl.EGLContext;
import android.opengl.EGLDisplay;
import android.opengl.EGLSurface;
import android.opengl.GLES11Ext;
import android.opengl.GLES20;
import android.os.Handler;
import android.os.HandlerThread;
import android.view.Surface;
import android.view.WindowManager;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.FloatBuffer;
import java.util.List;

/**
 * The tablet's camera for the panel's Camera page: a photo, or what it sees now, one small JPEG after another. Android's first
 * camera interface, which every tablet still has: one kind of call from Android 7 on. Python has one of these at a time
 * (tropotab/camera.py), as the Pi has one program at its camera.
 *
 * What it sees comes by way of the graphics chip, as in any camera app, not as the bytes Android offers for it: those came in
 * stripes on the Galaxy Tab A with LineageOS, where Android takes a row of 800 dots to be 832 bytes long and the camera
 * writes 800 (and the like for how many rows there are).
 */
@SuppressWarnings("deprecation")
public final class Cam {
    private static final int LIVE = 640;        // the live view's longer side: as many dots as the page shows it on
    private final HandlerThread thread = new HandlerThread("camera");
    private final Object lock = new Object();
    private final Context context;
    private final int id;
    private final boolean front;
    private Camera camera;
    private Glass glass;
    private int width, height;
    private int count, given = -1;              // the pictures come so far, and the last of them that was given out
    private int asked = -1;                     // how the next one is to be turned: somebody waits for it. -1: nobody
    private Bitmap sheet, picture;
    private String error;
    private byte[] photo;
    private boolean focused;

    /** How many cameras there are, and which of them looks away from the screen, or at who holds it: -1 for none */
    public static int find(boolean front) {
        Camera.CameraInfo i = new Camera.CameraInfo();
        for (int k = 0; k < Camera.getNumberOfCameras(); k++) {
            Camera.getCameraInfo(k, i);
            if ((i.facing == Camera.CameraInfo.CAMERA_FACING_FRONT) == front) return k;
        }
        return -1;
    }

    /** The camera opened, with pictures about so wide for the live view (4 by 3) and a photo at least so wide */
    public Cam(Context c, int id, int live, int still) throws IOException {
        context = c;
        this.id = id;
        if (!Tablet.may(c, Manifest.permission.CAMERA)) throw new IOException("Tropo Tab isn't allowed to use the camera");
        Camera.CameraInfo i = new Camera.CameraInfo();
        Camera.getCameraInfo(id, i);
        front = i.facing == Camera.CameraInfo.CAMERA_FACING_FRONT;
        thread.start();
        final Throwable[] why = new Throwable[1];
        on(() -> {
            try {
                glass = new Glass();
                camera = Camera.open(id);
                set(live, still);
            } catch (IOException | RuntimeException e) {
                why[0] = e;
            }
        });
        if (why[0] != null || camera == null) {
            close();
            String m = why[0] == null ? null : why[0].getMessage();
            throw new IOException(m == null ? "Android didn't open the camera: is another app using it?" : m);
        }
    }

    /** On the camera's own thread, where its answers come too; waits for it */
    private void on(Runnable r) throws IOException {
        final boolean[] done = new boolean[1];
        new Handler(thread.getLooper()).post(() -> {
            try {
                r.run();
            } finally {
                synchronized (done) {
                    done[0] = true;
                    done.notifyAll();
                }
            }
        });
        synchronized (done) {
            long end = System.nanoTime() + 15000000000L;
            while (!done[0]) {
                long left = (end - System.nanoTime()) / 1000000L;
                if (left <= 0) throw new IOException("The camera didn't answer");
                try {
                    done.wait(left);
                } catch (InterruptedException e) {
                    throw new IOException("Stopped");
                }
            }
        }
    }

    private static boolean fourByThree(Camera.Size s) {         // as an SSTV picture is
        return Math.abs(s.width * 3 - s.height * 4) < s.width / 8;
    }

    /** A photo's size: 4 by 3, so wide at least, the nearest to that */
    private static Camera.Size still(List<Camera.Size> all, int width) {
        Camera.Size best = null;
        for (Camera.Size s : all) {
            if (best == null || (fourByThree(s) != fourByThree(best) ? fourByThree(s)
                    : (s.width >= width) != (best.width >= width) ? s.width >= width
                    : Math.abs(s.width - width) < Math.abs(best.width - width))) best = s;
        }
        return best;
    }

    /** How little there is to disagree about in where such a picture's rows begin and how many there are, whatever each of the
     *  makers of a tablet rounds them up to: 0 nothing, 1 only how many, 2 both */
    private static int odd(Camera.Size s) {
        return s.width % 128 != 0 ? 2 : (s.height + 31) / 32 * 32 == (s.height + 63) / 64 * 64 ? 0 : 1;
    }

    /** The live view's: 4 by 3, of the plainest sort there is, about so wide */
    private static Camera.Size live(List<Camera.Size> all, int width) {
        Camera.Size best = null;
        for (Camera.Size s : all) {
            if (s.width < 320 || s.width > 1280) continue;
            if (best == null || (fourByThree(s) != fourByThree(best) ? fourByThree(s) : odd(s) != odd(best) ? odd(s) < odd(best)
                    : Math.abs(s.width - width) < Math.abs(best.width - width))) best = s;
        }
        return best;
    }

    private void set(int live, int still) throws IOException {
        Camera.Parameters p = camera.getParameters();
        Camera.Size v = live(p.getSupportedPreviewSizes(), live), s = still(p.getSupportedPictureSizes(), still);
        if (v != null) p.setPreviewSize(v.width, v.height);
        if (s != null) p.setPictureSize(s.width, s.height);
        p.setJpegQuality(92);
        List<String> f = p.getSupportedFocusModes();
        if (f != null && f.contains(Camera.Parameters.FOCUS_MODE_CONTINUOUS_PICTURE))
            p.setFocusMode(Camera.Parameters.FOCUS_MODE_CONTINUOUS_PICTURE);
        else if (f != null && f.contains(Camera.Parameters.FOCUS_MODE_AUTO)) p.setFocusMode(Camera.Parameters.FOCUS_MODE_AUTO);
        List<String> flash = p.getSupportedFlashModes();
        if (flash != null && flash.contains(Camera.Parameters.FLASH_MODE_OFF)) p.setFlashMode(Camera.Parameters.FLASH_MODE_OFF);
        p.setRotation(turn());
        camera.setParameters(p);
        Camera.Size is = camera.getParameters().getPreviewSize();
        width = is.width;
        height = is.height;
        camera.setErrorCallback((code, c) -> {
            synchronized (lock) {
                error = code == 100 ? "Android's camera service restarted" : "The camera stopped (" + code + ")";
                lock.notifyAll();
            }
        });
        glass.from.setOnFrameAvailableListener(t -> {
            int by;
            try {
                t.updateTexImage();
            } catch (RuntimeException e) {      // it is being closed
                return;
            }
            synchronized (lock) {
                count++;
                by = asked;
                asked = -1;
                lock.notifyAll();
            }
            if (by >= 0) give(by);
        }, new Handler(thread.getLooper()));
        camera.setPreviewTexture(glass.from);
        camera.startPreview();
    }

    /** How far a picture is to be turned to the right to stand upright, the way the tablet is held now */
    public int turn() {
        Camera.CameraInfo i = new Camera.CameraInfo();
        Camera.getCameraInfo(id, i);
        WindowManager w = (WindowManager) context.getSystemService(Context.WINDOW_SERVICE);
        int r = w == null ? 0 : w.getDefaultDisplay().getRotation();
        int held = r == Surface.ROTATION_90 ? 90 : r == Surface.ROTATION_180 ? 180 : r == Surface.ROTATION_270 ? 270 : 0;
        return front ? (i.orientation + held) % 360 : (i.orientation - held + 360) % 360;
    }

    /** (On the camera's thread) the picture that came last, for who waits for one */
    private void give(int by) {
        if (glass == null) return;              // it has been closed
        int w = Math.min(width, LIVE), h = height * w / width;
        boolean lies = by % 180 == 0;
        int across = lies ? w : h, down = lies ? h : w;
        String wrong = null;
        try {
            if (sheet == null || sheet.getWidth() != across || sheet.getHeight() != down)
                sheet = Bitmap.createBitmap(across, down, Bitmap.Config.ARGB_8888);
            glass.draw(sheet, by, front);
        } catch (RuntimeException e) {
            wrong = "The camera's picture couldn't be drawn: " + e.getMessage();
        }
        synchronized (lock) {
            given = count;
            if (wrong == null) picture = sheet;
            else error = wrong;
            lock.notifyAll();
        }
    }

    /**
     * What the camera sees now as a JPEG, other than the one before: null when none came within so many ms. The front camera's is
     * the way round one sees oneself in a mirror, as every camera app has it; its photo isn't
     */
    public byte[] live(int ms, int quality) throws IOException {
        int by = turn();
        Bitmap b;
        long end = System.nanoTime() + ms * 1000000L;
        synchronized (lock) {
            picture = null;
        }
        on(() -> {
            boolean fresh;
            synchronized (lock) {
                fresh = count != given && count > 0;
                asked = fresh ? -1 : by;
            }
            if (fresh) give(by);
        });
        synchronized (lock) {
            while (picture == null && error == null) {
                long left = (end - System.nanoTime()) / 1000000L;
                try {
                    if (left > 0) lock.wait(left);
                } catch (InterruptedException e) {
                    left = 0;
                }
                if (left <= 0) {
                    asked = -1;
                    return null;
                }
            }
            if (error != null) throw new IOException(error);
            b = picture;
        }
        ByteArrayOutputStream o = new ByteArrayOutputStream(1 << 16);
        b.compress(Bitmap.CompressFormat.JPEG, quality, o);
        return o.toByteArray();
    }

    /** A photo: a JPEG (its EXIF says how it is to be turned, or it is turned already). The live view goes on after */
    public byte[] photo() throws IOException {
        synchronized (lock) {
            photo = null;
            focused = false;
        }
        settle(1200);
        on(() -> {
            String mode = camera.getParameters().getFocusMode();
            if (Camera.Parameters.FOCUS_MODE_AUTO.equals(mode) || Camera.Parameters.FOCUS_MODE_CONTINUOUS_PICTURE.equals(mode)) {
                camera.autoFocus((ok, c) -> {
                    synchronized (lock) {
                        focused = true;
                        lock.notifyAll();
                    }
                });
            } else {
                focused = true;
            }
        });
        synchronized (lock) {
            until(3000, () -> focused);
        }
        final String[] why = new String[1];
        on(() -> {
            try {
                Camera.Parameters p = camera.getParameters();
                p.setRotation(turn());
                camera.setParameters(p);
                camera.takePicture(null, null, (data, c) -> {
                    synchronized (lock) {
                        photo = data;
                        lock.notifyAll();
                    }
                    try {
                        c.startPreview();
                        c.cancelAutoFocus();        // (one that focuses by itself goes on doing so)
                    } catch (RuntimeException e) {
                        // it is closed next, then
                    }
                });
            } catch (RuntimeException e) {
                why[0] = e.getMessage() == null ? "The camera took no photo" : e.getMessage();
            }
        });
        if (why[0] != null) throw new IOException(why[0]);
        synchronized (lock) {
            until(10000, () -> photo != null);
            if (photo == null) throw new IOException(error == null ? "No photo came from the camera" : error);
            return photo;
        }
    }

    private interface Is {
        boolean so();
    }

    /** (With the lock) waits for something, so many ms at most, or till the camera fails */
    private void until(int ms, Is what) {
        long end = System.nanoTime() + ms * 1000000L;
        while (!what.so() && error == null) {
            long left = (end - System.nanoTime()) / 1000000L;
            if (left <= 0) return;
            try {
                lock.wait(left);
            } catch (InterruptedException e) {
                return;
            }
        }
    }

    /** A camera just opened gets this long to find the light it has */
    private void settle(int ms) {
        synchronized (lock) {
            until(ms, () -> count >= 12);
        }
    }

    public void close() {
        try {
            on(() -> {
                Camera c = camera;
                camera = null;
                if (c != null) {
                    try {
                        c.stopPreview();
                    } catch (RuntimeException e) {
                        // it has failed: closed all the same
                    }
                    c.release();
                }
                if (glass != null) glass.close();
                glass = null;
            });
        } catch (IOException e) {
            // it doesn't answer: Android takes it back with the process
        }
        thread.quitSafely();
    }

    /** The graphics chip's side, all of it on the camera's thread: the camera's pictures come to it as a texture (from), and are
     *  drawn from there upright, as big as they are wanted */
    private static final class Glass {
        private static final int MOST = 1280;
        private static final String CORNERS = "attribute vec2 at, of; uniform mat4 m; varying vec2 v;\n"
                + "void main() { gl_Position = vec4(at, 0., 1.); v = (m * vec4(of, 0., 1.)).xy; }";
        private static final String DOTS = "#extension GL_OES_EGL_image_external : require\n"
                + "#ifdef GL_FRAGMENT_PRECISION_HIGH\nprecision highp float;\n#else\nprecision mediump float;\n#endif\n"
                + "uniform samplerExternalOES s; varying vec2 v;\n"
                + "void main() { gl_FragColor = vec4(texture2D(s, v).rgb, 1.); }";
        SurfaceTexture from;
        private EGLDisplay display = EGL14.EGL_NO_DISPLAY;
        private EGLContext gl = EGL14.EGL_NO_CONTEXT;
        private EGLSurface paper = EGL14.EGL_NO_SURFACE;
        private int program, texture;
        private ByteBuffer dots;
        private final FloatBuffer corners = ByteBuffer.allocateDirect(4 * 16).order(ByteOrder.nativeOrder()).asFloatBuffer();
        private final float[] m = new float[16];

        Glass() throws IOException {
            try {
                display = EGL14.eglGetDisplay(EGL14.EGL_DEFAULT_DISPLAY);
                int[] n = new int[2];
                check(display != EGL14.EGL_NO_DISPLAY && EGL14.eglInitialize(display, n, 0, n, 1), "eglInitialize");
                EGLConfig[] c = new EGLConfig[1];
                int[] want = {EGL14.EGL_RENDERABLE_TYPE, EGL14.EGL_OPENGL_ES2_BIT, EGL14.EGL_SURFACE_TYPE, EGL14.EGL_PBUFFER_BIT,
                        EGL14.EGL_RED_SIZE, 8, EGL14.EGL_GREEN_SIZE, 8, EGL14.EGL_BLUE_SIZE, 8, EGL14.EGL_ALPHA_SIZE, 8, EGL14.EGL_NONE};
                check(EGL14.eglChooseConfig(display, want, 0, c, 0, 1, n, 0) && n[0] > 0, "eglChooseConfig");
                gl = EGL14.eglCreateContext(display, c[0], EGL14.EGL_NO_CONTEXT, new int[] {EGL14.EGL_CONTEXT_CLIENT_VERSION, 2, EGL14.EGL_NONE}, 0);
                check(gl != null && gl != EGL14.EGL_NO_CONTEXT, "eglCreateContext");
                paper = EGL14.eglCreatePbufferSurface(display, c[0], new int[] {EGL14.EGL_WIDTH, MOST, EGL14.EGL_HEIGHT, MOST, EGL14.EGL_NONE}, 0);
                check(paper != null && paper != EGL14.EGL_NO_SURFACE, "eglCreatePbufferSurface");
                check(EGL14.eglMakeCurrent(display, paper, paper, gl), "eglMakeCurrent");
                program = GLES20.glCreateProgram();
                GLES20.glAttachShader(program, shader(GLES20.GL_VERTEX_SHADER, CORNERS));
                GLES20.glAttachShader(program, shader(GLES20.GL_FRAGMENT_SHADER, DOTS));
                GLES20.glBindAttribLocation(program, 0, "at");
                GLES20.glBindAttribLocation(program, 1, "of");
                GLES20.glLinkProgram(program);
                GLES20.glGetProgramiv(program, GLES20.GL_LINK_STATUS, n, 0);
                check(n[0] != 0, "glLinkProgram: " + GLES20.glGetProgramInfoLog(program));
                GLES20.glGenTextures(1, n, 0);
                texture = n[0];
                int t = GLES11Ext.GL_TEXTURE_EXTERNAL_OES;
                GLES20.glBindTexture(t, texture);
                GLES20.glTexParameteri(t, GLES20.GL_TEXTURE_MIN_FILTER, GLES20.GL_LINEAR);
                GLES20.glTexParameteri(t, GLES20.GL_TEXTURE_MAG_FILTER, GLES20.GL_LINEAR);
                GLES20.glTexParameteri(t, GLES20.GL_TEXTURE_WRAP_S, GLES20.GL_CLAMP_TO_EDGE);
                GLES20.glTexParameteri(t, GLES20.GL_TEXTURE_WRAP_T, GLES20.GL_CLAMP_TO_EDGE);
                from = new SurfaceTexture(texture);
            } catch (IOException | RuntimeException e) {
                close();
                throw e;
            }
        }

        private static void check(boolean ok, String what) throws IOException {
            if (!ok) throw new IOException("The tablet's graphics didn't start for the camera (" + what + ", " + EGL14.eglGetError() + ")");
        }

        private static int shader(int kind, String text) throws IOException {
            int s = GLES20.glCreateShader(kind);
            int[] ok = new int[1];
            GLES20.glShaderSource(s, text);
            GLES20.glCompileShader(s);
            GLES20.glGetShaderiv(s, GLES20.GL_COMPILE_STATUS, ok, 0);
            check(ok[0] != 0, "glCompileShader: " + GLES20.glGetShaderInfoLog(s));
            return s;
        }

        /** The picture that came last, filling into: turned to the right by quarters (by), and then, for mirror, left for right */
        void draw(Bitmap into, int by, boolean mirror) {
            from.getTransformMatrix(m);
            // Android turns the front camera's left for right by itself: known by this (its own way up is upside down to the chip)
            boolean turned = m[0] * m[5] - m[1] * m[4] > 0;
            corners.clear();
            for (int k = 0; k < 4; k++) {
                float a = k & 1, d = k >> 1;                    // a corner of what is drawn: across, and down from its top
                float x = mirror ? 1 - a : a, y = d, was = x;   // where that is in the camera's own picture
                if (by == 90) {
                    x = y;
                    y = 1 - was;
                } else if (by == 180) {
                    x = 1 - x;
                    y = 1 - y;
                } else if (by == 270) {
                    x = 1 - y;
                    y = was;
                }
                if (turned) x = 1 - x;
                corners.put(2 * a - 1).put(2 * d - 1).put(x).put(1 - y);        // (it is read from the bottom up: drawn upside down)
            }
            int w = into.getWidth(), h = into.getHeight();
            GLES20.glViewport(0, 0, w, h);
            GLES20.glUseProgram(program);
            GLES20.glActiveTexture(GLES20.GL_TEXTURE0);
            GLES20.glBindTexture(GLES11Ext.GL_TEXTURE_EXTERNAL_OES, texture);
            GLES20.glUniform1i(GLES20.glGetUniformLocation(program, "s"), 0);
            GLES20.glUniformMatrix4fv(GLES20.glGetUniformLocation(program, "m"), 1, false, m, 0);
            corners.position(0);
            GLES20.glVertexAttribPointer(0, 2, GLES20.GL_FLOAT, false, 16, corners);
            GLES20.glEnableVertexAttribArray(0);
            corners.position(2);
            GLES20.glVertexAttribPointer(1, 2, GLES20.GL_FLOAT, false, 16, corners);
            GLES20.glEnableVertexAttribArray(1);
            GLES20.glDrawArrays(GLES20.GL_TRIANGLE_STRIP, 0, 4);
            if (dots == null || dots.capacity() != w * h * 4) dots = ByteBuffer.allocateDirect(w * h * 4).order(ByteOrder.nativeOrder());
            dots.rewind();
            GLES20.glReadPixels(0, 0, w, h, GLES20.GL_RGBA, GLES20.GL_UNSIGNED_BYTE, dots);
            dots.rewind();
            into.copyPixelsFromBuffer(dots);
        }

        void close() {
            if (from != null) from.release();
            from = null;
            if (display == EGL14.EGL_NO_DISPLAY) return;
            EGL14.eglMakeCurrent(display, EGL14.EGL_NO_SURFACE, EGL14.EGL_NO_SURFACE, EGL14.EGL_NO_CONTEXT);
            if (paper != null && paper != EGL14.EGL_NO_SURFACE) EGL14.eglDestroySurface(display, paper);
            if (gl != null && gl != EGL14.EGL_NO_CONTEXT) EGL14.eglDestroyContext(display, gl);     // its texture and program with it
            EGL14.eglReleaseThread();
            EGL14.eglTerminate(display);        // (counted: the page's own graphics stay)
            display = EGL14.EGL_NO_DISPLAY;
        }
    }
}
