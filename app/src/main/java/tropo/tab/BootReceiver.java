package tropo.tab;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;

/** Starts Tropo Tab with the tablet, where its page's "Start with the tablet" is on (off to begin with) or it has the tablet (Owner) */
public final class BootReceiver extends BroadcastReceiver {
    static final String PREFS = "tab", AT_BOOT = "at_boot";

    @Override
    public void onReceive(Context c, Intent i) {
        String a = i.getAction();
        // An update of its own has just gone in. Meanwhile there was no Tropo, and Android has shown another home screen
        if (Intent.ACTION_MY_PACKAGE_REPLACED.equals(a) && Owner.has(c)) {
            Owner.take(c);
            Owner.show(c);
        }
        if ((Intent.ACTION_BOOT_COMPLETED.equals(a) || Intent.ACTION_MY_PACKAGE_REPLACED.equals(a) && PanelService.on())
                && (c.getSharedPreferences(PREFS, Context.MODE_PRIVATE).getBoolean(AT_BOOT, false) || Owner.has(c))) PanelService.start(c);
    }
}
