package tropo.tab;

import android.Manifest;
import android.content.Context;
import android.graphics.ImageFormat;
import android.hardware.Sensor;
import android.hardware.SensorEvent;
import android.hardware.SensorEventListener;
import android.hardware.SensorManager;
import android.hardware.camera2.CameraAccessException;
import android.hardware.camera2.CameraCaptureSession;
import android.hardware.camera2.CameraCharacteristics;
import android.hardware.camera2.CameraDevice;
import android.hardware.camera2.CameraManager;
import android.hardware.camera2.CameraMetadata;
import android.hardware.camera2.CaptureRequest;
import android.hardware.camera2.CaptureResult;
import android.hardware.camera2.TotalCaptureResult;
import android.hardware.camera2.params.StreamConfigurationMap;
import android.media.Image;
import android.media.ImageReader;
import android.os.Handler;
import android.os.HandlerThread;
import android.os.SystemClock;
import android.util.Range;
import android.util.Size;
import android.util.SizeF;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.io.BufferedOutputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.OutputStream;
import java.nio.ByteBuffer;
import java.util.Arrays;

/**
 * The stars as the tablet's camera sees them, for Star fix (tropotab/starfix.py): the camera set by hand to look for as long as
 * it can, many looks laid on top of one another, and what the tilt chip felt all the while. Android's second camera interface,
 * as the first one (Cam.java) can't be told how long to look. The camera goes on looking from when this is made to when it is
 * closed, so that a look is just the next so many pictures, set as they should be from the first.
 */
public final class Stars implements SensorEventListener {
    private static final int KEEP = 1 << 15;                // readings of the tilt chip kept: more than two minutes of them
    private final HandlerThread thread = new HandlerThread("stars");
    private final Object lock = new Object();
    private final Context context;
    private final CameraCharacteristics can;
    private final boolean manual;
    private final int width, height;
    private final Handler hand;
    private final SensorManager sensors;
    private final long[] when = new long[KEEP];             // elapsedRealtimeNanos
    private final float[] felt = new float[KEEP * 3];
    private int readings;
    private long lag = Long.MIN_VALUE;                      // the tilt chip's clock to elapsedRealtimeNanos: 0 where it goes by that, as it should
    private CameraDevice camera;
    private CameraCaptureSession session;
    private ImageReader reader;
    private String error;
    private boolean closed;
    // How it is set, and what the last picture says of itself
    private long exposure;
    private int iso;
    private float focus;
    private long tookNs;
    private int tookIso, waited;                            // waited: pictures passed over since it was set, as they said they were taken otherwise
    private long shift;                                     // the camera's clock to elapsedRealtimeNanos, once it is known
    private boolean shifted;
    // The look that is going on
    private char[] sum;
    private byte[] row;
    private int wanted, got, stride, rows;                  // rows: how long each row is in memory, where Android says it wrong
    private long after, first, last, middles, light, soonest;       // soonest: how long after its time a picture came, at least
    private boolean ends;                                   // the camera's times are when a look ended, not when it began

    // --- What there is ------------------------------------------------------------------------------------------------------------

    private static boolean has(int[] all, int what) {
        if (all != null) for (int v : all) if (v == what) return true;
        return false;
    }

    /** The largest picture of the plain sort (YUV), in the shape of the whole sensor */
    private static Size largest(CameraCharacteristics k) {
        StreamConfigurationMap m = k.get(CameraCharacteristics.SCALER_STREAM_CONFIGURATION_MAP);
        Size[] all = m == null ? null : m.getOutputSizes(ImageFormat.YUV_420_888);
        Size best = null;
        if (all != null) for (Size s : all) if (best == null || (long) s.getWidth() * s.getHeight() > (long) best.getWidth() * best.getHeight()) best = s;
        return best;
    }

    private static boolean manual(CameraCharacteristics k) {
        return has(k.get(CameraCharacteristics.REQUEST_AVAILABLE_CAPABILITIES), CameraMetadata.REQUEST_AVAILABLE_CAPABILITIES_MANUAL_SENSOR)
                && k.get(CameraCharacteristics.SENSOR_INFO_EXPOSURE_TIME_RANGE) != null && k.get(CameraCharacteristics.SENSOR_INFO_SENSITIVITY_RANGE) != null;
    }

    /** Each camera and what it can do: [{"id", "front", "manual", "w", "h", "exp": [ns, ns], "iso": [least, most], "focal": mm, "wide": mm, ...}] */
    public static String cameras(Context c) throws IOException {
        JSONArray all = new JSONArray();
        try {
            CameraManager m = (CameraManager) c.getSystemService(Context.CAMERA_SERVICE);
            if (m == null) return "[]";
            for (String id : m.getCameraIdList()) {
                CameraCharacteristics k = m.getCameraCharacteristics(id);
                Integer facing = k.get(CameraCharacteristics.LENS_FACING), turn = k.get(CameraCharacteristics.SENSOR_ORIENTATION), level = k.get(CameraCharacteristics.INFO_SUPPORTED_HARDWARE_LEVEL);
                Size s = largest(k), array = k.get(CameraCharacteristics.SENSOR_INFO_PIXEL_ARRAY_SIZE);
                if (s == null || facing == null || facing == CameraMetadata.LENS_FACING_EXTERNAL) continue;
                Range<Long> exp = k.get(CameraCharacteristics.SENSOR_INFO_EXPOSURE_TIME_RANGE);
                Range<Integer> sens = k.get(CameraCharacteristics.SENSOR_INFO_SENSITIVITY_RANGE);
                Integer analog = k.get(CameraCharacteristics.SENSOR_MAX_ANALOG_SENSITIVITY);
                float[] focal = k.get(CameraCharacteristics.LENS_INFO_AVAILABLE_FOCAL_LENGTHS);
                SizeF chip = k.get(CameraCharacteristics.SENSOR_INFO_PHYSICAL_SIZE);
                Float near = k.get(CameraCharacteristics.LENS_INFO_MINIMUM_FOCUS_DISTANCE);
                Long frame = k.get(CameraCharacteristics.SENSOR_INFO_MAX_FRAME_DURATION);
                JSONObject o = new JSONObject();
                o.put("id", id);
                o.put("front", facing == CameraMetadata.LENS_FACING_FRONT);
                o.put("manual", manual(k));
                o.put("level", level == null ? -1 : level);
                o.put("w", s.getWidth());
                o.put("h", s.getHeight());
                o.put("turn", turn == null ? 0 : turn);
                if (exp != null) o.put("exp", new JSONArray().put(exp.getLower()).put(exp.getUpper()));
                if (sens != null) o.put("iso", new JSONArray().put(sens.getLower()).put(sens.getUpper()));
                if (analog != null) o.put("analog", analog);
                if (focal != null && focal.length > 0) o.put("focal", focal[0]);
                if (chip != null) o.put("wide", chip.getWidth());
                if (array != null) o.put("array", array.getWidth());
                if (near != null) o.put("near", near);
                if (frame != null) o.put("frame", frame);
                all.put(o);
            }
        } catch (CameraAccessException | JSONException | RuntimeException e) {
            throw new IOException("Android said nothing about its cameras: " + e.getMessage());
        }
        return all.toString();
    }

    // --- Open and closed ----------------------------------------------------------------------------------------------------------

    /** The camera of that number open and looking, and the tilt chip read, until close() */
    public Stars(Context c, String id) throws IOException {
        context = c;
        if (!Tablet.may(c, Manifest.permission.CAMERA)) throw new IOException("Tropo Tab isn't allowed to use the camera");
        thread.start();
        hand = new Handler(thread.getLooper());
        sensors = (SensorManager) c.getSystemService(Context.SENSOR_SERVICE);
        Sensor chip = sensors == null ? null : sensors.getDefaultSensor(Sensor.TYPE_ACCELEROMETER);
        try {
            if (chip == null) throw new IOException("This tablet has no tilt sensor");
            sensors.registerListener(this, chip, 5000, hand);           // 200 a second: as fast as an app may without asking
            CameraManager m = (CameraManager) c.getSystemService(Context.CAMERA_SERVICE);
            can = m.getCameraCharacteristics(id);
            manual = manual(can);
            Size s = largest(can);
            if (s == null) throw new IOException("This camera gives no plain pictures");
            width = s.getWidth();
            height = s.getHeight();
            open(m, id);
            long end = SystemClock.elapsedRealtime() + 10000;
            synchronized (lock) {
                while (session == null && error == null) {
                    long left = end - SystemClock.elapsedRealtime();
                    if (left <= 0) error = "The camera didn't answer";
                    else lock.wait(left);
                }
                if (error != null) throw new IOException(error);
            }
        } catch (CameraAccessException | SecurityException | IllegalArgumentException e) {
            close();
            throw new IOException("Android didn't open the camera: " + e.getMessage());
        } catch (InterruptedException e) {
            close();
            throw new IOException("Stopped");
        } catch (IOException | RuntimeException e) {
            close();
            throw e;
        }
    }

    private void fail(String why) {
        synchronized (lock) {
            if (error == null) error = why;
            lock.notifyAll();
        }
    }

    private void open(CameraManager m, String id) throws CameraAccessException, SecurityException {
        reader = ImageReader.newInstance(width, height, ImageFormat.YUV_420_888, 3);
        reader.setOnImageAvailableListener(this::come, hand);
        m.openCamera(id, new CameraDevice.StateCallback() {
            @Override
            public void onOpened(CameraDevice d) {
                synchronized (lock) {
                    camera = d;
                    if (closed) {
                        d.close();
                        return;
                    }
                }
                try {
                    d.createCaptureSession(Arrays.asList(reader.getSurface()), new CameraCaptureSession.StateCallback() {
                        @Override
                        public void onConfigured(CameraCaptureSession s) {
                            synchronized (lock) {
                                session = s;
                                lock.notifyAll();
                            }
                        }

                        @Override
                        public void onConfigureFailed(CameraCaptureSession s) {
                            fail("The camera wouldn't give pictures of that size");
                        }
                    }, hand);
                } catch (CameraAccessException | RuntimeException e) {
                    fail("The camera didn't start: " + e.getMessage());
                }
            }

            @Override
            public void onDisconnected(CameraDevice d) {
                fail("Another app took the camera");
                d.close();
            }

            @Override
            public void onError(CameraDevice d, int code) {
                fail(code == ERROR_CAMERA_IN_USE || code == ERROR_MAX_CAMERAS_IN_USE ? "Another app is using the camera" : "The camera stopped (" + code + ")");
                d.close();
            }
        }, hand);
    }

    public void close() {
        CameraDevice d;
        CameraCaptureSession s;
        synchronized (lock) {
            if (closed) return;
            closed = true;
            d = camera;
            s = session;
            lock.notifyAll();
        }
        if (sensors != null) sensors.unregisterListener(this);
        try {
            if (s != null) s.close();
        } catch (RuntimeException e) {
            // (it was closed with its camera)
        }
        if (d != null) d.close();
        if (hand != null) hand.post(() -> {
            if (reader != null) reader.close();
            thread.quitSafely();
        });
    }

    // --- How it looks -------------------------------------------------------------------------------------------------------------

    /**
     * From now on so long a look at a time, so sensitive, with the lens so near (0: at the stars). A camera that can't be set by
     * hand is left to set itself, with as slow a picture as it has, which in the dark is its longest look at its most sensitive
     */
    public void set(double ns, int sensitive, double near) throws IOException {
        try {
            CameraDevice d;
            CameraCaptureSession s;
            synchronized (lock) {
                if (error != null) throw new IOException(error);
                if (closed || session == null) throw new IOException("The camera is closed");
                d = camera;
                s = session;
            }
            CaptureRequest.Builder b;
            try {
                b = d.createCaptureRequest(manual ? CameraDevice.TEMPLATE_MANUAL : CameraDevice.TEMPLATE_PREVIEW);
            } catch (IllegalArgumentException e) {      // (some makers forgot the one for setting it by hand)
                b = d.createCaptureRequest(CameraDevice.TEMPLATE_STILL_CAPTURE);
            }
            b.addTarget(reader.getSurface());
            Float nearest = can.get(CameraCharacteristics.LENS_INFO_MINIMUM_FOCUS_DISTANCE);
            boolean moves = nearest != null && nearest > 0;
            int[] af = can.get(CameraCharacteristics.CONTROL_AF_AVAILABLE_MODES);
            if (manual) {
                Range<Long> exp = can.get(CameraCharacteristics.SENSOR_INFO_EXPOSURE_TIME_RANGE);
                Range<Integer> sens = can.get(CameraCharacteristics.SENSOR_INFO_SENSITIVITY_RANGE);
                Long most = can.get(CameraCharacteristics.SENSOR_INFO_MAX_FRAME_DURATION);
                long e = Math.max(exp.getLower(), Math.min(exp.getUpper(), (long) ns));
                int i = Math.max(sens.getLower(), Math.min(sens.getUpper(), sensitive));
                long whole = e + 1000000;
                if (most != null && most > 0) whole = Math.min(Math.max(most, e), whole);
                b.set(CaptureRequest.CONTROL_MODE, CameraMetadata.CONTROL_MODE_AUTO);
                b.set(CaptureRequest.CONTROL_AE_MODE, CameraMetadata.CONTROL_AE_MODE_OFF);
                b.set(CaptureRequest.SENSOR_EXPOSURE_TIME, e);
                b.set(CaptureRequest.SENSOR_SENSITIVITY, i);
                b.set(CaptureRequest.SENSOR_FRAME_DURATION, whole);
                synchronized (lock) {
                    exposure = e;
                    iso = i;
                    waited = 0;
                    ends = false;
                }
            } else {
                Range<Integer>[] rates = can.get(CameraCharacteristics.CONTROL_AE_AVAILABLE_TARGET_FPS_RANGES);
                Range<Integer> slow = null;
                if (rates != null) for (Range<Integer> r : rates) if (slow == null || r.getLower() < slow.getLower() || (r.getLower().equals(slow.getLower()) && r.getUpper() < slow.getUpper())) slow = r;
                b.set(CaptureRequest.CONTROL_AE_MODE, CameraMetadata.CONTROL_AE_MODE_ON);
                if (slow != null) b.set(CaptureRequest.CONTROL_AE_TARGET_FPS_RANGE, slow);
                Range<Integer> more = can.get(CameraCharacteristics.CONTROL_AE_COMPENSATION_RANGE);
                if (more != null) b.set(CaptureRequest.CONTROL_AE_EXPOSURE_COMPENSATION, more.getUpper());
                synchronized (lock) {
                    exposure = 0;
                    iso = 0;
                }
            }
            if (moves && has(af, CameraMetadata.CONTROL_AF_MODE_OFF)) {
                b.set(CaptureRequest.CONTROL_AF_MODE, CameraMetadata.CONTROL_AF_MODE_OFF);
                b.set(CaptureRequest.LENS_FOCUS_DISTANCE, (float) Math.max(0, Math.min(nearest, near)));
            }
            focus = (float) near;
            if (has(can.get(CameraCharacteristics.CONTROL_AWB_AVAILABLE_MODES), CameraMetadata.CONTROL_AWB_MODE_DAYLIGHT)) b.set(CaptureRequest.CONTROL_AWB_MODE, CameraMetadata.CONTROL_AWB_MODE_DAYLIGHT);
            // What tidies a photo up takes a faint star for noise: off, where it can be
            int[] nr = can.get(CameraCharacteristics.NOISE_REDUCTION_AVAILABLE_NOISE_REDUCTION_MODES), edge = can.get(CameraCharacteristics.EDGE_AVAILABLE_EDGE_MODES);
            int[] hot = can.get(CameraCharacteristics.HOT_PIXEL_AVAILABLE_HOT_PIXEL_MODES), still = can.get(CameraCharacteristics.LENS_INFO_AVAILABLE_OPTICAL_STABILIZATION);
            if (has(nr, CameraMetadata.NOISE_REDUCTION_MODE_OFF)) b.set(CaptureRequest.NOISE_REDUCTION_MODE, CameraMetadata.NOISE_REDUCTION_MODE_OFF);
            if (has(edge, CameraMetadata.EDGE_MODE_OFF)) b.set(CaptureRequest.EDGE_MODE, CameraMetadata.EDGE_MODE_OFF);
            if (has(hot, CameraMetadata.HOT_PIXEL_MODE_FAST)) b.set(CaptureRequest.HOT_PIXEL_MODE, CameraMetadata.HOT_PIXEL_MODE_FAST);
            if (has(still, CameraMetadata.LENS_OPTICAL_STABILIZATION_MODE_OFF)) b.set(CaptureRequest.LENS_OPTICAL_STABILIZATION_MODE, CameraMetadata.LENS_OPTICAL_STABILIZATION_MODE_OFF);
            b.set(CaptureRequest.CONTROL_VIDEO_STABILIZATION_MODE, CameraMetadata.CONTROL_VIDEO_STABILIZATION_MODE_OFF);
            s.setRepeatingRequest(b.build(), new CameraCaptureSession.CaptureCallback() {
                @Override
                public void onCaptureCompleted(CameraCaptureSession x, CaptureRequest q, TotalCaptureResult r) {
                    Long t = r.get(CaptureResult.SENSOR_EXPOSURE_TIME);
                    Integer v = r.get(CaptureResult.SENSOR_SENSITIVITY);
                    synchronized (lock) {
                        if (t != null) tookNs = t;
                        if (v != null) tookIso = v;
                    }
                }
            }, hand);
        } catch (CameraAccessException | IllegalStateException | IllegalArgumentException e) {
            throw new IOException("The camera couldn't be set: " + e.getMessage());
        }
    }

    /** How many bytes from one row of a picture to the next; 0: as many as Android says (tropotab/starfix.py finds out when that is wrong) */
    public void rows(int n) {
        synchronized (lock) {
            rows = n >= width ? n : 0;
        }
    }

    /** A picture has come: laid on the others of the look that is going on, if it began after that did */
    private void come(ImageReader r) {
        Image im;
        try {
            im = r.acquireNextImage();
        } catch (IllegalStateException e) {
            return;
        }
        if (im == null) return;
        try {
            long mine = im.getTimestamp(), up = SystemClock.elapsedRealtimeNanos(), awake = System.nanoTime();
            synchronized (lock) {
                if (!shifted) {                     // (its times go by one of Android's two clocks, which part when the tablet sleeps)
                    long a = up - mine, b = awake - mine;
                    boolean byUp = a >= 0 && a < 20000000000L, byAwake = b >= 0 && b < 20000000000L;
                    shift = byUp && (!byAwake || a <= b) ? 0 : byAwake ? up - awake : up - mine - Math.max(tookNs, 0) - 50000000L;
                    shifted = true;
                }
                long began = mine + shift, took = tookNs > 0 ? tookNs : exposure, late = up - began;
                // (still as it was set before; but a camera that goes on looking for another time than it was told has its own way)
                boolean before = exposure > 0 && tookNs > 0 && Math.abs(tookNs - exposure) > exposure / 5 && ++waited <= 7;
                if (sum == null || got >= wanted || before) return;
                // Its time ought to be when the look began. A picture can't be here before the look was over and its rows were read, so one that is
                // has the time of the end: with a look of two seconds the place would be some 700 m further east or west
                if (took > 0 && late < took + 15000000L) ends = true;
                if (ends) began -= took;
                if (began < after) return;
                Image.Plane p = im.getPlanes()[0];
                ByteBuffer b = p.getBuffer();
                stride = p.getRowStride();
                int step = rows > 0 ? rows : stride;
                long all = 0;
                for (int y = 0, at = 0; y < height && y * step + width <= b.limit(); y++) {
                    b.position(y * step);
                    b.get(row, 0, width);
                    int line = 0;
                    for (int x = 0; x < width; x++, at++) {
                        int v = row[x] & 255;
                        line += v;
                        sum[at] += (char) v;
                    }
                    all += line;
                }
                light += all;
                soonest = Math.min(soonest, late);
                if (got == 0) first = began;
                last = began + took;
                middles += (began + took / 2) / 1000;
                got++;
                if (got >= wanted) lock.notifyAll();
            }
        } catch (RuntimeException e) {
            fail("The camera's picture couldn't be read: " + e.getMessage());
        } finally {
            im.close();
        }
    }

    /**
     * One look: the next so many pictures that begin after now, added up into a file: two bytes for each dot, the lower one first,
     * row by row as the camera's chip has them. What comes back says how they were taken, when their middle was (by the tablet's
     * clock, "ms", and by the one that never jumps, "up"), and what the tilt chip felt from the first one's start to the last one's end
     */
    public String look(String path, int frames, int mostMs) throws IOException {
        char[] s;
        long mid;
        double level;
        try {
            synchronized (lock) {
                if (error != null) throw new IOException(error);
                if (sum == null || sum.length != width * height) sum = new char[width * height];
                else Arrays.fill(sum, (char) 0);
                if (row == null) row = new byte[width];
                got = 0;
                light = middles = 0;
                soonest = Long.MAX_VALUE;
                wanted = Math.max(1, Math.min(250, frames));
                after = SystemClock.elapsedRealtimeNanos();
                long end = SystemClock.elapsedRealtime() + mostMs;
                while (got < wanted && error == null && !closed) {
                    long left = end - SystemClock.elapsedRealtime();
                    if (left <= 0) break;
                    lock.wait(left);
                }
                if (error != null) throw new IOException(error);
                if (closed) throw new IOException("The camera was closed");
                if (got == 0) throw new IOException("The camera gave no picture for " + mostMs / 1000 + " s");
                wanted = got;                       // (what comes after isn't added)
                s = sum;
                mid = middles / got * 1000;
                level = light / (double) got / width / height;
            }
            Thread.sleep(150);                      // (the tilt chip's last readings come in handfuls)
            byte[] line = new byte[width * 2];
            try (OutputStream o = new BufferedOutputStream(new FileOutputStream(path), 1 << 17)) {
                for (int y = 0, at = 0; y < height; y++) {
                    for (int x = 0; x < width; x++, at++) {
                        line[2 * x] = (byte) s[at];
                        line[2 * x + 1] = (byte) (s[at] >> 8);
                    }
                    o.write(line);
                }
            }
            synchronized (lock) {
                JSONObject o = tilt(first, last);
                long up = SystemClock.elapsedRealtimeNanos();
                o.put("w", width);
                o.put("h", height);
                o.put("frames", got);
                o.put("stride", stride);
                o.put("rows", rows > 0 ? rows : stride);
                o.put("exp", tookNs > 0 ? tookNs : exposure);
                o.put("iso", tookIso > 0 ? tookIso : iso);
                o.put("mean", level);
                o.put("ms", System.currentTimeMillis() - (up - mid) / 1000000.0);
                o.put("up", mid / 1000000.0);
                o.put("took", (last - first) / 1000000.0);
                o.put("late", soonest / 1000000.0);
                o.put("ends", ends);
                return o.toString();
            }
        } catch (InterruptedException e) {
            throw new IOException("Stopped");
        } catch (JSONException e) {
            throw new IOException(e.getMessage());
        }
    }

    // --- The tilt chip ------------------------------------------------------------------------------------------------------------

    @Override
    public void onSensorChanged(SensorEvent e) {
        long late = SystemClock.elapsedRealtimeNanos() - e.timestamp;
        synchronized (lock) {
            // (some makers' chips go by the clock that stands still while the tablet sleeps: then the reading that came the soonest says how far that is behind)
            if (lag == Long.MIN_VALUE) lag = late > -100000000L && late < 3000000000L ? 0 : late;
            else if (lag != 0) lag = Math.min(lag, late);
            int i = readings % KEEP;
            when[i] = e.timestamp + lag;
            felt[3 * i] = e.values[0];
            felt[3 * i + 1] = e.values[1];
            felt[3 * i + 2] = e.values[2];
            readings++;
        }
    }

    @Override
    public void onAccuracyChanged(Sensor s, int a) {
    }

    /** What it felt between two times: {"felt": [x, y, z] in m/s2, "n", "jump": how far a tenth of a second of it was from all of it} */
    private JSONObject tilt(long from, long to) throws JSONException {
        int n = 0, i0 = Math.max(0, readings - KEEP);
        double[] all = new double[3];
        for (int i = readings - 1; i >= i0; i--) {
            int k = i % KEEP;
            if (when[k] < from) break;
            if (when[k] > to) continue;
            for (int c = 0; c < 3; c++) all[c] += felt[3 * k + c];
            n++;
        }
        JSONObject o = new JSONObject();
        o.put("n", n);
        if (n == 0) return o;
        for (int c = 0; c < 3; c++) all[c] /= n;
        double worst = 0;
        double[] part = new double[3];
        int m = 0;
        long began = 0;
        for (int i = readings - 1; i >= i0; i--) {
            int k = i % KEEP;
            if (when[k] < from) break;
            if (when[k] > to) continue;
            if (m == 0) began = when[k];
            for (int c = 0; c < 3; c++) part[c] += felt[3 * k + c] - all[c];
            m++;
            if (began - when[k] >= 100000000L && m >= 4) {
                worst = Math.max(worst, Math.sqrt(part[0] * part[0] + part[1] * part[1] + part[2] * part[2]) / m);
                part[0] = part[1] = part[2] = 0;
                m = 0;
            }
        }
        o.put("felt", new JSONArray().put(all[0]).put(all[1]).put(all[2]));
        o.put("jump", worst);
        return o;
    }

    /** The tilt chip over the last so many ms, and how the camera is doing */
    public String now(int ms) throws IOException {
        try {
            synchronized (lock) {
                long up = SystemClock.elapsedRealtimeNanos();
                JSONObject o = tilt(up - ms * 1000000L, up);
                if (error != null) o.put("error", error);
                o.put("exp", tookNs);
                o.put("iso", tookIso);
                o.put("got", got);
                o.put("wanted", wanted);
                return o.toString();
            }
        } catch (JSONException e) {
            throw new IOException(e.getMessage());
        }
    }
}
