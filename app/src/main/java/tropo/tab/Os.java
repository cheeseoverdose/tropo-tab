package tropo.tab;

import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.net.Uri;
import android.util.Log;

import org.json.JSONException;
import org.json.JSONObject;

import java.io.BufferedReader;
import java.io.File;
import java.io.FileReader;
import java.io.IOException;
import java.io.InputStreamReader;
import java.io.Reader;

/**
 * Tropo OS, where the tablet has it (os/ in the repository): Tropo in Android's own place on the tablet, and beside it a small
 * helper that may do what Android keeps for the system's programs: switch the tablet off, and say at the next start whether
 * Tropo is to have the tablet.
 */
final class Os {
    static final String HELPER = "io.github.cheeseoverdose.tropoos";
    private static final String ABOUT = "/product/etc/tropo/os.json";

    private static final String GLASS = "/product/etc/tropo/touch.sh";

    private static JSONObject about;

    private Os() {}

    static boolean here(Context c) {
        try {
            return c.getPackageManager().checkSignatures(c.getPackageName(), HELPER) == PackageManager.SIGNATURE_MATCH;
        } catch (RuntimeException e) {
            return false;
        }
    }

    private static String line(Reader from) throws IOException {
        try (BufferedReader r = new BufferedReader(from)) {
            String l = r.readLine();
            return l == null ? "" : l.trim();
        }
    }

    /** {"version", "base": the LineageOS it stands on, "glass"}, or null */
    static synchronized JSONObject about(Context c) {
        if (about != null) return about;                // (it stays as it is while the tablet is on)
        if (!here(c)) return null;
        JSONObject o = new JSONObject();
        try {
            o = new JSONObject(line(new FileReader(ABOUT)));
            Process p = new ProcessBuilder("/system/bin/getprop", "ro.lineage.version").start();
            o.put("base", line(new InputStreamReader(p.getInputStream())));
            o.put("glass", glass(c));
        } catch (IOException | JSONException e) {
            Log.w("TropoTab", "Tropo OS: " + e);
        }
        return about = o;
    }

    /** Whether it starts the chip of the touch screen again by itself: with each screen that goes off, and after each fault (os/files: touch.sh says why) */
    static boolean glass(Context c) {
        return new File(GLASS).exists() && here(c);
    }

    /** What that has come to since the tablet was started: {the last time, its faults: "" where there was none} */
    static String[] glassSays() {
        String[] is = {"", ""};
        for (int i = 0; i < 2; i++) try {
            Process p = new ProcessBuilder("/system/bin/getprop", "debug.tropo.touch" + (i == 0 ? "" : ".faults")).start();
            is[i] = line(new InputStreamReader(p.getInputStream()));
        } catch (IOException e) {
            Log.w("TropoTab", "Tropo OS: " + e);
        }
        return is;
    }

    /** The tablet switched off, or off and on again: "OFF" or "RESTART" */
    static void power(Context c, String what) {
        c.startActivity(new Intent(HELPER + "." + what).setPackage(HELPER)
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_NO_ANIMATION));
    }

    /** Whether Tropo is to have the tablet from its next start on (os/files/own.sh asks it then) */
    static void own(Context c, boolean yes) {
        try {
            c.getContentResolver().call(Uri.parse("content://" + HELPER), "own", yes ? "1" : "0", null);
        } catch (RuntimeException e) {
            Log.w("TropoTab", "Tropo OS: " + e);
        }
    }
}
