package tropo.tab;

import android.annotation.SuppressLint;
import android.app.Activity;
import android.content.Context;
import android.content.Intent;
import android.graphics.Bitmap;
import android.graphics.Canvas;
import android.hardware.display.DisplayManager;
import android.hardware.display.VirtualDisplay;
import android.media.MediaRecorder;
import android.media.projection.MediaProjection;
import android.media.projection.MediaProjectionConfig;
import android.media.projection.MediaProjectionManager;
import android.os.Build;
import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;
import android.util.DisplayMetrics;
import android.view.PixelCopy;
import android.view.View;
import android.view.WindowManager;

import org.json.JSONException;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.OutputStream;
import java.text.SimpleDateFormat;
import java.util.Date;
import java.util.Locale;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;

/**
 * What the screen shows, as a picture or as a film, into data/screen (tropotab/screen.py lists them). A film is of the whole
 * screen, whatever is on it, with the microphone or without. Android asks each time whether it may: that is its own question,
 * and no app can answer it by itself.
 */
public final class Recorder {
    private static final int LONGEST = 1920;                // the longer side of a film at most
    private static final long SPARE = 300L << 20;           // so much room is left on the tablet
    private static MediaProjection projection;
    private static VirtualDisplay display;
    private static MediaRecorder recorder;
    private static File file;
    private static long since;
    private static String error, last;

    private Recorder() {
    }

    private static File folder(Context c) {
        File f = new File(c.getFilesDir(), "data/screen");
        f.mkdirs();
        return f;
    }

    private static File next(Context c, String what, String end) {
        return new File(folder(c), what + " " + new SimpleDateFormat("yyyy-MM-dd HH.mm.ss", Locale.ROOT).format(new Date()) + end);
    }

    /** Android's question whether the screen may be recorded: the answer comes to the window that asks */
    static Intent question(Context c) {
        MediaProjectionManager m = (MediaProjectionManager) c.getSystemService(Context.MEDIA_PROJECTION_SERVICE);
        if (m == null) return null;
        // (from Android 14 on it could be one app's window alone: here it is always all of the screen)
        return Build.VERSION.SDK_INT >= 34 ? m.createScreenCaptureIntent(MediaProjectionConfig.createConfigForDefaultDisplay()) : m.createScreenCaptureIntent();
    }

    /** The answer: a film begins, or it says why not */
    static synchronized void begin(Context c, int code, Intent data, boolean voice) {
        error = last = null;
        if (recorder != null) return;
        if (code != Activity.RESULT_OK || data == null) return;                 // (it was told no: that is no error)
        try {
            long room = folder(c).getUsableSpace() - SPARE;
            if (room < 20L << 20) throw new IOException("There is too little room on the tablet for a recording");
            WindowManager w = (WindowManager) c.getSystemService(Context.WINDOW_SERVICE);
            DisplayMetrics d = new DisplayMetrics();
            w.getDefaultDisplay().getRealMetrics(d);
            file = next(c, "Screen", ".mp4.part");
            IOException why = null;
            int wide = 0, high = 0;
            // (a chip that can't make a film as large as the screen can make a smaller one)
            for (double by : new double[] {1, 0.75, 0.5}) {
                by = Math.min(by, LONGEST / (double) Math.max(d.widthPixels, d.heightPixels));
                wide = (int) (d.widthPixels * by) / 16 * 16;
                high = (int) (d.heightPixels * by) / 16 * 16;
                try {
                    recorder = set(voice, wide, high, room);
                    why = null;
                    break;
                } catch (IOException | RuntimeException e) {
                    why = new IOException("This tablet can't record its screen: " + e.getMessage());
                }
            }
            if (why != null) throw why;
            MediaProjectionManager m = (MediaProjectionManager) c.getSystemService(Context.MEDIA_PROJECTION_SERVICE);
            projection = m.getMediaProjection(code, data);
            if (projection == null) throw new IOException("Android didn't give the screen");
            projection.registerCallback(new MediaProjection.Callback() {
                @Override
                public void onStop() {
                    end();                      // Android, or somebody by its own button, has ended it
                }
            }, new Handler(Looper.getMainLooper()));
            display = projection.createVirtualDisplay("Tropo", wide, high, d.densityDpi, DisplayManager.VIRTUAL_DISPLAY_FLAG_AUTO_MIRROR, recorder.getSurface(), null, null);
            recorder.start();
            since = SystemClock.elapsedRealtime();
        } catch (IOException | RuntimeException e) {
            error = e.getMessage() == null ? "The screen couldn't be recorded" : e.getMessage();
            drop();
            if (file != null) file.delete();
            file = null;
        }
    }

    private static MediaRecorder set(boolean voice, int wide, int high, long room) throws IOException {
        MediaRecorder r = new MediaRecorder();
        try {
            if (voice) r.setAudioSource(MediaRecorder.AudioSource.MIC);
            r.setVideoSource(MediaRecorder.VideoSource.SURFACE);
            r.setOutputFormat(MediaRecorder.OutputFormat.MPEG_4);
            r.setVideoEncoder(MediaRecorder.VideoEncoder.H264);
            if (voice) {
                r.setAudioEncoder(MediaRecorder.AudioEncoder.AAC);
                r.setAudioEncodingBitRate(128000);
                r.setAudioSamplingRate(44100);
            }
            r.setVideoSize(wide, high);
            r.setVideoFrameRate(30);
            r.setVideoEncodingBitRate(Math.max(2000000, wide * high * 4));
            r.setMaxFileSize(Math.min(room, 3900L << 20));
            r.setOutputFile(file.getPath());
            r.setOnInfoListener((x, what, more) -> {
                if (what == MediaRecorder.MEDIA_RECORDER_INFO_MAX_FILESIZE_REACHED) end();
            });
            r.setOnErrorListener((x, what, more) -> end());
            r.prepare();
            return r;
        } catch (IOException | RuntimeException e) {
            r.release();
            throw e;
        }
    }

    private static void drop() {
        MediaRecorder r = recorder;
        VirtualDisplay v = display;
        MediaProjection p = projection;
        recorder = null;
        display = null;
        projection = null;
        if (r != null) r.release();
        if (v != null) v.release();
        if (p != null) p.stop();
    }

    /** The film ended, and kept if there is any of it */
    static synchronized void end() {
        if (recorder == null) return;
        boolean good = true;
        try {
            recorder.stop();
        } catch (RuntimeException e) {
            good = false;                       // (it was so short that there is no picture in it)
        }
        drop();
        File f = file;
        file = null;
        if (f == null) return;
        File whole = new File(f.getParentFile(), f.getName().replace(".part", ""));
        if (good && f.length() > 0 && f.renameTo(whole)) last = whole.getName();
        else {
            f.delete();
            error = "Nothing was recorded";
        }
    }

    /** {"on", "seconds", "bytes", "last": the newest that came to an end, "error"} */
    static synchronized String state() {
        try {
            JSONObject o = new JSONObject();
            o.put("on", recorder != null);
            if (recorder != null) o.put("seconds", (SystemClock.elapsedRealtime() - since) / 1000).put("bytes", file.length());
            if (last != null) o.put("last", last);
            if (error != null) o.put("error", error);
            return o.toString();
        } catch (JSONException e) {
            return "{}";
        }
    }

    interface Took {
        void it(String name, String error);
    }

    @SuppressLint("StaticFieldLeak")                // (let go of as it stops being in front)
    private static Activity front;

    /** Which of Tropo's windows is in front; none while another app is over it */
    static synchronized void front(Activity a, boolean yes) {
        if (yes) front = a;
        else if (front == a) front = null;
    }

    /** What Tropo has on the screen now, as a JPEG no longer on a side than most (for Python: claude.py). Of Tropo's own window alone: what another app shows, the web browser
     * or Android's settings, isn't in it, and while one of those is in front there is no picture at all */
    public static byte[] glance(int most) throws IOException {
        Activity a;
        synchronized (Recorder.class) {
            a = front;
        }
        if (a == null) throw new IOException("Tropo isn't in front on the tablet");
        View v = a.getWindow().getDecorView();
        int w = v.getWidth(), h = v.getHeight();
        if (w == 0 || h == 0) throw new IOException("There is nothing on the screen");
        double k = Math.min(1, most / (double) Math.max(w, h));
        Bitmap b = Bitmap.createBitmap(Math.max(1, (int) (w * k)), Math.max(1, (int) (h * k)), Bitmap.Config.ARGB_8888);
        CountDownLatch done = new CountDownLatch(1);
        int[] how = {-1};
        new Handler(Looper.getMainLooper()).post(() -> {
            if (Build.VERSION.SDK_INT < 26) {
                Canvas c = new Canvas(b);
                c.scale((float) k, (float) k);
                v.draw(c);
                how[0] = 0;
                done.countDown();
                return;
            }
            try {
                PixelCopy.request(a.getWindow(), b, r -> {          // (0: it went well)
                    how[0] = r;
                    done.countDown();
                }, new Handler(Looper.getMainLooper()));
            } catch (IllegalArgumentException e) {
                done.countDown();
            }
        });
        try {
            if (!done.await(4, TimeUnit.SECONDS) || how[0] != 0) throw new IOException("Android gave no picture of the screen (" + how[0] + ")");
        } catch (InterruptedException e) {
            throw new IOException("Stopped");
        }
        ByteArrayOutputStream o = new ByteArrayOutputStream();
        b.compress(Bitmap.CompressFormat.JPEG, 80, o);
        b.recycle();
        return o.toByteArray();
    }

    /** A picture of the window, as it is now */
    static void picture(Activity a, Took then) {
        View v = a.getWindow().getDecorView();
        if (v.getWidth() == 0) {
            then.it(null, "There is nothing on the screen");
            return;
        }
        Bitmap b = Bitmap.createBitmap(v.getWidth(), v.getHeight(), Bitmap.Config.ARGB_8888);
        File f = next(a, "Screenshot", ".png");
        Runnable keep = () -> new Thread(() -> {
            try (OutputStream o = new FileOutputStream(f)) {
                b.compress(Bitmap.CompressFormat.PNG, 100, o);
                then.it(f.getName(), null);
            } catch (IOException e) {
                f.delete();
                then.it(null, "The screenshot wasn't kept: " + e.getMessage());
            } finally {
                b.recycle();
            }
        }, "screenshot").start();
        if (Build.VERSION.SDK_INT < 26) {
            v.draw(new Canvas(b));
            keep.run();
            return;
        }
        try {
            PixelCopy.request(a.getWindow(), b, how -> {
                if (how == PixelCopy.SUCCESS) keep.run();
                else then.it(null, "Android gave no picture of the screen (" + how + ")");
            }, new Handler(Looper.getMainLooper()));
        } catch (IllegalArgumentException e) {
            then.it(null, "There is nothing on the screen");
        }
    }
}
