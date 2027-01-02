package tropo.tab;

import android.annotation.SuppressLint;
import android.app.Activity;
import android.app.admin.DevicePolicyManager;
import android.bluetooth.BluetoothAdapter;
import android.content.Context;
import android.content.SharedPreferences;
import android.content.pm.ActivityInfo;
import android.media.AudioManager;
import android.net.ConnectivityManager;
import android.net.Network;
import android.net.NetworkCapabilities;
import android.os.Build;
import android.provider.Settings;
import android.view.WindowManager;

import org.json.JSONException;
import org.json.JSONObject;

import java.util.Date;
import java.util.TimeZone;

/** The tablet's screen, sound, clock and power on Tropo's own pages, where Tropo has the tablet (Owner). From Android 9 on */
@SuppressLint("MissingPermission")
@SuppressWarnings("deprecation")
public final class Controls {
    private static final String TURN = "turn", TURNING = "turning";
    private static final double CURVE = 2.2;            // the slider's middle looks half as bright, as Android's own does
    private static final int LEAST = 8, MOST = 255;

    private Controls() {}

    private static int system(Context c, String what, int otherwise) {
        return Settings.System.getInt(c.getContentResolver(), what, otherwise);
    }

    private static boolean auto(Context c, String what) {
        return Settings.Global.getInt(c.getContentResolver(), what, 0) == 1;
    }

    private static AudioManager audio(Context c) {
        return (AudioManager) c.getSystemService(Context.AUDIO_SERVICE);
    }

    private static int volume(Context c, int stream) {
        AudioManager a = audio(c);
        return Math.round(100f * a.getStreamVolume(stream) / Math.max(1, a.getStreamMaxVolume(stream)));
    }

    private static void volume(Context c, int stream, int percent) {
        AudioManager a = audio(c);
        a.setStreamVolume(stream, Math.round(percent * a.getStreamMaxVolume(stream) / 100f), 0);
    }

    /** {"bright", "off_s", "turn", "media", "warnings", "now" (ms), "auto_time", "zone", "zone_name", "zone_h", "bluetooth", "owner",
     *  "os"} */
    public static String state(Context c) {
        try {
            TimeZone z = TimeZone.getDefault();
            long now = System.currentTimeMillis();
            BluetoothAdapter b = BluetoothAdapter.getDefaultAdapter();
            double lit = Math.max(0, system(c, Settings.System.SCREEN_BRIGHTNESS, 128) - LEAST) / (double) (MOST - LEAST);
            JSONObject os = Os.about(c);
            return new JSONObject().put("bright", Math.round(100 * Math.pow(Math.min(1, lit), 1 / CURVE)))
                    .put("off_s", system(c, Settings.System.SCREEN_OFF_TIMEOUT, 60000) / 1000).put("turn", way(c))
                    .put("media", volume(c, AudioManager.STREAM_MUSIC)).put("warnings", volume(c, AudioManager.STREAM_ALARM))
                    .put("now", now).put("auto_time", auto(c, Settings.Global.AUTO_TIME)).put("zone", z.getID())
                    .put("zone_name", z.getDisplayName(z.inDaylightTime(new Date(now)), TimeZone.LONG))
                    .put("zone_h", z.getOffset(now) / 3600000.0)
                    .put("bluetooth", b == null ? JSONObject.NULL : b.isEnabled()).put("owner", Owner.has(c))
                    .put("os", os == null ? JSONObject.NULL : os).toString();
        } catch (JSONException e) {
            throw new IllegalStateException(e);
        }
    }

    private static int number(String v, int least, int most) {
        return Math.max(least, Math.min(most, (int) Math.round(Double.parseDouble(v))));
    }

    /** One of them set, by its name in state() ("now" is the clock, in ms) */
    public static void set(Context c, String what, String v) {
        DevicePolicyManager d = Owner.policy(c);
        if (!Owner.has(c) || Build.VERSION.SDK_INT < 28) throw new IllegalStateException("Android doesn't allow that here");
        switch (what) {
            case "bright":
                double p = Math.pow(number(v, 0, 100) / 100.0, CURVE);
                d.setSystemSetting(Owner.me(c), Settings.System.SCREEN_BRIGHTNESS_MODE, "0");
                d.setSystemSetting(Owner.me(c), Settings.System.SCREEN_BRIGHTNESS, String.valueOf(Math.round(LEAST + p * (MOST - LEAST))));
                break;
            case "off_s":
                d.setSystemSetting(Owner.me(c), Settings.System.SCREEN_OFF_TIMEOUT, String.valueOf(number(v, 15, 86400) * 1000L));
                break;
            case TURN:
                boolean again = v.equals(way(c));
                c.getSharedPreferences(BootReceiver.PREFS, Context.MODE_PRIVATE).edit().putString(TURN, v).commit();
                if (Settings.System.canWrite(c)) turned(c, v, again);
                MainActivity.turned();
                break;
            case "media":
                volume(c, AudioManager.STREAM_MUSIC, number(v, 0, 100));
                break;
            case "warnings":
                volume(c, AudioManager.STREAM_ALARM, number(v, 0, 100));
                break;
            case "auto_time":
                auto(c, d, v.equals("true"));
                break;
            case "now":
                if (!clock(c, Long.parseLong(v))) throw new IllegalStateException("Android didn't accept the time");
                break;
            case "zone":
                if (!TimeZone.getTimeZone(v).getID().equals(v)) throw new IllegalArgumentException("No such time zone");
                d.setGlobalSetting(Owner.me(c), Settings.Global.AUTO_TIME_ZONE, "0");
                if (!d.setTimeZone(Owner.me(c), v)) throw new IllegalStateException("Android didn't accept the time zone");
                TimeZone.setDefault(TimeZone.getTimeZone(v));
                break;
            case "bluetooth":
                BluetoothAdapter b = BluetoothAdapter.getDefaultAdapter();
                if (b == null || !(v.equals("true") ? b.enable() : b.disable()) && b.isEnabled() != v.equals("true"))
                    throw new IllegalStateException("Android didn't switch Bluetooth");
                break;
            default:
                throw new IllegalArgumentException("No such setting: " + what);
        }
    }

    private static void auto(Context c, DevicePolicyManager d, boolean yes) {
        if (Build.VERSION.SDK_INT >= 30) d.setAutoTimeEnabled(Owner.me(c), yes);
        else d.setGlobalSetting(Owner.me(c), Settings.Global.AUTO_TIME, yes ? "1" : "0");
    }

    /** The clock set to this time (ms). Where it sets itself it goes on doing so */
    private static boolean clock(Context c, long ms) {
        DevicePolicyManager d = Owner.policy(c);
        boolean auto = auto(c, Settings.Global.AUTO_TIME);
        if (auto) auto(c, d, false);                    // (Android takes no time from anybody meanwhile)
        try {
            return Build.VERSION.SDK_INT >= 28 && d.setTime(Owner.me(c), ms);
        } finally {
            if (auto) auto(c, d, true);
        }
    }

    /** The time from the radio's GPS, for a tablet that can't get it from the internet: whether it took it */
    public static boolean fromRadio(Context c, long ms) {
        if (!Owner.has(c)) return false;
        ConnectivityManager m = (ConnectivityManager) c.getSystemService(Context.CONNECTIVITY_SERVICE);
        Network n = m == null ? null : m.getActiveNetwork();
        NetworkCapabilities k = n == null ? null : m.getNetworkCapabilities(n);
        if (k != null && k.hasCapability(NetworkCapabilities.NET_CAPABILITY_VALIDATED) && auto(c, Settings.Global.AUTO_TIME)) return false;
        return clock(c, ms);
    }

    // --- Which way up the page is ---------------------------------------------------------------------------------------------

    private static String way(Context c) {
        return c.getSharedPreferences(BootReceiver.PREFS, Context.MODE_PRIVATE).getString(TURN, "auto");
    }

    /** The whole tablet turned so, where Tropo may (Tropo OS). Said once more, it is the other way round: for a tablet that hangs
     *  with its socket on the other side */
    private static void turned(Context c, String t, boolean again) {
        boolean auto = t.equals("auto");
        int now = ((WindowManager) c.getSystemService(Context.WINDOW_SERVICE)).getDefaultDisplay().getRotation();
        int side = t.equals("side") ? 1 : 0;            // (a quarter turn, or none, on a tablet that is made upright)
        int to = now % 2 == side ? again ? (now + 2) % 4 : now : side;
        Settings.System.putInt(c.getContentResolver(), Settings.System.ACCELEROMETER_ROTATION, auto ? 1 : 0);
        if (!auto) Settings.System.putInt(c.getContentResolver(), Settings.System.USER_ROTATION, to);
    }

    /**
     * A window of Tropo's turned as its page says: "auto" (with the tablet), "up" or "side". Where the whole tablet is turned
     * so there is nothing to do; and Android 16 and later wouldn't turn a big screen for one app, but put it in a strip of it
     */
    @SuppressLint("SourceLockedOrientationActivity")
    static void turn(Activity a) {
        turnedAgain(a);
        String t = way(a);
        a.setRequestedOrientation(!Owner.has(a) || Settings.System.canWrite(a) ? ActivityInfo.SCREEN_ORIENTATION_UNSPECIFIED : t.equals("up")
                ? ActivityInfo.SCREEN_ORIENTATION_SENSOR_PORTRAIT : t.equals("side") ? ActivityInfo.SCREEN_ORIENTATION_SENSOR_LANDSCAPE
                : ActivityInfo.SCREEN_ORIENTATION_FULL_SENSOR);
    }

    /** Whether the tablet's screen turns with it because Tropo says so (Tropo OS) */
    static boolean turnsItself(Context c) {
        return Owner.has(c) && Settings.System.canWrite(c) && way(c).equals("auto");
    }

    /** The screen turned so (0 to 3, in quarters), where Android would wait (Tilt) */
    static void turnTo(Context c, int to) {
        c.getSharedPreferences(BootReceiver.PREFS, Context.MODE_PRIVATE).edit().putBoolean(TURNING, true).apply();
        Settings.System.putInt(c.getContentResolver(), Settings.System.USER_ROTATION, to);
        Settings.System.putInt(c.getContentResolver(), Settings.System.ACCELEROMETER_ROTATION, 0);
    }

    /** ... and by itself again after that */
    static void turnedAgain(Context c) {
        SharedPreferences p = c.getSharedPreferences(BootReceiver.PREFS, Context.MODE_PRIVATE);
        if (!p.getBoolean(TURNING, false)) return;
        p.edit().remove(TURNING).apply();
        if (turnsItself(c)) Settings.System.putInt(c.getContentResolver(), Settings.System.ACCELEROMETER_ROTATION, 1);
    }

    // --- Power ------------------------------------------------------------------------------------------------------------------------

    /** The tablet off and on again */
    public static void restart(Context c) {
        if (Owner.is(c)) Owner.policy(c).reboot(Owner.me(c));
        else if (Os.here(c)) Os.power(c, "RESTART");
        else throw new IllegalStateException("Hold the tablet's power button");
    }

    /** ... or off: only Tropo OS lets it */
    public static void off(Context c) {
        if (!Os.here(c)) throw new IllegalStateException("Hold the tablet's power button, then Power off");
        Os.power(c, "OFF");
    }

    /** The tablet for Tropo again, after it was given back: from the next start, which this is */
    public static void again(Context c) {
        if (!Os.here(c)) throw new IllegalStateException("Only on Tropo OS");
        Os.own(c, true);
        Os.power(c, "RESTART");
    }
}
