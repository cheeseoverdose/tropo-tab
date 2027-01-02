package tropo.tab;

import android.Manifest;
import android.annotation.SuppressLint;
import android.app.Activity;
import android.content.ActivityNotFoundException;
import android.content.ClipData;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.graphics.Color;
import android.net.Uri;
import android.os.Build;
import android.os.Handler;
import android.os.Looper;
import android.os.Message;
import android.provider.MediaStore;
import android.provider.Settings;
import android.util.Base64;
import android.util.Log;
import android.view.View;
import android.view.WindowManager;
import android.webkit.ConsoleMessage;
import android.webkit.CookieManager;
import android.webkit.JavascriptInterface;
import android.webkit.PermissionRequest;
import android.webkit.RenderProcessGoneDetail;
import android.webkit.URLUtil;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Toast;

import org.json.JSONObject;

import java.io.ByteArrayInputStream;
import java.io.File;
import java.io.IOException;
import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;

/**
 * The Pi's pages in a window of the app, and what a browser does around them: files picked and saved, new windows, the
 * microphone, links to elsewhere (those open in the tablet's browser). Only the panel's own pages are ever loaded here.
 */
@SuppressLint("ViewConstructor")
final class Web extends WebView {
    private static final int PICK = 71, ALLOW = 72, RECORD = 73;
    private static final Map<String, String[]> WHAT = new HashMap<>();

    static {
        WHAT.put("microphone", new String[] {Manifest.permission.RECORD_AUDIO});
        WHAT.put("camera", new String[] {Manifest.permission.CAMERA});
        WHAT.put("files", new String[] {Manifest.permission.READ_EXTERNAL_STORAGE, Manifest.permission.WRITE_EXTERNAL_STORAGE});
        WHAT.put("location", new String[] {Manifest.permission.ACCESS_FINE_LOCATION});
    }

    private final Activity activity;
    private ValueCallback<Uri[]> picking;
    private File shot;
    private final List<Asked> asked = new ArrayList<>();
    private boolean forget, voice;
    /** Told when a page has come, or hasn't */
    Runnable loaded, lost;

    private static final class Asked {
        String what;
        Runnable then;
        PermissionRequest page;
    }

    @SuppressLint({"SetJavaScriptEnabled", "AddJavascriptInterface"})
    Web(Activity a) {
        super(a);
        activity = a;
        setBackgroundColor(Color.rgb(11, 16, 20));
        WebSettings s = getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setUseWideViewPort(true);
        s.setLoadWithOverviewMode(true);
        s.setBuiltInZoomControls(true);
        s.setDisplayZoomControls(false);
        s.setAllowFileAccess(false);
        s.setAllowContentAccess(false);
        s.setGeolocationEnabled(false);
        s.setMediaPlaybackRequiresUserGesture(false);
        s.setSupportMultipleWindows(true);
        s.setJavaScriptCanOpenWindowsAutomatically(true);
        s.setTextZoom(100);
        setOverScrollMode(View.OVER_SCROLL_NEVER);
        setSoundEffectsEnabled(false);          // (what a tap sounds like is Sfx's: Android's own click would go into a radio's cable as well)
        if (Build.VERSION.SDK_INT >= 26) setRendererPriorityPolicy(RENDERER_PRIORITY_IMPORTANT, true);
        addJavascriptInterface(new Js(), "TropoTab");
        setWebViewClient(new Client());
        setWebChromeClient(new Chrome());
        setDownloadListener((url, agent, how, type, n) -> download(url, URLUtil.guessFileName(url, how, type), type));
    }

    /** The pass that lets this window in at the panel's door, then the page */
    void open(String path) {
        String at = PanelService.address, pass = PanelService.pass;
        if (at == null) return;
        CookieManager c = CookieManager.getInstance();
        c.setAcceptCookie(true);
        c.setCookie(at, "tab=" + pass + "; path=/; HttpOnly; SameSite=Strict");
        loadUrl(at + path);
    }

    static boolean ours(Uri u) {
        String at = PanelService.address;
        return at != null && u != null && (u.getScheme() + "://" + u.getEncodedAuthority()).equals(at);
    }

    /** To there, with nothing to go back to: as if it had been opened there */
    void home(String url) {
        forget = true;
        loadUrl(url);
    }

    /** Runs some of the page's own script (tab.js's part of it, where it has one) */
    void js(String code) {
        evaluateJavascript("window.tropoTab && (" + code + ")", null);
    }

    void outside(Uri u) {
        try {
            activity.startActivity(new Intent(Intent.ACTION_VIEW, u).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
        } catch (ActivityNotFoundException | SecurityException e) {
            toast("No app on the tablet can open that");
        }
    }

    void toast(String t) {
        activity.runOnUiThread(() -> Toast.makeText(activity, t, Toast.LENGTH_LONG).show());
    }

    private void window(Uri u) {
        if (ours(u)) activity.startActivity(new Intent(activity, ViewActivity.class).putExtra("path", u.toString()
                .substring(PanelService.address.length())));
        else outside(u);
    }

    private final class Client extends WebViewClient {
        private boolean bad;

        @Override
        public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest r) {
            if (ours(r.getUrl())) return false;
            outside(r.getUrl());
            return true;
        }

        @Override
        public void onPageStarted(WebView v, String url, android.graphics.Bitmap icon) {
            bad = false;
        }

        @Override
        public void onReceivedError(WebView v, WebResourceRequest r, WebResourceError e) {
            if (r.isForMainFrame()) {
                bad = true;
                Log.w("TropoTab", "The page: " + e.getDescription());
                if (lost != null) lost.run();
            }
        }

        @Override
        public void onPageFinished(WebView v, String url) {
            if (forget) {
                forget = false;
                clearHistory();
            }
            if (!bad && loaded != null) loaded.run();
        }

        @Override
        public boolean onRenderProcessGone(WebView v, RenderProcessGoneDetail d) {
            // Android needed the memory, or the page's part of the browser fell over: the window made again
            Log.w("TropoTab", "The page's process went");
            activity.recreate();
            return true;
        }
    }

    private final class Chrome extends WebChromeClient {
        @Override
        public boolean onConsoleMessage(ConsoleMessage m) {
            if (m.messageLevel() == ConsoleMessage.MessageLevel.ERROR || m.messageLevel() == ConsoleMessage.MessageLevel.WARNING)
                Log.w("TropoTab.page", m.message() + " (" + m.sourceId() + ":" + m.lineNumber() + ")");
            return true;
        }

        @Override
        public boolean onCreateWindow(WebView v, boolean dialog, boolean gesture, Message result) {
            // Android tells where a new window goes only to a window: one that is never shown takes it and passes it on
            WebView w = new WebView(activity);
            w.setWebViewClient(new WebViewClient() {
                @Override
                public boolean shouldOverrideUrlLoading(WebView x, WebResourceRequest r) {
                    window(r.getUrl());
                    // (not x.post: a view that is in no window never gets round to what is posted to it, and stayed for good)
                    new Handler(Looper.getMainLooper()).post(x::destroy);
                    return true;
                }
            });
            ((WebView.WebViewTransport) result.obj).setWebView(w);
            result.sendToTarget();
            return true;
        }

        @Override
        public void onPermissionRequest(PermissionRequest r) {
            boolean mic = false;
            for (String s : r.getResources()) mic |= PermissionRequest.RESOURCE_AUDIO_CAPTURE.equals(s);
            if (!mic || !ours(r.getOrigin().buildUpon().path("").build())) {
                r.deny();
                return;
            }
            Asked a = new Asked();
            a.page = r;
            ask("microphone", a);
        }

        @Override
        public boolean onShowFileChooser(WebView v, ValueCallback<Uri[]> back, FileChooserParams p) {
            if (picking != null) picking.onReceiveValue(null);
            picking = back;
            pick(p.getAcceptTypes(), p.getMode() == FileChooserParams.MODE_OPEN_MULTIPLE);
            return true;
        }
    }

    // --- Files picked -------------------------------------------------------------------------------------------------------

    private void pick(String[] accept, boolean many) {
        List<String> types = new ArrayList<>();
        for (String some : accept) for (String t : some.split(",")) if (t.trim().contains("/")) types.add(t.trim());
        Intent i = new Intent(Intent.ACTION_GET_CONTENT).addCategory(Intent.CATEGORY_OPENABLE)
                .setType(types.size() == 1 ? types.get(0) : "*/*").putExtra(Intent.EXTRA_ALLOW_MULTIPLE, many);
        if (types.size() > 1) i.putExtra(Intent.EXTRA_MIME_TYPES, types.toArray(new String[0]));
        Intent ask = Intent.createChooser(i, null);
        shot = null;
        if (types.contains("image/*") && Tablet.may(activity, Manifest.permission.CAMERA)) {
            shot = new File(Files.folder(activity), "photo.jpg");
            shot.delete();
            Uri u = Files.uri(activity, shot);
            Intent c = new Intent(MediaStore.ACTION_IMAGE_CAPTURE).putExtra(MediaStore.EXTRA_OUTPUT, u)
                    .addFlags(Intent.FLAG_GRANT_WRITE_URI_PERMISSION | Intent.FLAG_GRANT_READ_URI_PERMISSION);
            c.setClipData(ClipData.newRawUri(null, u));
            if (c.resolveActivity(activity.getPackageManager()) != null)
                ask.putExtra(Intent.EXTRA_INITIAL_INTENTS, new Intent[] {c});
        }
        try {
            activity.startActivityForResult(ask, PICK);
        } catch (ActivityNotFoundException e) {
            picked(Activity.RESULT_CANCELED, null);
            toast("No app on the tablet can choose files");
        }
    }

    private void picked(int code, Intent data) {
        ValueCallback<Uri[]> back = picking;
        picking = null;
        if (back == null) return;
        List<Uri> got = new ArrayList<>();
        if (code == Activity.RESULT_OK) {
            if (data != null && data.getClipData() != null)
                for (int k = 0; k < data.getClipData().getItemCount(); k++) got.add(data.getClipData().getItemAt(k).getUri());
            else if (data != null && data.getData() != null) got.add(data.getData());
            else if (shot != null && shot.length() > 0) got.add(Files.uri(activity, shot));
        }
        back.onReceiveValue(got.isEmpty() ? null : got.toArray(new Uri[0]));
    }

    boolean result(int request, int code, Intent data) {
        if (request == RECORD) {
            // (once Android's question is off the screen, so that it isn't the first thing in the film)
            boolean with = voice;
            postDelayed(() -> {
                Recorder.begin(activity.getApplicationContext(), code, data, with);
                js("tropoTab.records()");
            }, 500);
            return true;
        }
        if (request != PICK) return false;
        picked(code, data);
        return true;
    }

    // --- Files saved ----------------------------------------------------------------------------------------------------------

    /** One of the panel's own files, as it is */
    void keep(String url, String type) {
        download(url, URLUtil.guessFileName(url, null, type), type);
    }

    private void download(String url, String name, String type) {
        if (!ours(Uri.parse(url))) {
            outside(Uri.parse(url));
            return;
        }
        String cookie = CookieManager.getInstance().getCookie(url);
        saving(() -> {
            HttpURLConnection h = (HttpURLConnection) new URL(url).openConnection();
            if (cookie != null) h.setRequestProperty("Cookie", cookie);
            if (h.getResponseCode() != 200) throw new IOException("the panel answered " + h.getResponseCode());
            return h.getInputStream();
        }, name, type);
    }

    private interface From {
        InputStream open() throws IOException;
    }

    private void saving(From from, String name, String type) {
        Runnable go = () -> new Thread(() -> {
            try (InputStream in = from.open()) {
                toast("Saved to Downloads: " + Files.save(activity, name, type, in));
            } catch (IOException | RuntimeException e) {
                toast("Not saved: " + e.getMessage());
            }
        }, "save").start();
        if (Build.VERSION.SDK_INT >= 29 || Tablet.may(activity, Manifest.permission.WRITE_EXTERNAL_STORAGE)) go.run();
        else activity.runOnUiThread(() -> {
            Asked a = new Asked();
            a.then = go;
            ask("files", a);
        });
    }

    // --- What the user allows ----------------------------------------------------------------------------------------------------

    private void ask(String what, Asked a) {
        a.what = what;
        String[] all = WHAT.get(what);
        if (all == null) return;
        asked.add(a);
        activity.requestPermissions(all, ALLOW);
    }

    boolean allowed(int request, String[] names, int[] how) {
        if (request != ALLOW) return false;
        List<Asked> now = new ArrayList<>(asked);
        asked.clear();
        for (Asked a : now) {
            boolean yes = true;
            for (String p : WHAT.get(a.what)) yes &= Tablet.may(activity, p);
            if (a.page != null) {
                if (yes) a.page.grant(new String[] {PermissionRequest.RESOURCE_AUDIO_CAPTURE});
                else a.page.deny();
            } else if (a.then != null) {
                if (yes) a.then.run();
                else toast("Not saved. Tropo Tab isn't allowed to use the tablet's storage");
            }
            // Said no to for good: Android doesn't ask again, only its own page for the app can change it
            boolean never = !yes && names.length > 0 && how.length > 0 && how[0] == PackageManager.PERMISSION_DENIED
                    && !activity.shouldShowRequestPermissionRationale(names[0]);
            js("tropoTab.allowed(" + JSONObject.quote(a.what) + "," + yes + "," + never + ")");
        }
        return true;
    }

    // --- What the page can ask of the app (window.TropoTab) ---------------------------------------------------------------------------

    private final class Js {
        /** Android's question about the microphone, the camera, files or location; tropoTab.allowed() gets the answer */
        @JavascriptInterface
        public void allow(String what) {
            activity.runOnUiThread(() -> ask(what, new Asked()));
        }

        /** Android's question about a cable it doesn't let the app use yet */
        @JavascriptInterface
        public void askCable() {
            activity.runOnUiThread(() -> Usb.ask(activity));
        }

        /** One of Android's own settings pages: app, bluetooth, location or wifi; all: the first of them */
        @JavascriptInterface
        public void settings(String which) {
            String a = which.equals("bluetooth") ? Settings.ACTION_BLUETOOTH_SETTINGS : which.equals("location")
                    ? Settings.ACTION_LOCATION_SOURCE_SETTINGS : which.equals("wifi") ? Settings.ACTION_WIFI_SETTINGS
                    : which.equals("all") ? Settings.ACTION_SETTINGS
                    : Settings.ACTION_APPLICATION_DETAILS_SETTINGS;
            Intent i = new Intent(a);
            if (a.equals(Settings.ACTION_APPLICATION_DETAILS_SETTINGS))
                i.setData(Uri.fromParts("package", activity.getPackageName(), null));
            activity.runOnUiThread(() -> {
                try {
                    activity.startActivity(i);
                } catch (ActivityNotFoundException e) {
                    toast("This tablet doesn't have that page");
                }
            });
        }

        /** Whether the tablet has a web browser */
        @JavascriptInterface
        public boolean browser() {
            return Tablet.browser(activity) != null;
        }

        /** The tablet's web browser over this window, with what was open in it. The tablet's Home button brings Tropo back where it
         * has the tablet to itself; elsewhere as from any other app */
        @JavascriptInterface
        public void browse() {
            activity.runOnUiThread(() -> {
                try {
                    Intent i = Tablet.browser(activity);
                    if (i == null) throw new ActivityNotFoundException();
                    activity.startActivity(i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
                } catch (ActivityNotFoundException | SecurityException e) {
                    toast("This tablet has no web browser");
                }
            });
        }

        /** Claude, over this window: its own app where that is on the tablet, else its page in the tablet's web browser. You sign in there yourself; Tropo sees nothing of it */
        @JavascriptInterface
        public void claude() {
            activity.runOnUiThread(() -> {
                try {
                    Intent i = Tablet.claude(activity);
                    if (i == null) throw new ActivityNotFoundException();
                    activity.startActivity(i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
                } catch (ActivityNotFoundException | SecurityException e) {
                    toast("This tablet has no web browser");
                }
            });
        }

        /** One of Tropo's sounds, by its name and what it is for (Sfx); rate: so many times as high; full: as loud as it goes */
        @JavascriptInterface
        public void sound(String name, int kind, double rate, boolean full) {
            Sfx.play(activity, name, kind, (float) rate, full);
        }

        /** Which of them sound, and how loud: 0 to 100 */
        @JavascriptInterface
        public void sounds(boolean touch, boolean news, boolean warnings, int percent) {
            Sfx.set(activity, touch, news, warnings, percent);
        }

        /** What was the last of them, and how it went: Sfx.last() */
        @JavascriptInterface
        public String sounded() {
            return Sfx.last(activity);
        }

        /** The screen kept on while this window is in front */
        @JavascriptInterface
        public void keepOn(boolean yes) {
            activity.runOnUiThread(() -> {
                if (yes) activity.getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
                else activity.getWindow().clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
            });
        }

        /** This window's own light turned down as far as it goes, or back to the tablet's: for a photo of the stars */
        @JavascriptInterface
        public void dim(boolean yes) {
            activity.runOnUiThread(() -> {
                WindowManager.LayoutParams p = activity.getWindow().getAttributes();
                p.screenBrightness = yes ? 0.01f : WindowManager.LayoutParams.BRIGHTNESS_OVERRIDE_NONE;
                activity.getWindow().setAttributes(p);
            });
        }

        /** The screen recorded from now on, with the microphone or without: Android asks first. How it goes is in recording() */
        @JavascriptInterface
        public void record(boolean withVoice) {
            activity.runOnUiThread(() -> {
                voice = withVoice && Tablet.may(activity, Manifest.permission.RECORD_AUDIO);
                try {
                    Intent i = Recorder.question(activity);
                    if (i == null) throw new ActivityNotFoundException();
                    activity.startActivityForResult(i, RECORD);
                } catch (ActivityNotFoundException e) {
                    toast("This tablet can't record its screen");
                }
            });
        }

        @JavascriptInterface
        public void recordEnd() {
            Recorder.end();
        }

        /** {"on", "seconds", "bytes", "last", "error"} (Recorder.java) */
        @JavascriptInterface
        public String recording() {
            return Recorder.state();
        }

        /** A picture of this window: tropoTab.pictured() gets its name, or why there is none */
        @JavascriptInterface
        public void screenshot() {
            activity.runOnUiThread(() -> Recorder.picture(activity, (name, error) -> activity.runOnUiThread(() ->
                    js("tropoTab.pictured(" + (name == null ? "null" : JSONObject.quote(name)) + "," + (error == null ? "null" : JSONObject.quote(error)) + ")"))));
        }

        /** A file the page made itself, in base64, into Downloads */
        @JavascriptInterface
        public void save(String name, String type, String data) {
            byte[] b = Base64.decode(data, Base64.DEFAULT);
            saving(() -> new ByteArrayInputStream(b), name, type == null || type.isEmpty() ? null : type);
        }

        /** An update the panel has fetched and checked, to Android's own installer (which asks, and checks its signature) */
        @JavascriptInterface
        public void install(String name) {
            File f = new File(Files.folder(activity), new File(name).getName());
            if (!f.getName().endsWith(".apk") || !f.isFile()) return;
            activity.runOnUiThread(() -> {
                try {
                    activity.startActivity(new Intent(Intent.ACTION_VIEW).setDataAndType(Files.uri(activity, f), Files.type(f.getName()))
                            .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION | Intent.FLAG_ACTIVITY_NEW_TASK));
                } catch (ActivityNotFoundException e) {
                    toast("This tablet can't install it");
                }
            });
        }

        @JavascriptInterface
        public void quit() {
            PanelService.quit(activity);
        }

        /** This window closed (a page opened in one of its own) */
        @JavascriptInterface
        public void close() {
            if (activity instanceof ViewActivity) activity.runOnUiThread(activity::finish);
        }
    }
}
