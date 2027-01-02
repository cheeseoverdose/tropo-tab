package tropo.tab;

import android.Manifest;
import android.app.Activity;
import android.app.ActivityManager;
import android.app.admin.DeviceAdminReceiver;
import android.app.admin.DevicePolicyManager;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.content.SharedPreferences;
import android.content.pm.PackageManager;
import android.content.pm.ResolveInfo;
import android.net.Uri;
import android.os.Build;
import android.provider.MediaStore;
import android.provider.Settings;
import android.util.Log;

import java.util.Arrays;
import java.util.LinkedHashSet;
import java.util.Set;
import java.util.TimeZone;

/**
 * Tropo having the tablet to itself: its home screen, there from the moment it starts, and nothing else to get to but what
 * Tropo opens itself. It is Android's own way for tablets that do one thing (a "device owner" and its lock task), so it takes
 * no root, and Tropo's page can give the tablet back. It begins when Android is told so by whoever may: a computer
 * (adb shell dpm set-device-owner io.github.cheeseoverdose.tropotab/tropo.tab.Owner), or Tropo OS by itself (os/).
 */
public final class Owner extends DeviceAdminReceiver {
    private static final String STARTS = "starts", RESTING = "resting", SET = "owner_set", SLEEPS = "sleeps_in_30";
    private static final int TRIES = 3;
    /** What it uses, allowed without asking: there is nobody else on the tablet to ask about */
    private static final String[] USES = {Manifest.permission.ACCESS_FINE_LOCATION, Manifest.permission.RECORD_AUDIO,
            Manifest.permission.CAMERA, Manifest.permission.READ_EXTERNAL_STORAGE, Manifest.permission.WRITE_EXTERNAL_STORAGE,
            "android.permission.POST_NOTIFICATIONS"};

    // --- Whether it has the tablet -------------------------------------------------------------------------------------------

    static DevicePolicyManager policy(Context c) {
        return (DevicePolicyManager) c.getSystemService(Context.DEVICE_POLICY_SERVICE);
    }

    static ComponentName me(Context c) {
        return new ComponentName(c, Owner.class);
    }

    private static ComponentName home(Context c) {
        return new ComponentName(c.getPackageName(), "tropo.tab.Home");
    }

    private static SharedPreferences prefs(Context c) {
        return c.getSharedPreferences(BootReceiver.PREFS, Context.MODE_PRIVATE);
    }

    /** Android takes Tropo's word for the whole tablet */
    static boolean is(Context c) {
        DevicePolicyManager d = policy(c);
        return d != null && d.isDeviceOwnerApp(c.getPackageName());
    }

    /** ... and it has the tablet to itself now: not after three starts that came to nothing (rest()) */
    public static boolean has(Context c) {
        return is(c) && !prefs(c).getBoolean(RESTING, false);
    }

    @Override
    public void onReceive(Context c, Intent i) {
        // (Which of the two comes last depends on who set it)
        if ("android.app.action.DEVICE_OWNER_CHANGED".equals(i.getAction())) begun(c);
        else super.onReceive(c, i);
    }

    @Override
    public void onEnabled(Context c, Intent i) {
        begun(c);
    }

    private static void begun(Context c) {
        if (!is(c)) return;
        prefs(c).edit().remove(STARTS).remove(RESTING).apply();
        take(c);
        show(c);
    }

    static void show(Context c) {
        c.startActivity(new Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_HOME).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
    }

    // --- Taking it, and again at each start (an update may need more, or a program Tropo opens may be new) -----------------------

    private interface Step {
        void go() throws Exception;
    }

    private static void step(String what, Step s) {
        try {
            s.go();
        } catch (Exception e) {             // one that this Android doesn't have or doesn't let must not stop the others
            Log.w("TropoTab", "Owner: " + what + ": " + e);
        }
    }

    static synchronized void take(Context c) {
        if (!has(c)) return;
        DevicePolicyManager d = policy(c);
        ComponentName me = me(c);
        for (String p : USES)
            step(p, () -> d.setPermissionGrantState(me, c.getPackageName(), p, DevicePolicyManager.PERMISSION_GRANT_STATE_GRANTED));
        step("home", () -> {
            c.getPackageManager().setComponentEnabledSetting(home(c), PackageManager.COMPONENT_ENABLED_STATE_ENABLED,
                    PackageManager.DONT_KILL_APP);
            IntentFilter f = new IntentFilter(Intent.ACTION_MAIN);
            f.addCategory(Intent.CATEGORY_HOME);
            f.addCategory(Intent.CATEGORY_DEFAULT);
            d.addPersistentPreferredActivity(me, f, home(c));
        });
        step("what else opens", () -> d.setLockTaskPackages(me, opens(c)));
        // Android's own bar at the top keeps the time, the battery and the Wi-Fi; Home brings Tropo back from what it opened;
        // the power button held shows Restart and Power off
        if (Build.VERSION.SDK_INT >= 28) step("the bar", () -> d.setLockTaskFeatures(me, DevicePolicyManager.LOCK_TASK_FEATURE_SYSTEM_INFO
                | DevicePolicyManager.LOCK_TASK_FEATURE_HOME | DevicePolicyManager.LOCK_TASK_FEATURE_GLOBAL_ACTIONS));
        step("no lock screen", () -> d.setKeyguardDisabled(me, true));
        // ("This tablet belongs to ...", in Android's settings)
        if (Build.VERSION.SDK_INT >= 26) step("its name", () -> d.setOrganizationName(me, "Tropo"));
        // (Android lets no app list the Wi-Fi networks there are, or look for the Kestrel, with Location off)
        if (Build.VERSION.SDK_INT >= 30) step("location", () -> d.setLocationEnabled(me, true));
        else step("location", () -> d.setSecureSetting(me, Settings.Secure.LOCATION_MODE, "3"));
        if (!prefs(c).getBoolean(SET, false)) first(c, d, me);
    }

    /** What is only its beginning: afterwards it is as its pages say */
    private static void first(Context c, DevicePolicyManager d, ComponentName me) {
        step("the clock", () -> d.setGlobalSetting(me, Settings.Global.AUTO_TIME, "1"));
        // A tablet without a SIM card never learns where it is: it stays on the zone it came with
        String zone = TimeZone.getDefault().getID();
        if (Build.VERSION.SDK_INT >= 28 && (zone.isEmpty() || zone.equals("GMT") || zone.equals("UTC") || zone.startsWith("Etc/")))
            step("the time zone", () -> {
                d.setGlobalSetting(me, Settings.Global.AUTO_TIME_ZONE, "0");
                d.setTimeZone(me, "Pacific/Auckland");
            });
        prefs(c).edit().putBoolean(SET, true).apply();
    }

    /** What may open over Tropo: only what it sends you to itself (a file picked, a web page, Android's own settings) */
    private static String[] opens(Context c) {
        Set<String> p = new LinkedHashSet<>(Arrays.asList(c.getPackageName(), Os.HELPER, "android", "com.android.systemui",
                "com.android.settings", "com.android.documentsui", "com.android.intentresolver", "com.android.packageinstaller",
                "com.android.permissioncontroller", "org.lineageos.lineageparts", "org.lineageos.updater"));
        Intent[] sends = {new Intent(Intent.ACTION_GET_CONTENT).addCategory(Intent.CATEGORY_OPENABLE).setType("*/*"),
                new Intent(Intent.ACTION_GET_CONTENT).addCategory(Intent.CATEGORY_OPENABLE).setType("image/*"),
                new Intent(MediaStore.ACTION_IMAGE_CAPTURE), new Intent(Settings.ACTION_SETTINGS),
                new Intent(Intent.ACTION_VIEW, Uri.parse("https://github.com/")).addCategory(Intent.CATEGORY_BROWSABLE)};
        for (Intent i : sends)
            for (ResolveInfo r : c.getPackageManager().queryIntentActivities(i, 0)) p.add(r.activityInfo.packageName);
        if (c.getPackageManager().getLaunchIntentForPackage(Tablet.CLAUDE) != null) p.add(Tablet.CLAUDE);
        return p.toArray(new String[0]);
    }

    /** This window holds the screen: called each time one of Tropo's comes to the front */
    static void hold(Activity a) {
        if (!has(a)) return;
        ActivityManager m = (ActivityManager) a.getSystemService(Context.ACTIVITY_SERVICE);
        if (m == null || m.getLockTaskModeState() != ActivityManager.LOCK_TASK_MODE_NONE) return;
        if (!policy(a).isLockTaskPermitted(a.getPackageName())) take(a);
        try {
            if (policy(a).isLockTaskPermitted(a.getPackageName())) a.startLockTask();
        } catch (IllegalArgumentException | IllegalStateException | SecurityException e) {
            Log.w("TropoTab", "Owner: the screen isn't held: " + e);
        }
    }

    // --- Giving it back --------------------------------------------------------------------------------------------------------------

    private static void leave(Context c) {
        DevicePolicyManager d = policy(c);
        ComponentName me = me(c);
        step("home", () -> d.clearPackagePersistentPreferredActivities(me, c.getPackageName()));
        step("home", () -> c.getPackageManager().setComponentEnabledSetting(home(c), PackageManager.COMPONENT_ENABLED_STATE_DISABLED,
                PackageManager.DONT_KILL_APP));
        step("what else opens", () -> d.setLockTaskPackages(me, new String[0]));
        step("the lock screen", () -> d.setKeyguardDisabled(me, false));
    }

    /** The tablet's own home screen and everything on it back, and Tropo an app like the others */
    public static void giveBack(Context c) {
        if (!is(c)) return;
        MainActivity.letGo(() -> {
            if (Os.here(c)) Os.own(c, false);           // (so that it doesn't take it again by itself at the next start)
            leave(c);
            for (String p : USES) step(p, () -> policy(c).setPermissionGrantState(me(c), c.getPackageName(), p,
                    DevicePolicyManager.PERMISSION_GRANT_STATE_DEFAULT));
            prefs(c).edit().remove(SET).remove(SLEEPS).remove(STARTS).remove(RESTING).apply();
            step("the tablet", () -> policy(c).clearDeviceOwnerApp(c.getPackageName()));
            show(c);
        });
    }

    /**
     * A Tropo that can't start must not leave the tablet with nothing: when three starts in a row have come to nothing, the
     * tablet's own home screen is back, until Tropo has been opened from there and works. Called as the app's process starts
     */
    static void starting(Context c) {
        if (!is(c)) return;
        int n = prefs(c).getInt(STARTS, 0) + 1;
        prefs(c).edit().putInt(STARTS, n).commit();
        if (n > TRIES && has(c)) rest(c);
    }

    static void rest(Context c) {
        Log.w("TropoTab", "Owner: the tablet's own home screen is back for now");
        prefs(c).edit().putBoolean(RESTING, true).commit();
        leave(c);
    }

    /** Its page has come: it works */
    static void works(Context c) {
        SharedPreferences p = prefs(c);
        // The screen goes off after half a minute from then on, not in the middle of a new tablet's first start. (Until January 2027 it was five minutes; changed
        // once, and after that it is as its page says)
        if (Build.VERSION.SDK_INT >= 28 && has(c) && !p.getBoolean(SLEEPS, false)) step("the screen", () -> {
            policy(c).setSystemSetting(me(c), Settings.System.SCREEN_OFF_TIMEOUT, "30000");
            p.edit().putBoolean(SLEEPS, true).apply();
        });
        boolean rested = p.getBoolean(RESTING, false);
        if (p.getInt(STARTS, 0) == 0 && !rested) return;
        p.edit().remove(STARTS).remove(RESTING).commit();
        if (rested) take(c);
    }
}
