package tropo.tab;

import android.Manifest;
import android.content.Context;
import android.graphics.ImageFormat;
import android.graphics.Rect;
import android.graphics.SurfaceTexture;
import android.graphics.YuvImage;
import android.hardware.Camera;
import android.os.Handler;
import android.os.HandlerThread;
import android.view.Surface;
import android.view.WindowManager;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.util.List;

/**
 * The tablet's camera for the panel's Camera page: a photo, or what it sees now, one small JPEG after another. Android's first
 * camera interface, which every tablet still has: one kind of call from Android 7 on. Python has one of these at a time
 * (tropotab/camera.py), as the Pi has one program at its camera.
 */
@SuppressWarnings("deprecation")
public final class Cam {
    private final HandlerThread thread = new HandlerThread("camera");
    private final Object lock = new Object();
    private final Context context;
    private final int id;
    private Camera camera;
    private SurfaceTexture nowhere;
    private byte[] frame;
    private int width, height, count;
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
        thread.start();
        final Throwable[] why = new Throwable[1];
        on(() -> {
            try {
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

    private static Camera.Size nearest(List<Camera.Size> all, int width, boolean least) {
        Camera.Size best = null;
        for (Camera.Size s : all) {
            boolean shape = Math.abs(s.width * 3 - s.height * 4) < s.width / 8;     // 4 by 3, as an SSTV picture is
            if (best == null) {
                best = s;
                continue;
            }
            boolean had = Math.abs(best.width * 3 - best.height * 4) < best.width / 8;
            if (shape != had) {
                if (shape) best = s;
            } else if (least && (s.width >= width) != (best.width >= width)) {
                if (s.width >= width) best = s;
            } else if (Math.abs(s.width - width) < Math.abs(best.width - width)) {
                best = s;
            }
        }
        return best;
    }

    private void set(int live, int still) throws IOException {
        Camera.Parameters p = camera.getParameters();
        Camera.Size v = nearest(p.getSupportedPreviewSizes(), live, false), s = nearest(p.getSupportedPictureSizes(), still, true);
        if (v != null) p.setPreviewSize(v.width, v.height);
        if (s != null) p.setPictureSize(s.width, s.height);
        p.setPreviewFormat(ImageFormat.NV21);
        p.setPictureFormat(ImageFormat.JPEG);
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
        nowhere = new SurfaceTexture(0);            // the pictures come to us: no screen has them
        camera.setPreviewTexture(nowhere);
        int size = width * height * 3 / 2;
        for (int k = 0; k < 2; k++) camera.addCallbackBuffer(new byte[size]);
        camera.setPreviewCallbackWithBuffer((data, c) -> {
            synchronized (lock) {
                byte[] was = frame;
                frame = data;
                count++;
                if (was != null) c.addCallbackBuffer(was);
                lock.notifyAll();
            }
        });
        camera.startPreview();
    }

    /** How far a picture is to be turned to the right to stand upright, the way the tablet is held now */
    public int turn() {
        Camera.CameraInfo i = new Camera.CameraInfo();
        Camera.getCameraInfo(id, i);
        WindowManager w = (WindowManager) context.getSystemService(Context.WINDOW_SERVICE);
        int r = w == null ? 0 : w.getDefaultDisplay().getRotation();
        int held = r == Surface.ROTATION_90 ? 90 : r == Surface.ROTATION_180 ? 180 : r == Surface.ROTATION_270 ? 270 : 0;
        return i.facing == Camera.CameraInfo.CAMERA_FACING_FRONT ? (i.orientation + held) % 360 : (i.orientation - held + 360) % 360;
    }

    /** What the camera sees now as a JPEG, other than the one before: null when none came within so many ms */
    public byte[] live(int ms, int quality) throws IOException {
        byte[] nv21 = null;
        long end = System.nanoTime() + ms * 1000000L;
        synchronized (lock) {
            int from = count;
            while (count == from && error == null) {
                long left = (end - System.nanoTime()) / 1000000L;
                if (left <= 0) return null;
                try {
                    lock.wait(left);
                } catch (InterruptedException e) {
                    return null;
                }
            }
            if (error != null) throw new IOException(error);
            nv21 = frame.clone();
        }
        int by = turn(), w = by % 180 == 0 ? width : height, h = by % 180 == 0 ? height : width;
        ByteArrayOutputStream o = new ByteArrayOutputStream(1 << 16);
        new YuvImage(turned(nv21, width, height, by), ImageFormat.NV21, w, h, null).compressToJpeg(new Rect(0, 0, w, h), quality, o);
        return o.toByteArray();
    }

    /** An NV21 picture turned to the right by quarters: its light first, then its colours, two bytes for four dots */
    static byte[] turned(byte[] in, int w, int h, int by) {
        if (by == 0) return in;
        byte[] out = new byte[in.length];
        int at = 0, all = w * h;
        if (by == 180) {
            for (int i = all - 1; i >= 0; i--) out[at++] = in[i];
            for (int i = all * 3 / 2 - 2; i >= all; i -= 2) {
                out[at++] = in[i];
                out[at++] = in[i + 1];
            }
            return out;
        }
        for (int k = 0; k < w; k++) {
            int x = by == 90 ? k : w - 1 - k;
            for (int j = 0; j < h; j++) out[at++] = in[(by == 90 ? h - 1 - j : j) * w + x];
        }
        for (int k = 0; k < w / 2; k++) {
            int x = 2 * (by == 90 ? k : w / 2 - 1 - k);
            for (int j = 0; j < h / 2; j++) {
                int i = all + (by == 90 ? h / 2 - 1 - j : j) * w + x;
                out[at++] = in[i];
                out[at++] = in[i + 1];
            }
        }
        return out;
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
            long end = System.nanoTime() + ms * 1000000L;
            while (count < 12 && error == null && System.nanoTime() < end) {
                try {
                    lock.wait(100);
                } catch (InterruptedException e) {
                    return;
                }
            }
        }
    }

    public void close() {
        try {
            on(() -> {
                Camera c = camera;
                camera = null;
                if (c == null) return;
                try {
                    c.setPreviewCallbackWithBuffer(null);
                    c.stopPreview();
                } catch (RuntimeException e) {
                    // it has failed: closed all the same
                }
                c.release();
                if (nowhere != null) nowhere.release();
            });
        } catch (IOException e) {
            // it doesn't answer: Android takes it back with the process
        }
        thread.quitSafely();
    }
}
