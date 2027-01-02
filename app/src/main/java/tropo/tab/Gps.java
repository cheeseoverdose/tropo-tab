package tropo.tab;

import android.Manifest;
import android.annotation.SuppressLint;
import android.content.Context;
import android.location.GnssStatus;
import android.location.Location;
import android.location.LocationListener;
import android.location.LocationManager;
import android.location.OnNmeaMessageListener;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.HandlerThread;
import android.os.SystemClock;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.util.ArrayList;
import java.util.List;

/**
 * The tablet's own satellite receiver, for when no radio says where you are (tropotab/position.py). It is on only for as long as it
 * keeps being asked for: want() keeps it on a while longer each time.
 *
 * Android having a "gps" to ask doesn't mean that there is a receiver in the tablet: the same Android goes on models with one and
 * without. So what is told is what it hears, satellites first: a tablet that has none never hears any.
 */
public final class Gps {
    private Gps() {}

    private static final long CHECK_MS = 2000;
    private static Handler hand;
    private static LocationManager manager;
    private static boolean running;
    private static long until, began;
    private static Location last;
    private static int seen, used;
    private static long skyAt;
    // Each of them, as the radios tell theirs: its system's letter, its number, how high it stands, where (-1: not known), how strong it is, in the fix
    private static List<Object[]> stars = new ArrayList<>();
    private static int firstMs = -1, mode;              // how long the first fix took, and whether it is one in all three directions
    private static long heldSince = -1;
    // From its own sentences: the height above the sea (Android's own is above the ellipsoid, some 30 m more here) and how the
    // satellites stand
    private static double alt = Double.NaN, hdop = Double.NaN, vdop = Double.NaN, pdop = Double.NaN;
    private static long alsoAt, modeAt;

    private static final LocationListener WHERE = new LocationListener() {
        @Override
        public void onLocationChanged(Location l) {
            long at = l.getElapsedRealtimeNanos() / 1000000;
            synchronized (Gps.class) {
                if (heldSince < 0 || last == null || at - last.getElapsedRealtimeNanos() / 1000000 > 5000) heldSince = at;
                last = l;
            }
        }

        // (Android before 11 calls these too, and falls over where they aren't)
        @Override
        public void onStatusChanged(String provider, int status, Bundle extras) {}

        @Override
        public void onProviderEnabled(String provider) {}

        @Override
        public void onProviderDisabled(String provider) {}
    };

    private static final GnssStatus.Callback SKY = new GnssStatus.Callback() {
        @Override
        public void onSatelliteStatusChanged(GnssStatus s) {
            // (one that is heard on two frequencies is told of twice)
            List<Object[]> all = new ArrayList<>();
            for (int i = 0; i < s.getSatelliteCount(); i++) {
                String kind = kind(s.getConstellationType(i));
                if (kind == null) continue;
                int n = number(kind, s.getSvid(i)), up = Math.round(s.getElevationDegrees(i)), to = Math.round(s.getAzimuthDegrees(i)) % 360;
                int snr = Math.max(0, Math.round(s.getCn0DbHz(i))), in = s.usedInFix(i) ? 1 : 0;
                boolean known = (up != 0 || to != 0) && up >= 0;
                Object[] was = null;
                for (Object[] a : all) if (a[0].equals(kind) && (int) a[1] == n) was = a;
                if (was == null) {
                    all.add(new Object[] {kind, n, known ? up : -1, known ? to : -1, snr, in});
                } else {
                    was[4] = Math.max((int) was[4], snr);
                    was[5] = Math.max((int) was[5], in);
                }
            }
            int heard = 0, taken = 0;
            for (Object[] a : all) {
                if ((int) a[4] > 0) heard++;
                taken += (int) a[5];
            }
            synchronized (Gps.class) {
                seen = heard;
                used = taken;
                stars = all;
                skyAt = SystemClock.elapsedRealtime();
            }
        }

        @Override
        public void onFirstFix(int ms) {
            synchronized (Gps.class) {
                firstMs = ms;
            }
        }
    };

    private static String kind(int system) {
        switch (system) {
            case GnssStatus.CONSTELLATION_GPS: return "G";
            case GnssStatus.CONSTELLATION_GLONASS: return "R";
            case GnssStatus.CONSTELLATION_GALILEO: return "E";
            case GnssStatus.CONSTELLATION_BEIDOU: return "C";
            case GnssStatus.CONSTELLATION_QZSS: return "J";
            case GnssStatus.CONSTELLATION_SBAS: return "S";
            default: return null;
        }
    }

    /** Its number within its system, as it is known by. (Android asks for these; some tablets give the sentences' instead) */
    private static int number(String kind, int n) {
        if (kind.equals("J") && n > 192) return n - 192;
        if (kind.equals("S") && n < 65) return n + 87;
        if (kind.equals("R") && n > 64 && n < 97) return n - 64;
        return n;
    }

    private static final OnNmeaMessageListener TALK = (text, at) -> {
        // $GPGGA,time,lat,N,lon,E,quality,satellites,HDOP,height above the sea,M,...  and  $GNGSA,A,1 none 2 flat 3 all of it,twelve satellites,PDOP,HDOP,VDOP*..
        if (text == null || text.length() < 12 || text.charAt(0) != '$') return;
        if (text.startsWith("GSA", 3)) {
            String[] f = text.split("[,*]", -1);
            if (f.length < 18) return;
            synchronized (Gps.class) {
                mode = f[2].equals("3") ? 3 : f[2].equals("2") ? 2 : 0;
                pdop = number(f[15]);
                vdop = number(f[17]);
                modeAt = SystemClock.elapsedRealtime();
            }
            return;
        }
        if (!text.startsWith("GGA", 3)) return;
        String[] f = text.split(",", -1);
        if (f.length < 10 || f[6].isEmpty() || f[6].equals("0")) return;
        synchronized (Gps.class) {
            hdop = number(f[8]);
            alt = number(f[9]);
            alsoAt = SystemClock.elapsedRealtime();
        }
    };

    private static double number(String s) {
        try {
            return Double.parseDouble(s);
        } catch (NumberFormatException e) {
            return Double.NaN;
        }
    }

    private static boolean may(Context c) {
        return Tablet.may(c, Manifest.permission.ACCESS_FINE_LOCATION);
    }

    /** On from now, for so many milliseconds; asked again before that is over it just stays on */
    public static synchronized void want(Context c, int ms) {
        until = SystemClock.elapsedRealtime() + ms;
        if (running || !may(c) || !Tablet.gps(c)) return;
        if (hand == null) {
            HandlerThread t = new HandlerThread("gps");
            t.start();
            hand = new Handler(t.getLooper());
        }
        manager = (LocationManager) c.getSystemService(Context.LOCATION_SERVICE);
        running = true;
        hand.post(Gps::start);
    }

    @SuppressLint("MissingPermission")
    private static void start() {
        try {
            manager.requestLocationUpdates(LocationManager.GPS_PROVIDER, 1000, 0, WHERE, hand.getLooper());
            manager.registerGnssStatusCallback(SKY, hand);
            manager.addNmeaListener(TALK, hand);
        } catch (SecurityException | IllegalArgumentException e) {
            stop();
            return;
        }
        synchronized (Gps.class) {
            began = SystemClock.elapsedRealtime();
            clear();
        }
        hand.postDelayed(Gps::check, CHECK_MS);
    }

    private static void check() {
        synchronized (Gps.class) {
            if (SystemClock.elapsedRealtime() < until) {
                hand.postDelayed(Gps::check, CHECK_MS);
                return;
            }
        }
        stop();
    }

    private static void stop() {
        manager.removeUpdates(WHERE);
        manager.unregisterGnssStatusCallback(SKY);
        manager.removeNmeaListener(TALK);
        synchronized (Gps.class) {
            running = false;
            clear();
        }
    }

    private static void clear() {
        seen = used = 0;
        stars = new ArrayList<>();
        firstMs = -1;
        heldSince = -1;
    }

    /**
     * {"has" (Android has one to ask), "may", "on" (Android's Location), "running", "ran_s", "seen", "used", "chip", "fix": {"lat",
     * "lon", "alt", "time", "kmh", "course", "acc" (metres), "hdop"} or null, "age_ms"}. And for the GPS status page "stars", "mode" (3: in all
     * three directions), "pdop", "vdop", "first_s" and "held_s" (how long the first fix took, and how long there has been one)
     */
    public static synchronized String state(Context c) {
        long now = SystemClock.elapsedRealtime();
        try {
            boolean has = Tablet.gps(c);
            LocationManager m = (LocationManager) c.getSystemService(Context.LOCATION_SERVICE);
            JSONObject o = new JSONObject().put("has", has).put("may", may(c)).put("on", has && m.isProviderEnabled(LocationManager.GPS_PROVIDER))
                    .put("running", running).put("ran_s", running && began > 0 ? (now - began) / 1000 : 0)
                    .put("seen", now - skyAt < 10000 ? seen : 0).put("used", now - skyAt < 10000 ? used : 0)
                    .put("chip", has && Build.VERSION.SDK_INT >= 28 && m.getGnssHardwareModelName() != null ? m.getGnssHardwareModelName() : JSONObject.NULL)
                    .put("fix", JSONObject.NULL);
            JSONArray sky = new JSONArray();
            if (now - skyAt < 10000) for (Object[] a : stars) {
                JSONArray one = new JSONArray();
                for (Object v : a) one.put(v);
                sky.put(one);
            }
            o.put("stars", sky).put("mode", now - modeAt < 3000 ? mode : 0);
            if (now - modeAt < 3000 && !Double.isNaN(vdop) && !Double.isNaN(pdop)) o.put("vdop", vdop).put("pdop", pdop);
            if (running && firstMs >= 0) o.put("first_s", Math.round(firstMs / 1000.0));
            Location l = last;
            if (l == null) return o.toString();
            if (running && heldSince >= 0) o.put("held_s", Math.max(0, now - heldSince) / 1000);
            boolean also = Math.abs(alsoAt - l.getElapsedRealtimeNanos() / 1000000) < 3000;
            return o.put("age_ms", Math.max(0, now - l.getElapsedRealtimeNanos() / 1000000)).put("fix", new JSONObject()
                    .put("lat", l.getLatitude()).put("lon", l.getLongitude()).put("time", l.getTime() / 1000)
                    .put("alt", also && !Double.isNaN(alt) ? Math.round(alt) : JSONObject.NULL)
                    .put("kmh", l.hasSpeed() ? Math.round(l.getSpeed() * 36) / 10.0 : JSONObject.NULL)
                    .put("course", l.hasBearing() ? Math.round(l.getBearing()) % 360 : JSONObject.NULL)
                    .put("acc", l.hasAccuracy() ? Math.round(l.getAccuracy() * 10) / 10.0 : JSONObject.NULL)
                    .put("hdop", also && !Double.isNaN(hdop) ? hdop : JSONObject.NULL)).toString();
        } catch (JSONException e) {
            throw new IllegalStateException(e);
        }
    }
}
