package tropo.tab;

import android.app.Activity;
import android.content.Intent;
import android.graphics.Color;
import android.media.AudioManager;
import android.os.Build;
import android.os.Bundle;
import android.view.Gravity;
import android.view.KeyEvent;
import android.view.MotionEvent;
import android.view.View;
import android.view.WindowInsets;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.TextView;

import org.json.JSONArray;
import org.json.JSONException;

import java.util.Collections;
import java.util.Set;
import java.util.WeakHashMap;

/** A page that opens in a window of its own on the Pi (RadioFoundry's editor, a picture in full, a PDF): here one over the panel */
public final class ViewActivity extends Activity {
    private static final Set<ViewActivity> open = Collections.newSetFromMap(new WeakHashMap<>());
    private static int inFront;
    private static String closed;
    private static final String FILE = "document.contentType.startsWith('image/') ? [location.href, document.contentType] : "
            + "[(document.querySelector('link[rel=enclosure]') || {}).href || '', 'application/pdf']";
    /** What a tap sounds like, on whatever page it is (web/sound.js; once) */
    private static final String TAPS = "if (!window.tropoSound && document.head) { const s = document.createElement('script'); s.src = '/sound.js'; document.head.append(s); }";
    private Web web;
    private Grip grip;
    private Tilt tilt;

    static void closeAll() {
        for (ViewActivity a : open.toArray(new ViewActivity[0])) if (a != null) a.runOnUiThread(a::finish);
    }

    static void turned() {
        for (ViewActivity a : open.toArray(new ViewActivity[0])) if (a != null) a.runOnUiThread(() -> Controls.turn(a));
    }

    /** The page that was open here till just now, once: the panel gives back what it had (the editor: the radio's cable) */
    static String closed() {
        String c = closed;
        closed = null;
        return c;
    }

    static boolean visible() {
        return inFront > 0;
    }

    private int dp(int n) {
        return Math.round(n * getResources().getDisplayMetrics().density);
    }

    @Override
    protected void onCreate(Bundle kept) {
        super.onCreate(kept);
        grip = new Grip(this, super::dispatchTouchEvent);
        tilt = new Tilt(this, grip);
        open.add(this);
        Controls.turn(this);
        String path = getIntent().getStringExtra("path");
        if (path == null || !path.startsWith("/") || PanelService.address == null) {
            finish();
            return;
        }
        int dark = Color.rgb(16, 23, 29);
        getWindow().setStatusBarColor(dark);
        getWindow().setNavigationBarColor(dark);
        LinearLayout all = new LinearLayout(this);
        all.setOrientation(LinearLayout.VERTICAL);
        all.setBackgroundColor(dark);
        LinearLayout bar = new LinearLayout(this);
        bar.setGravity(Gravity.CENTER_VERTICAL);
        Button back = new Button(this, null, android.R.attr.borderlessButtonStyle);
        back.setText("\u2039  Back");
        back.setTextSize(17);
        back.setAllCaps(false);
        back.setTextColor(Color.rgb(79, 215, 157));
        Sfx.tap(back, "back", v -> finish());
        TextView title = new TextView(this);
        title.setTextColor(Color.rgb(241, 246, 244));
        title.setTextSize(17);
        title.setSingleLine();
        title.setPadding(dp(8), 0, dp(16), 0);
        Button save = new Button(this, null, android.R.attr.borderlessButtonStyle);
        save.setText("Save");
        save.setTextSize(17);
        save.setAllCaps(false);
        save.setTextColor(back.getCurrentTextColor());
        save.setVisibility(View.GONE);
        bar.addView(back);
        bar.addView(title, new LinearLayout.LayoutParams(0, -2, 1));
        bar.addView(save);
        setVolumeControlStream(AudioManager.STREAM_MUSIC);
        web = new Web(this);
        web.loaded = () -> {
            web.evaluateJavascript(TAPS, null);
            String t = web.getTitle();
            title.setText(t == null || t.startsWith("127.0.0.1") ? "" : t);
            // A picture or a PDF can be kept as a file: a page says which file it shows, a picture is its own
            web.evaluateJavascript(FILE, v -> {
                String url = "", type = "";
                try {
                    JSONArray a = new JSONArray(v);
                    url = a.getString(0);
                    type = a.getString(1);
                } catch (JSONException e) {
                    // nothing to save
                }
                String f = url, t2 = type;
                save.setVisibility(f.isEmpty() ? View.GONE : View.VISIBLE);
                Sfx.tap(save, "tap", b -> web.keep(f, t2));
            });
        };
        all.addView(bar, new LinearLayout.LayoutParams(-1, dp(48)));
        all.addView(web, new LinearLayout.LayoutParams(-1, 0, 1));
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
        web.open(path);
    }

    @Override
    protected void onStart() {
        super.onStart();
        inFront++;
        PanelService.seen(true);
    }

    @Override
    protected void onResume() {
        super.onResume();
        Owner.hold(this);
        tilt.front(true);
        Recorder.front(this, true);
    }

    @Override
    protected void onPause() {
        if (isFinishing()) closed = getIntent().getStringExtra("path");
        Recorder.front(this, false);
        tilt.front(false);
        super.onPause();
    }

    @Override
    public boolean dispatchTouchEvent(MotionEvent e) {
        return grip.give(e);
    }

    @Override
    protected void onStop() {
        inFront--;
        super.onStop();
    }

    @Override
    protected void onDestroy() {
        open.remove(this);
        if (web != null) {
            web.loadUrl("about:blank");         // the editor gives the radio's cable back as its page goes
            web.destroy();
        }
        super.onDestroy();
    }

    /** The volume buttons: how loud it is now */
    @Override
    public boolean onKeyUp(int key, KeyEvent e) {
        if (key == KeyEvent.KEYCODE_VOLUME_UP || key == KeyEvent.KEYCODE_VOLUME_DOWN) Sfx.play(this, "tab", Sfx.TOUCH, 1, false);
        return super.onKeyUp(key, e);
    }

    @Override
    public void onBackPressed() {
        Sfx.play(this, "back", Sfx.TOUCH, 1, false);
        if (web != null && web.canGoBack()) web.goBack();
        else super.onBackPressed();
    }

    @Override
    protected void onActivityResult(int request, int code, Intent data) {
        if (web == null || !web.result(request, code, data)) super.onActivityResult(request, code, data);
    }

    @Override
    public void onRequestPermissionsResult(int request, String[] names, int[] how) {
        if (web == null || !web.allowed(request, names, how)) super.onRequestPermissionsResult(request, names, how);
    }
}
