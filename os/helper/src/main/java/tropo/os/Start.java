package tropo.os;

import android.app.Activity;
import android.app.admin.DevicePolicyManager;
import android.content.ComponentName;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.content.pm.ResolveInfo;
import android.graphics.Color;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;
import android.provider.Settings;
import android.util.Log;
import android.view.Gravity;
import android.view.View;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.ProgressBar;
import android.widget.TextView;

/**
 * The first screen of a new tablet, in place of Android's set-up wizard: it waits until Tropo has the tablet (own.sh, which
 * Android starts once it is up, sees to that), says that the tablet is set up, hands over to Tropo and isn't there again.
 */
public final class Start extends Activity {
    private static final String TROPO = "io.github.cheeseoverdose.tropotab";
    private static final long LONG_MS = 150000, HOME_MS = 20000;
    private static final Intent HOME = new Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_HOME)
            .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
    private final Handler main = new Handler(Looper.getMainLooper());
    private long from, its;
    private TextView says;
    private ProgressBar round;
    private Button on;

    private int dp(int n) {
        return Math.round(n * getResources().getDisplayMetrics().density);
    }

    private TextView text(int sp, int color, String s) {
        TextView t = new TextView(this);
        t.setTextSize(sp);
        t.setTextColor(color);
        t.setGravity(Gravity.CENTER);
        t.setPadding(dp(32), dp(6), dp(32), dp(6));
        t.setText(s);
        return t;
    }

    @Override
    protected void onCreate(Bundle kept) {
        super.onCreate(kept);
        from = SystemClock.elapsedRealtime();
        LinearLayout all = new LinearLayout(this);
        all.setOrientation(LinearLayout.VERTICAL);
        all.setGravity(Gravity.CENTER);
        round = new ProgressBar(this);
        round.setPadding(0, dp(18), 0, dp(12));
        says = text(17, Color.rgb(154, 165, 160), "Getting the tablet ready. This happens once");
        on = new Button(this);
        on.setText("Continue");
        on.setVisibility(View.GONE);
        on.setOnClickListener(v -> over(false));
        all.addView(text(30, Color.rgb(230, 238, 233), "Tropo OS"));
        all.addView(round);
        all.addView(says);
        all.addView(on, new LinearLayout.LayoutParams(-2, -2));
        setContentView(all);
        look.run();
    }

    private boolean tropo() {
        DevicePolicyManager d = (DevicePolicyManager) getSystemService(DEVICE_POLICY_SERVICE);
        return d != null && d.isDeviceOwnerApp(TROPO);
    }

    private final Runnable look = new Runnable() {
        @Override
        public void run() {
            if (isFinishing()) return;
            if (tropo()) {
                // ... and is the home screen, which it makes itself as soon as it hears of it
                ResolveInfo h = getPackageManager().resolveActivity(HOME, PackageManager.MATCH_DEFAULT_ONLY);
                if (its == 0) {
                    its = SystemClock.elapsedRealtime();
                    ready();            // (at once: Tropo may be in front before the next look)
                }
                if (h != null && TROPO.equals(h.activityInfo.packageName) || SystemClock.elapsedRealtime() - its > HOME_MS) {
                    over(h != null && TROPO.equals(h.activityInfo.packageName));
                    return;
                }
            } else if (SystemClock.elapsedRealtime() - from > LONG_MS) {
                round.setVisibility(View.GONE);
                says.setText("Tropo couldn't take over the tablet. It still works, as an app among Android's own.");
                on.setVisibility(View.VISIBLE);
            }
            main.postDelayed(this, 700);
        }
    };

    /** The tablet is set up */
    private void ready() {
        try {
            Settings.Global.putInt(getContentResolver(), Settings.Global.DEVICE_PROVISIONED, 1);
            Settings.Secure.putInt(getContentResolver(), "user_setup_complete", 1);
        } catch (SecurityException e) {
            Log.e("TropoOS", "Not said that the tablet is set up", e);
        }
    }

    /** The tablet is set up, and the home screen is whichever there is without this one */
    private void over(boolean home) {
        main.removeCallbacks(look);
        ready();
        getPackageManager().setComponentEnabledSetting(new ComponentName(this, Start.class),
                PackageManager.COMPONENT_ENABLED_STATE_DISABLED, PackageManager.DONT_KILL_APP);
        startActivity(home ? HOME : new Intent().setClassName(TROPO, "tropo.tab.MainActivity").addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
        finish();
    }

    @Override
    protected void onDestroy() {
        main.removeCallbacks(look);
        super.onDestroy();
    }

    @Override
    public void onBackPressed() {
        // there is nothing before it
    }
}
