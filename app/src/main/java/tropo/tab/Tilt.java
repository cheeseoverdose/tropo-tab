package tropo.tab;

import android.app.Activity;
import android.content.Context;
import android.hardware.Sensor;
import android.hardware.SensorEvent;
import android.hardware.SensorEventListener;
import android.hardware.SensorManager;
import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;

/**
 * The screen turned with the tablet where Android doesn't do it. Android waits for as long as it sees a finger on the glass, and a thumb that holds the tablet is one; so may be
 * one that the glass only thinks is there. Android goes first: only when the tablet has been held another way up for a good second, with no finger doing anything, and the
 * screen still isn't so, does Tropo turn it. Where the whole tablet turns by what Tropo says (Tropo OS), and the page says that it turns by itself.
 */
final class Tilt implements SensorEventListener {
    private static final long HELD_MS = 1200;

    private final Activity a;
    private final Grip grip;
    private final Handler main = new Handler(Looper.getMainLooper());
    private int way = -1;
    private long since;

    Tilt(Activity a, Grip grip) {
        this.a = a;
        this.grip = grip;
    }

    /** Its window comes to the front, or goes from there */
    void front(boolean yes) {
        SensorManager m = (SensorManager) a.getSystemService(Context.SENSOR_SERVICE);
        Sensor s = m == null ? null : m.getDefaultSensor(Sensor.TYPE_ACCELEROMETER);
        if (s == null) return;
        m.unregisterListener(this);
        way = -1;
        if (yes && Owner.has(a)) m.registerListener(this, s, SensorManager.SENSOR_DELAY_NORMAL, main);
    }

    /** How the screen is turned, in quarters */
    private int turned() {
        return a.getWindowManager().getDefaultDisplay().getRotation();
    }

    @Override
    public void onSensorChanged(SensorEvent e) {
        float x = e.values[0], y = e.values[1], z = e.values[2];
        double all = Math.sqrt(x * x + y * y + z * z), flat = Math.hypot(x, y), d = Math.toDegrees(Math.atan2(x, y));
        // Neither shaken nor lying down, and clearly so: as far over as Android has it before it turns. (Upside down is no way to hold it)
        int to = all < 7 || all > 12.5 || flat < all / 2 ? -1 : Math.abs(d) < 22 ? 0 : Math.abs(d - 90) < 22 ? 1 : Math.abs(d + 90) < 22 ? 3 : -1;
        long now = SystemClock.uptimeMillis();
        if (to != way) {
            way = to;
            since = now;
            return;
        }
        if (to < 0 || now - since < HELD_MS || now - grip.used() < HELD_MS) return;
        if (to == turned() || !Controls.turnsItself(a)) return;
        since = now;                                    // (not again at once, should it not turn)
        String held = grip.where();
        grip.say("Android didn't turn the screen to " + 90 * to + ": Tropo does" + (held.isEmpty() ? "" : ". Held at " + held));
        Controls.turnTo(a, to);
        main.postDelayed(() -> Controls.turnedAgain(a), 1500);
    }

    @Override
    public void onAccuracyChanged(Sensor s, int accuracy) {
    }
}
