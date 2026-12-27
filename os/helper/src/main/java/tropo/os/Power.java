package tropo.os;

import android.app.Activity;
import android.content.Intent;
import android.os.Bundle;
import android.util.Log;

/** The tablet off, or off and on again, when Tropo's page says so: what the power button's own menu does */
public final class Power extends Activity {
    @Override
    protected void onCreate(Bundle kept) {
        super.onCreate(kept);
        String a = getIntent().getAction();
        boolean off = (getPackageName() + ".OFF").equals(a);
        if (off || (getPackageName() + ".RESTART").equals(a)) {
            try {
                startActivity(new Intent(off ? "com.android.internal.intent.action.REQUEST_SHUTDOWN" : Intent.ACTION_REBOOT)
                        .putExtra("android.intent.extra.KEY_CONFIRM", false)
                        .putExtra("android.intent.extra.USER_REQUESTED_SHUTDOWN", true)
                        .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
            } catch (RuntimeException e) {
                Log.e("TropoOS", "Power", e);
            }
        }
        finish();
    }
}
