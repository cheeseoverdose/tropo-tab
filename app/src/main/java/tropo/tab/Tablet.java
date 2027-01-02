package tropo.tab;

import android.Manifest;
import android.annotation.SuppressLint;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.content.pm.PackageInfo;
import android.content.pm.PackageManager;
import android.content.pm.ResolveInfo;
import android.location.LocationManager;
import android.net.ConnectivityManager;
import android.net.LinkProperties;
import android.net.Network;
import android.net.NetworkCapabilities;
import android.net.RouteInfo;
import android.net.Uri;
import android.net.wifi.WifiInfo;
import android.net.wifi.WifiManager;
import android.os.BatteryManager;
import android.os.Build;
import android.os.Environment;
import android.os.StatFs;
import android.os.SystemClock;
import android.os.storage.StorageManager;
import android.os.storage.StorageVolume;
import android.webkit.WebView;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.io.File;
import java.net.Inet4Address;
import java.net.InetAddress;
import java.net.InterfaceAddress;
import java.net.NetworkInterface;
import java.net.SocketException;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;

/** What the panel's page tells of the tablet itself, each as JSON for Python (tropotab/tablet.py) */
public final class Tablet {
    private Tablet() {}

    static boolean may(Context c, String permission) {
        return c.checkSelfPermission(permission) == PackageManager.PERMISSION_GRANTED;
    }

    private static int battery(Context c, String what) {
        Intent b = c.registerReceiver(null, new IntentFilter(Intent.ACTION_BATTERY_CHANGED));
        return b == null ? -1 : b.getIntExtra(what, -1);
    }

    /** The battery in per cent, -1 when it isn't known */
    static int percent(Context c) {
        int level = battery(c, BatteryManager.EXTRA_LEVEL), scale = battery(c, BatteryManager.EXTRA_SCALE);
        return level < 0 || scale <= 0 ? -1 : 100 * level / scale;
    }

    static boolean charging(Context c) {
        int s = battery(c, BatteryManager.EXTRA_STATUS);
        return s == BatteryManager.BATTERY_STATUS_CHARGING || s == BatteryManager.BATTERY_STATUS_FULL;
    }

    /** What changes from one look to the next */
    public static String now(Context c) {
        try {
            JSONObject o = new JSONObject().put("uptime", SystemClock.elapsedRealtime() / 1000).put("battery", percent(c))
                    .put("charging", charging(c)).put("battery_c", battery(c, BatteryManager.EXTRA_TEMPERATURE) / 10.0)
                    .put("free_mb", new StatFs(c.getFilesDir().getPath()).getAvailableBytes() >> 20)
                    .put("addresses", addresses());
            JSONObject may = new JSONObject();
            may.put("microphone", may(c, Manifest.permission.RECORD_AUDIO));
            may.put("camera", may(c, Manifest.permission.CAMERA));
            may.put("files", may(c, Manifest.permission.READ_EXTERNAL_STORAGE));
            may.put("location", may(c, Manifest.permission.ACCESS_FINE_LOCATION));
            return o.put("may", may).put("bluetooth", Ble.trouble(c) == null ? JSONObject.NULL : Ble.trouble(c)).toString();
        } catch (JSONException e) {
            throw new IllegalStateException(e);
        }
    }

    /** What stays as it is while the app runs */
    @SuppressLint("HardwareIds")
    public static String about(Context c) {
        try {
            PackageInfo p = c.getPackageManager().getPackageInfo(c.getPackageName(), 0);
            return new JSONObject().put("model", Build.MANUFACTURER + " " + Build.MODEL).put("android", Build.VERSION.RELEASE)
                    .put("sdk", Build.VERSION.SDK_INT).put("abi", Build.SUPPORTED_ABIS[0])
                    .put("version", p.versionName).put("code", p.versionCode)
                    .put("debug", App.debug(c))
                    .put("has_camera", c.getPackageManager().hasSystemFeature(PackageManager.FEATURE_CAMERA_ANY))
                    .put("has_usb_host", c.getPackageManager().hasSystemFeature(PackageManager.FEATURE_USB_HOST))
                    .put("total_mb", new StatFs(c.getFilesDir().getPath()).getTotalBytes() >> 20).toString();
        } catch (JSONException | PackageManager.NameNotFoundException e) {
            throw new IllegalStateException(e);
        }
    }

    /** Where a packet for everybody on a network goes: each network's own address for that (Tropo Chat) */
    public static String everybody() {
        JSONArray a = new JSONArray();
        try {
            for (NetworkInterface i : Collections.list(NetworkInterface.getNetworkInterfaces())) {
                if (!i.isUp() || i.isLoopback() || i.isPointToPoint()) continue;
                for (InterfaceAddress x : i.getInterfaceAddresses())
                    if (x.getBroadcast() != null) a.put(x.getBroadcast().getHostAddress());
            }
        } catch (SocketException | NullPointerException e) {
            // no network
        }
        return a.toString();
    }

    /** The tablet's addresses on the Wi-Fi it is on (or on a cable's network) */
    private static JSONArray addresses() {
        JSONArray out = new JSONArray();
        try {
            for (NetworkInterface i : Collections.list(NetworkInterface.getNetworkInterfaces())) {
                if (i.isLoopback() || !i.isUp() || i.isPointToPoint()) continue;
                for (InetAddress a : Collections.list(i.getInetAddresses()))
                    if (a instanceof Inet4Address && !a.isLinkLocalAddress()) out.put(a.getHostAddress());
            }
        } catch (SocketException | NullPointerException e) {
            // no network
        }
        return out;
    }

    /** {"online", "free" (no charge by the megabyte: a home's Wi-Fi), "wifi" (its name, where Android tells), "gateway" (who
     * the network goes through: a phone, on its hotspot)} */
    public static String network(Context c) {
        try {
            JSONObject o = new JSONObject().put("online", false).put("free", false).put("wifi", JSONObject.NULL).put("gateway", JSONObject.NULL);
            ConnectivityManager m = (ConnectivityManager) c.getSystemService(Context.CONNECTIVITY_SERVICE);
            Network n = m == null ? null : m.getActiveNetwork();
            NetworkCapabilities k = n == null ? null : m.getNetworkCapabilities(n);
            if (k == null) return o.toString();
            LinkProperties links = m.getLinkProperties(n);
            if (links != null) for (RouteInfo r : links.getRoutes())
                if (r.isDefaultRoute() && r.getGateway() instanceof Inet4Address) o.put("gateway", r.getGateway().getHostAddress());
            o.put("online", k.hasCapability(NetworkCapabilities.NET_CAPABILITY_INTERNET)
                    && k.hasCapability(NetworkCapabilities.NET_CAPABILITY_VALIDATED));
            o.put("free", k.hasCapability(NetworkCapabilities.NET_CAPABILITY_NOT_METERED));
            if (k.hasTransport(NetworkCapabilities.TRANSPORT_WIFI)) {
                WifiManager w = (WifiManager) c.getApplicationContext().getSystemService(Context.WIFI_SERVICE);
                WifiInfo i = w == null ? null : w.getConnectionInfo();
                String s = i == null ? null : i.getSSID();
                if (s != null && s.length() > 2 && s.startsWith("\"")) o.put("wifi", s.substring(1, s.length() - 1));
            }
            return o.toString();
        } catch (JSONException e) {
            throw new IllegalStateException(e);
        }
    }

    /** The memory card in the slot and USB sticks: [{"path", "name", "usb", "own"}], where the app may read them; own: the folder there that is the app's, to write in */
    public static String cards(Context c) {
        JSONArray out = new JSONArray();
        StorageManager m = (StorageManager) c.getSystemService(Context.STORAGE_SERVICE);
        // Each volume gives the app a folder of its own: what is above it is the volume
        for (File f : c.getExternalFilesDirs(null)) {
            if (f == null || !Environment.MEDIA_MOUNTED.equals(Environment.getExternalStorageState(f))) continue;
            StorageVolume v = m == null ? null : m.getStorageVolume(f);
            if (v == null || !v.isRemovable()) continue;
            int at = f.getPath().indexOf("/Android/");
            if (at <= 0) continue;
            String name = v.getDescription(c);
            try {
                out.put(new JSONObject().put("path", f.getPath().substring(0, at)).put("name", name).put("own", f.getPath())
                        .put("usb", name != null && name.toLowerCase(java.util.Locale.ROOT).contains("usb")));
            } catch (JSONException e) {
                throw new IllegalStateException(e);
            }
        }
        return out.toString();
    }

    /** Whether the tablet has a satellite receiver of its own */
    static boolean gps(Context c) {
        LocationManager l = (LocationManager) c.getSystemService(Context.LOCATION_SERVICE);
        return l != null && l.getAllProviders().contains(LocationManager.GPS_PROVIDER);
    }

    /** What opens the tablet's web browser, as it was left: the one Android has set for web pages, or where it would ask which,
     * the first of them. null when there is none */
    static Intent browser(Context c) {
        PackageManager p = c.getPackageManager();
        Intent page = new Intent(Intent.ACTION_VIEW, Uri.parse("https://github.com/")).addCategory(Intent.CATEGORY_BROWSABLE);
        List<ResolveInfo> all = new ArrayList<>(p.queryIntentActivities(page, PackageManager.MATCH_DEFAULT_ONLY));
        ResolveInfo set = p.resolveActivity(page, PackageManager.MATCH_DEFAULT_ONLY);
        if (set != null) all.add(0, set);
        for (ResolveInfo r : all) {
            Intent i = p.getLaunchIntentForPackage(r.activityInfo.packageName);     // (Android's own question has none)
            if (i != null) return i;
        }
        return null;
    }

    static final String CLAUDE = "com.anthropic.claude";

    /** What opens Claude: its own app, which comes from Google Play and so isn't on a tablet without it, or else its page in the web browser. null when there is no browser either */
    static Intent claude(Context c) {
        Intent app = c.getPackageManager().getLaunchIntentForPackage(CLAUDE);
        if (app != null) return app;
        Intent web = browser(c);
        if (web == null || web.getComponent() == null) return null;
        return new Intent(Intent.ACTION_VIEW, Uri.parse("https://claude.ai/new")).addCategory(Intent.CATEGORY_BROWSABLE).setPackage(web.getComponent().getPackageName());
    }

    /** Which version of Tropo Tab this is */
    static String version(Context c) {
        try {
            return c.getPackageManager().getPackageInfo(c.getPackageName(), 0).versionName;
        } catch (PackageManager.NameNotFoundException e) {
            return "";
        }
    }

    /** The browser part of Android that draws the page: its version ("138.0.7204.63"), or "" */
    static String webView(Context c) {
        PackageInfo p = null;
        if (Build.VERSION.SDK_INT >= 26) p = WebView.getCurrentWebViewPackage();
        String[] names = {"com.google.android.webview", "com.android.chrome", "com.android.webview"};
        // (Up to Android 9 Chrome itself draws other apps' pages, unless it is switched off)
        if (Build.VERSION.SDK_INT >= 24 && Build.VERSION.SDK_INT < 26)
            names = new String[] {"com.android.chrome", "com.google.android.webview", "com.android.webview"};
        for (String n : names) {
            if (p != null) break;
            try {
                p = c.getPackageManager().getPackageInfo(n, 0);
                if (!p.applicationInfo.enabled) p = null;
            } catch (PackageManager.NameNotFoundException e) {
                // not this one
            }
        }
        return p == null || p.versionName == null ? "" : p.versionName;
    }
}
