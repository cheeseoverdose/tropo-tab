package tropo.tab;

import android.app.Activity;
import android.content.ActivityNotFoundException;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.res.Configuration;
import android.graphics.Color;
import android.graphics.drawable.GradientDrawable;
import android.media.AudioManager;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;
import android.provider.Settings;
import android.view.Gravity;
import android.view.KeyEvent;
import android.view.MotionEvent;
import android.view.View;
import android.view.WindowInsets;
import android.view.WindowManager;
import android.widget.Button;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.ProgressBar;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;

import org.json.JSONObject;

import java.lang.ref.WeakReference;

/**
 * The panel's page, the whole screen of it; before that how the start goes, and what is wrong where it doesn't start. Where
 * Tropo has the tablet (Owner) it is its home screen too
 */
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
    private Button one, two, three;
    private String at;
    private boolean here, anyway, owner;
    /** Since when it is in front; 0 while another window covers it, or the screen is off */
    private long since;
    /** When it was paused; 0 while it isn't. (Android pauses it for no more than a moment to hand it an intent) */
    private long paused;
    private Grip grip;
    private Tilt tilt;
    private int wide;

    @Override
    protected void onCreate(Bundle kept) {
        super.onCreate(kept);
        grip = new Grip(this, super::dispatchTouchEvent);
        tilt = new Tilt(this, grip);
        grip.say("Tropo Tab " + Tablet.version(this) + " begins");
        shown = new WeakReference<>(this);
        owner = Owner.has(this);
        Controls.turn(this);
        Sfx.ready(this);
        setVolumeControlStream(AudioManager.STREAM_MUSIC);                    // (the volume buttons are the taps' and the messages' volume, whatever Android this is)
        getWindow().setStatusBarColor(Color.rgb(11, 16, 20));                 // (as the page's own ground and its bar are: web/tab.css)
        getWindow().setNavigationBarColor(Color.rgb(16, 23, 29));
        all = new FrameLayout(this);
        all.setBackgroundColor(Color.rgb(11, 16, 20));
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
        // The screen stays on while Tropo starts, which takes a minute or two the first time; its page says then whether it is to go on doing so (web/tab.js)
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        all.postDelayed(() -> {
            if (!here) getWindow().clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        }, 240000);
        PanelService.start(this);
        came(getIntent());
        if (kept == null && getIntent() != null && getIntent().hasCategory(Intent.CATEGORY_HOME)) home4();
        look.run();
        if (owner) new Thread(() -> Owner.take(getApplicationContext()), "owner").start();
    }

    private static void there(Shown what) {
        MainActivity a = shown.get();
        if (a != null) a.runOnUiThread(() -> what.go(a));
    }

    private interface Shown {
        void go(MainActivity a);
    }

    /** Which way up Tropo's page says it is */
    static void turned() {
        there(Controls::turn);
        ViewActivity.turned();
    }

    /** The screen no longer held (Owner), and what comes after that */
    static void letGo(Runnable then) {
        MainActivity a = shown.get();
        if (a == null || a.isDestroyed()) {
            then.run();
            return;
        }
        a.runOnUiThread(() -> {
            try {
                a.stopLockTask();
            } catch (IllegalStateException | SecurityException e) {
                // it wasn't
            }
            a.owner = false;
            a.main.postDelayed(then, 300);
        });
    }

    // --- A glass that feels nothing ----------------------------------------------------------------------------------------------
    // The driver of the SM-T380's touch screen in its LineageOS gives up after the second fault, until the tablet has slept or started again (PanelService). Nothing on the page
    // can be pressed then, nor can Restart in Android's own menu. The buttons under the screen still do: Home four times over, and the tablet starts again

    private static final int TIMES = 4, WAIT_S = 20;
    private TextView dead;
    private int left;
    private static int homes, homesFelt;            // (every window's: the first of them can open another one, as the tablet's home screen)
    private static long homesFrom;

    /** It seems so (PanelService): what to do is said over the page, for half a minute or until a finger is felt after all */
    static void deaf() {
        there(a -> {
            if (a.dead == null && a.owner) a.tell("Screen not answering?\n\nPress Home four times, quickly. The tablet then restarts.", 0);
        });
    }

    private void tell(String what, int seconds) {
        untell();
        grip.say("The glass seems dead. On the screen: " + what.replaceAll("\\s+", " "));
        dead = text(21, Color.rgb(241, 246, 244));
        dead.setText(what);
        dead.setPadding(dp(26), dp(22), dp(26), dp(22));
        GradientDrawable box = new GradientDrawable();
        box.setColor(Color.rgb(24, 34, 41));
        box.setCornerRadius(dp(16));
        box.setStroke(dp(2), Color.rgb(255, 167, 38));
        dead.setBackground(box);
        dead.setKeepScreenOn(true);
        all.addView(dead, new FrameLayout.LayoutParams(Math.min(dp(520), (all.getWidth() > 0 ? all.getWidth() : getResources().getDisplayMetrics().widthPixels) - dp(32)), -2, Gravity.CENTER));
        left = seconds;
        main.postDelayed(seconds > 0 ? count : untell, seconds > 0 ? 1000 : 30000);
    }

    private final Runnable untell = this::untell, count = this::count;

    private void untell() {
        main.removeCallbacks(untell);
        main.removeCallbacks(count);
        if (dead != null) all.removeView(dead);
        dead = null;
    }

    private void count() {
        if (--left > 0) {
            dead.setText(restarts(left));
            main.postDelayed(count, 1000);
            return;
        }
        grip.say("Restarted by Home, pressed " + TIMES + " times");
        main.postDelayed(() -> Controls.restart(this), 300);
    }

    private static String restarts(int s) {
        return "Screen not answering?\n\nThe tablet restarts in " + s + (s == 1 ? " second" : " seconds") + ".\nTo stop that, touch the screen or press the power button.";
    }

    /** Home, with no finger felt since the last time: four of them within five seconds */
    private void home4() {
        long now = SystemClock.uptimeMillis();
        if (now - homesFrom > 5000 || homesFelt != Grip.felt) {
            homes = 0;
            homesFrom = now;
            homesFelt = Grip.felt;
        }
        if (++homes < TIMES || !owner) return;
        homes = 0;
        // (a programming cable left in the radio without power can hold it on the air)
        if (Usb.keys(this) && !PanelService.lily()) tell("Screen not answering?\n\nUnplug the cable from the radio, then press Home four times again. The tablet restarts.", 0);
        else tell(restarts(WAIT_S), WAIT_S);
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
        if (i.hasCategory(Intent.CATEGORY_HOME)) home4();
        came(i);
        // The Home button, with Tropo in front already. (From Android's settings or the web browser it brings Tropo back as it was
        // left: it has come to the front just now then, or is about to; and from a question of Android's over it, which it closes)
        long now = SystemClock.uptimeMillis();
        boolean covered = since == 0 || now - since <= 700 || (paused != 0 && now - paused > 300);
        if (!covered && here && i.hasCategory(Intent.CATEGORY_HOME)) home();
    }

    /** The Summary, from wherever the page is. The 3D map is a page of its own, with no bar to get there by */
    private void home() {
        String u = String.valueOf(web.getUrl());
        if (u.equals(at) || u.startsWith(at + "/#") || u.equals(at + "/") || u.startsWith(at + "/?")) web.js("tropoTab.home()");
        else web.home(at + "/#sum");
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
        TextView name = text(30, Color.rgb(241, 246, 244));
        name.setText(R.string.app_name);
        round = new ProgressBar(this);
        round.setPadding(0, dp(18), 0, dp(12));
        says = text(17, Color.rgb(174, 187, 196));
        more = text(14, Color.rgb(174, 187, 196));
        more.setGravity(Gravity.START);
        more.setTextIsSelectable(true);
        ScrollView s = new ScrollView(this);
        s.addView(more);
        one = new Button(this);
        two = new Button(this);
        three = new Button(this);
        LinearLayout row = new LinearLayout(this);
        row.setGravity(Gravity.CENTER);
        row.addView(one);
        row.addView(two);
        row.addView(three);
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
        three.setVisibility(View.GONE);
    }

    private void stuck(String what, String detail, String first, Runnable does, String second, Runnable other) {
        round.setVisibility(View.GONE);
        says.setText(what);
        more.setText(detail);
        more.setVisibility(detail == null ? View.GONE : View.VISIBLE);
        one.setText(first);
        one.setVisibility(View.VISIBLE);
        Sfx.tap(one, "press", v -> does.run());
        two.setVisibility(second == null ? View.GONE : View.VISIBLE);
        if (second != null) {
            two.setText(second);
            Sfx.tap(two, "tap", v -> other.run());
        }
        // As the tablet's home screen it mustn't be a dead end
        three.setVisibility(owner ? View.VISIBLE : View.GONE);
        three.setText("Android's settings");
        Sfx.tap(three, "tap", v -> settings());
    }

    private void settings() {
        try {
            startActivity(new Intent(Settings.ACTION_SETTINGS));
        } catch (ActivityNotFoundException e) {
            Toast.makeText(this, "This tablet doesn't have that page", Toast.LENGTH_LONG).show();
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
                stuck("Tropo Tab didn't start", failed, "Copy the error", () -> {
                    ClipboardManager c = (ClipboardManager) getSystemService(CLIPBOARD_SERVICE);
                    c.setPrimaryClip(ClipData.newPlainText("Tropo Tab", failed));
                    Toast.makeText(MainActivity.this, "Copied", Toast.LENGTH_SHORT).show();
                }, owner ? "Start again" : "Close", () -> PanelService.quit(MainActivity.this));
                return;
            }
            if (PanelService.address == null) {
                says.setText(PanelService.doing);
                main.postDelayed(this, 150);
                return;
            }
            int b = browser();
            if (b > 0 && b < NEEDS && !anyway) {
                stuck("Android System WebView is too old: version " + b + ". Tropo Tab needs " + NEEDS + " or newer.\n"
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
        Owner.works(this);
        owner = Owner.has(this);
        Owner.hold(this);
        web.setVisibility(View.VISIBLE);
        start.setVisibility(View.GONE);
        web.requestFocus();
        if (owner) awake();
    }

    /** Once each time the tablet has been switched on, where it is Tropo's: it is there */
    private void awake() {
        int n = Settings.Global.getInt(getContentResolver(), Settings.Global.BOOT_COUNT, 0);
        SharedPreferences p = getSharedPreferences(BootReceiver.PREFS, MODE_PRIVATE);
        if (p.getInt("heard", -1) == n) return;
        p.edit().putInt("heard", n).apply();
        Sfx.play(this, "start", Sfx.NEWS, 1, false);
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
        since = SystemClock.uptimeMillis();
        PanelService.seen(true);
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
        since = 0;
        untell();                   // (not as it is paused: each press of Home does that for a moment)
        PanelService.seen(ViewActivity.visible());
        if (here) web.js("tropoTab.shown(false)");
        super.onStop();
    }

    @Override
    protected void onResume() {
        super.onResume();
        paused = 0;
        web.onResume();
        owner = Owner.has(this);
        Owner.hold(this);
        tilt.front(true);
        Recorder.front(this, true);
    }

    @Override
    protected void onPause() {
        paused = SystemClock.uptimeMillis();
        Recorder.front(this, false);
        tilt.front(false);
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
        if (c.screenWidthDp != wide) grip.say("Now " + c.screenWidthDp + " by " + c.screenHeightDp);
        wide = c.screenWidthDp;
    }

    @Override
    public boolean dispatchTouchEvent(MotionEvent e) {
        if (dead != null) main.post(untell);
        return grip.give(e);
    }

    /** The volume buttons: how loud it is now */
    @Override
    public boolean onKeyUp(int key, KeyEvent e) {
        if (key == KeyEvent.KEYCODE_VOLUME_UP || key == KeyEvent.KEYCODE_VOLUME_DOWN) Sfx.play(this, "tab", Sfx.TOUCH, 1, false);
        return super.onKeyUp(key, e);
    }

    /** Behind whatever was in front before it: not where it is the home screen, which has nothing behind it */
    private void behind() {
        if (!owner) moveTaskToBack(true);
    }

    /** Back: what the page has open closes; with nothing open the app goes behind, still running */
    @Override
    public void onBackPressed() {
        if (!here) {
            behind();
            return;
        }
        web.evaluateJavascript("window.tropoTab ? tropoTab.back() : false", yes -> {
            if ("true".equals(yes)) return;
            if (web.canGoBack() && !String.valueOf(web.getUrl()).equals(at + "/")) web.goBack();
            else behind();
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
