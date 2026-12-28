package tropo.tab;

import android.annotation.SuppressLint;
import android.content.Context;
import android.net.wifi.ScanResult;
import android.net.wifi.WifiConfiguration;
import android.net.wifi.WifiInfo;
import android.net.wifi.WifiManager;
import android.os.Build;
import android.os.SystemClock;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.util.ArrayList;
import java.util.Collections;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;

/**
 * The tablet's Wi-Fi on Tropo's own page, where Tropo has the tablet (Owner): the networks there are, one joined, one
 * forgotten. Android lets an app do this for the whole tablet only then. Networks that want more than a password (a
 * company's, a hidden one, a fixed address) are for Android's own page.
 */
@SuppressLint("MissingPermission")
@SuppressWarnings("deprecation")
public final class Wifi {
    private static final long LONGEST_MS = 35000, SETTLES_MS = 4000, LOOK_MS = 20000;
    /** The one being joined, and how the last one went */
    private static String joining, failed, why;
    private static int id = -1;
    private static boolean isNew;
    private static long since, looked;

    private Wifi() {}

    private static WifiManager wifi(Context c) {
        return (WifiManager) c.getApplicationContext().getSystemService(Context.WIFI_SERVICE);
    }

    private static String name(String ssid) {
        return ssid != null && ssid.length() > 2 && ssid.startsWith("\"") && ssid.endsWith("\"")
                ? ssid.substring(1, ssid.length() - 1) : null;
    }

    private static List<WifiConfiguration> saved(WifiManager w) {
        List<WifiConfiguration> s = w.getConfiguredNetworks();
        return s == null ? Collections.emptyList() : s;
    }

    private static WifiConfiguration saved(WifiManager w, String name) {
        for (WifiConfiguration k : saved(w)) if (name.equals(name(k.SSID))) return k;
        return null;
    }

    /** What a network wants: "open", "wpa" (a password), "sae" (WPA3's), or "other" */
    private static String wants(ScanResult r) {
        String s = r.capabilities;
        if (s.contains("PSK")) return "wpa";
        if (s.contains("SAE")) return "sae";
        return s.contains("EAP") || s.contains("WEP") || s.contains("OWE") || s.contains("WAPI") ? "other" : "open";
    }

    /** The one it is on now, connected and with an address, or null */
    private static WifiInfo now(WifiManager w) {
        WifiInfo i = w.getConnectionInfo();
        return i != null && i.getNetworkId() != -1 && i.getIpAddress() != 0 && name(i.getSSID()) != null ? i : null;
    }

    // --- How it is ------------------------------------------------------------------------------------------------------------

    /** {"has", "on", "now": {"name", "level" (0 to 4), "address", "mbps", "ghz"}, "joining", "failed": {"name", "why"}, "near":
     *  [{"name", "level", "wants", "saved"}] the strongest first, "saved": [those that aren't near]}. look: have it look round */
    public static synchronized String state(Context c, boolean look) {
        try {
            JSONObject o = new JSONObject();
            WifiManager w = wifi(c);
            if (w == null || !c.getPackageManager().hasSystemFeature("android.hardware.wifi")) return o.put("has", false).toString();
            boolean on = w.isWifiEnabled();
            o.put("has", true).put("on", on);
            if (look && on && SystemClock.elapsedRealtime() - looked > LOOK_MS) {
                looked = SystemClock.elapsedRealtime();
                w.startScan();
            }
            WifiInfo i = on ? now(w) : null;
            went(w, i);
            String at = i == null ? null : name(i.getSSID());
            if (i != null) {
                int a = i.getIpAddress();
                o.put("now", new JSONObject().put("name", at).put("level", WifiManager.calculateSignalLevel(i.getRssi(), 5))
                        .put("address", (a & 255) + "." + (a >> 8 & 255) + "." + (a >> 16 & 255) + "." + (a >> 24 & 255))
                        .put("mbps", i.getLinkSpeed()).put("ghz", i.getFrequency() > 4000 ? "5" : "2.4"));
            }
            if (joining != null) o.put("joining", joining);
            if (failed != null) o.put("failed", new JSONObject().put("name", failed).put("why", why));
            Set<String> kept = new HashSet<>();
            for (WifiConfiguration k : saved(w)) if (name(k.SSID) != null) kept.add(name(k.SSID));
            // One line for each name, by the strongest of its senders
            Map<String, ScanResult> best = new HashMap<>();
            if (on) for (ScanResult r : w.getScanResults()) {
                if (r.SSID == null || r.SSID.isEmpty()) continue;
                ScanResult b = best.get(r.SSID);
                if (b == null || r.level > b.level) best.put(r.SSID, r);
            }
            List<ScanResult> list = new ArrayList<>(best.values());
            list.sort((a, b) -> a.level != b.level ? b.level - a.level : a.SSID.compareTo(b.SSID));
            JSONArray near = new JSONArray(), far = new JSONArray();
            for (ScanResult r : list)
                near.put(new JSONObject().put("name", r.SSID).put("level", WifiManager.calculateSignalLevel(r.level, 5))
                        .put("wants", wants(r)).put("saved", kept.contains(r.SSID)));
            kept.removeAll(best.keySet());
            if (at != null) kept.remove(at);
            List<String> rest = new ArrayList<>(kept);
            Collections.sort(rest);
            for (String s : rest) far.put(s);
            return o.put("near", near).put("saved", far).toString();
        } catch (JSONException e) {
            throw new IllegalStateException(e);
        }
    }

    /** What became of the one that was to be joined */
    private static void went(WifiManager w, WifiInfo i) {
        if (joining == null) return;
        long t = SystemClock.elapsedRealtime() - since;
        if (i != null && joining.equals(name(i.getSSID()))) {
            joining = failed = why = null;
            return;
        }
        // (Android puts a network out of use when its password was refused; right after it was asked for it can still say so
        // from the time before)
        WifiConfiguration k = saved(w, joining);
        boolean refused = t > SETTLES_MS && k != null && k.status == WifiConfiguration.Status.DISABLED;
        if (!refused && t < LONGEST_MS) return;
        failed = joining;
        why = refused ? "It didn't let the tablet on: is the password right?" : "It didn't connect";
        joining = null;
        if (isNew && id != -1) w.removeNetwork(id);
        for (WifiConfiguration o : saved(w)) if (o.status == WifiConfiguration.Status.DISABLED && o.networkId != id)
            w.enableNetwork(o.networkId, false);
        w.reconnect();
    }

    // --- What it can be told --------------------------------------------------------------------------------------------------------

    public static synchronized void power(Context c, boolean on) {
        joining = failed = null;
        if (!wifi(c).setWifiEnabled(on)) throw new IllegalStateException("Android didn't switch the Wi-Fi");
        looked = 0;
    }

    /** One of the networks there are: with its password, or by what is kept of it (null) */
    public static synchronized void join(Context c, String name, String password) {
        WifiManager w = wifi(c);
        if (!w.isWifiEnabled()) throw new IllegalStateException("The Wi-Fi is off");
        String wants = null;
        for (ScanResult r : w.getScanResults()) if (name.equals(r.SSID)) wants = wants(r);
        WifiConfiguration old = saved(w, name);
        failed = null;
        if (old != null && password == null) {
            id = old.networkId;
            isNew = false;
        } else {
            if ("other".equals(wants)) throw new IllegalArgumentException("This one wants more than a password: join it in Android's settings");
            if (!"open".equals(wants) && (password == null || password.length() < 8 || password.length() > 63) &&
                    (password == null || !password.matches("[0-9A-Fa-f]{64}")))
                throw new IllegalArgumentException("A Wi-Fi password has 8 to 63 characters");
            WifiConfiguration k = new WifiConfiguration();
            k.SSID = "\"" + name + "\"";
            if ("open".equals(wants)) k.allowedKeyManagement.set(WifiConfiguration.KeyMgmt.NONE);
            else {
                k.preSharedKey = password.length() == 64 ? password : "\"" + password + "\"";
                if ("sae".equals(wants) && Build.VERSION.SDK_INT >= 31) k.setSecurityParams(WifiConfiguration.SECURITY_TYPE_SAE);
                else k.allowedKeyManagement.set(WifiConfiguration.KeyMgmt.WPA_PSK);
            }
            isNew = old == null;
            id = w.addNetwork(k);
            if (id == -1 && old != null) {              // kept with another password: made new
                w.removeNetwork(old.networkId);
                isNew = true;
                id = w.addNetwork(k);
            }
            if (id == -1) throw new IllegalStateException("Android didn't take this network");
            w.saveConfiguration();
        }
        joining = name;
        since = SystemClock.elapsedRealtime();
        if (!w.enableNetwork(id, true)) {
            joining = null;
            throw new IllegalStateException("Android didn't join it");
        }
    }

    public static synchronized void forget(Context c, String name) {
        WifiManager w = wifi(c);
        WifiConfiguration k = saved(w, name);
        if (name.equals(joining)) joining = null;
        if (name.equals(failed)) failed = null;
        if (k == null) return;
        if (!w.removeNetwork(k.networkId)) throw new IllegalStateException("Android kept it: forget it in Android's settings");
        w.saveConfiguration();
    }
}
