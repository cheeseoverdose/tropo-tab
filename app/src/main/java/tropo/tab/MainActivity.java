package tropo.tab;

import android.app.Activity;
import android.content.ActivityNotFoundException;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.Intent;
import android.content.res.Configuration;
import android.graphics.Color;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.view.Gravity;
import android.view.View;
import android.view.WindowInsets;
import android.widget.Button;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.ProgressBar;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;

import org.json.JSONObject;

import java.lang.ref.WeakReference;

/** The panel's page, the whole screen of it; before that how the start goes, and what is wrong where it doesn't start */
public final class MainActivity extends Activity {
    /** What the page is written for: an older browser part than this can't show it */
    static final int NEEDS = 88;
    private static WeakReference<MainActivity> shown = new WeakReference<>(null);

    private final Handler main = new Handler(Looper.getMainLooper());
    private FrameLayout all;
    private Web web;
    private LinearLayout start;
    private TextView says, more;
    private ProgressBar round;
    private Button one, two;
    private String at;
    private boolean here, anyway;

    @Override
    protected void onCreate(Bundle kept) {
        super.onCreate(kept);
        shown = new WeakReference<>(this);
        getWindow().setStatusBarColor(Color.rgb(16, 20, 24));
        getWindow().setNavigationBarColor(Color.rgb(16, 20, 24));
        all = new FrameLayout(this);
        all.setBackgroundColor(Color.rgb(16, 20, 24));
        web = new Web(this);
        web.setVisibility(View.INVISIBLE);
        web.loaded = this::here;
        web.lost = this::again;
        all.addView(web);
        starting();
        all.addView(start);
        // The keyboard and the system's bars take their room from the page, on every Android
        all.setOnApplyWindowInsetsListener((v, in) -> {
            if (Build.VERSION.SDK_INT >= 35) {
                android.graphics.Insets i = in.getInsets(WindowInsets.Type.systemBars() | WindowInsets.Type.ime()
                        | WindowInsets.Type.displayCutout());
                v.setPadding(i.left, i.top, i.right, i.bottom);
                return WindowInsets.CONSUMED;
            }
            return v.onApplyWindowInsets(in);
        });
        setContentView(all);
        PanelService.start(this);
        came(getIntent());
        look.run();
    }

    static void closeAll() {
        MainActivity a = shown.get();
        if (a != null) a.runOnUiThread(a::finishAndRemoveTask);
        ViewActivity.closeAll();
    }

    /** Opened by a cable plugged in: Android has let the app use it with that */
    private void came(Intent i) {
        if (i != null && "android.hardware.usb.action.USB_DEVICE_ATTACHED".equals(i.getAction()) && here) web.js("tropoTab.cable()");
    }

    @Override
    protected void onNewIntent(Intent i) {
        super.onNewIntent(i);
        setIntent(i);
        came(i);
    }

    // --- Until the panel answers ----------------------------------------------------------------------------------------------

    private int dp(int n) {
        return Math.round(n * getResources().getDisplayMetrics().density);
    }

    private TextView text(int sp, int color) {
        TextView t = new TextView(this);
        t.setTextSize(sp);
        t.setTextColor(color);
        t.setGravity(Gravity.CENTER);
        t.setPadding(dp(24), dp(6), dp(24), dp(6));
        return t;
    }

    private void starting() {
        start = new LinearLayout(this);
        start.setOrientation(LinearLayout.VERTICAL);
        start.setGravity(Gravity.CENTER);
        TextView name = text(30, Color.rgb(230, 238, 233));
        name.setText(R.string.app_name);
        round = new ProgressBar(this);
        round.setPadding(0, dp(18), 0, dp(12));
        says = text(17, Color.rgb(154, 165, 160));
        more = text(14, Color.rgb(154, 165, 160));
        more.setGravity(Gravity.START);
        more.setTextIsSelectable(true);
        ScrollView s = new ScrollView(this);
        s.addView(more);
        one = new Button(this);
        two = new Button(this);
        LinearLayout row = new LinearLayout(this);
        row.setGravity(Gravity.CENTER);
        row.addView(one);
        row.addView(two);
        start.addView(name);
        start.addView(round);
        start.addView(says);
        start.addView(s, new LinearLayout.LayoutParams(-1, -2, 0));
        start.addView(row);
        calm();
    }

    private void calm() {
        round.setVisibility(View.VISIBLE);
        more.setVisibility(View.GONE);
        one.setVisibility(View.GONE);
        two.setVisibility(View.GONE);
    }

    private void stuck(String what, String detail, String first, Runnable does, String second, Runnable other) {
        round.setVisibility(View.GONE);
        says.setText(what);
        more.setText(detail);
        more.setVisibility(detail == null ? View.GONE : View.VISIBLE);
        one.setText(first);
        one.setVisibility(View.VISIBLE);
        one.setOnClickListener(v -> does.run());
        two.setVisibility(second == null ? View.GONE : View.VISIBLE);
        if (second != null) {
            two.setText(second);
            two.setOnClickListener(v -> other.run());
        }
    }

    private int browser() {
        try {
            return Integer.parseInt(Tablet.webView(this).split("\\.")[0]);
        } catch (NumberFormatException e) {
            return 0;                       // it doesn't say: tried, then
        }
    }

    private final Runnable look = new Runnable() {
        @Override
        public void run() {
            main.removeCallbacks(this);
            if (isFinishing() || isDestroyed()) return;
            String failed = PanelService.failed;
            if (failed != null) {
                stuck("Tropo Tab didn't start", failed, "Copy this", () -> {
                    ClipboardManager c = (ClipboardManager) getSystemService(CLIPBOARD_SERVICE);
                    c.setPrimaryClip(ClipData.newPlainText("Tropo Tab", failed));
                    Toast.makeText(MainActivity.this, "Copied", Toast.LENGTH_SHORT).show();
                }, "Close", () -> PanelService.quit(MainActivity.this));
                return;
            }
            if (PanelService.address == null) {
                says.setText(PanelService.doing);
                main.postDelayed(this, 150);
                return;
            }
            int b = browser();
            if (b > 0 && b < NEEDS && !anyway) {
                stuck("The part of Android that shows this page is too old: version " + b + ", and it needs " + NEEDS + " or newer.\n"
                        + "Update Chrome and Android System WebView in the Play Store, then open Tropo Tab again.", null,
                        "Play Store", MainActivity.this::store, "Try anyway", () -> {
                            anyway = true;
                            calm();
                            look.run();
                        });
                return;
            }
            if (!PanelService.address.equals(at)) {
                at = PanelService.address;
                web.open("/");
            }
        }
    };

    private void store() {
        String app = Build.VERSION.SDK_INT >= 24 && Build.VERSION.SDK_INT < 29 ? "com.android.chrome" : "com.google.android.webview";
        try {
            startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse("market://details?id=" + app)));
        } catch (ActivityNotFoundException e) {
            web.outside(Uri.parse("https://play.google.com/store/apps/details?id=" + app));
        }
    }

    /** The page has come */
    private void here() {
        if (here) return;
        here = true;
        web.setVisibility(View.VISIBLE);
        start.setVisibility(View.GONE);
        web.requestFocus();
    }

    /** It didn't: the panel is starting again, or it has ended */
    private void again() {
        here = false;
        at = null;
        web.setVisibility(View.INVISIBLE);
        start.setVisibility(View.VISIBLE);
        calm();
        if (!PanelService.on()) PanelService.start(this);
        main.postDelayed(look, 700);
    }

    // --- The window ----------------------------------------------------------------------------------------------------------------

    @Override
    protected void onStart() {
        super.onStart();
        PanelService.visible = true;
        if (!PanelService.on()) {               // it had stopped by itself, with nothing to do
            again();
        } else if (here) {
            web.js("tropoTab.shown(true)");
            String was = ViewActivity.closed();
            if (was != null) web.js("tropoTab.closed(" + JSONObject.quote(was) + ")");
        }
    }

    @Override
    protected void onStop() {
        PanelService.visible = ViewActivity.visible();
        if (here) web.js("tropoTab.shown(false)");
        super.onStop();
    }

    @Override
    protected void onResume() {
        super.onResume();
        web.onResume();
    }

    @Override
    protected void onPause() {
        web.onPause();
        super.onPause();
    }

    @Override
    protected void onDestroy() {
        main.removeCallbacks(look);
        all.removeAllViews();
        web.destroy();
        super.onDestroy();
    }

    @Override
    public void onConfigurationChanged(Configuration c) {
        super.onConfigurationChanged(c);        // turned: the page fits itself to its new width
    }

    /** Back: what the page has open closes; with nothing open the app goes behind, still running */
    @Override
    public void onBackPressed() {
        if (!here) {
            moveTaskToBack(true);
            return;
        }
        web.evaluateJavascript("window.tropoTab ? tropoTab.back() : false", yes -> {
            if ("true".equals(yes)) return;
            if (web.canGoBack() && !String.valueOf(web.getUrl()).equals(at + "/")) web.goBack();
            else moveTaskToBack(true);
        });
    }

    @Override
    protected void onActivityResult(int request, int code, Intent data) {
        if (!web.result(request, code, data)) super.onActivityResult(request, code, data);
    }

    @Override
    public void onRequestPermissionsResult(int request, String[] names, int[] how) {
        if (!web.allowed(request, names, how)) super.onRequestPermissionsResult(request, names, how);
    }
}
