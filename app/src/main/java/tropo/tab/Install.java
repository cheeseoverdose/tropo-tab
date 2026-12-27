package tropo.tab;

import android.app.PendingIntent;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.content.pm.PackageInstaller;
import android.os.Build;
import android.os.Handler;
import android.os.Looper;
import android.util.Log;
import android.widget.Toast;

import java.io.File;
import java.io.FileInputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;

/** An update of Tropo's put in without Android's questions, where Tropo has the tablet (Owner). Android still checks whose it is */
public final class Install {
    private static final String DONE = "tropo.tab.INSTALLED";

    private Install() {}

    private static void trouble(Context c, String what) {
        Log.w("TropoTab", what);
        new Handler(Looper.getMainLooper()).post(() -> Toast.makeText(c, what, Toast.LENGTH_LONG).show());
    }

    /** A file from where updates are fetched to. When it works Android ends this app and starts the new one */
    public static void now(Context c, String name) throws IOException {
        File apk = new File(Files.folder(c), new File(name).getName());
        if (!Owner.is(c)) throw new IOException("Android asks before it installs something here");
        PackageInstaller p = c.getPackageManager().getPackageInstaller();
        int id = -1;
        try {
            PackageInstaller.SessionParams s = new PackageInstaller.SessionParams(PackageInstaller.SessionParams.MODE_FULL_INSTALL);
            s.setAppPackageName(c.getPackageName());
            s.setSize(apk.length());
            if (Build.VERSION.SDK_INT >= 31) s.setRequireUserAction(PackageInstaller.SessionParams.USER_ACTION_NOT_REQUIRED);
            id = p.createSession(s);
            try (PackageInstaller.Session x = p.openSession(id)) {
                try (InputStream in = new FileInputStream(apk); OutputStream out = x.openWrite("tropo-tab", 0, apk.length())) {
                    Files.copy(in, out);
                    x.fsync(out);
                }
                BroadcastReceiver r = new BroadcastReceiver() {
                    @Override
                    public void onReceive(Context a, Intent i) {
                        int how = i.getIntExtra(PackageInstaller.EXTRA_STATUS, PackageInstaller.STATUS_FAILURE);
                        c.unregisterReceiver(this);
                        if (how != PackageInstaller.STATUS_SUCCESS)
                            trouble(c, "It didn't install: " + i.getStringExtra(PackageInstaller.EXTRA_STATUS_MESSAGE));
                    }
                };
                if (Build.VERSION.SDK_INT >= 33) c.registerReceiver(r, new IntentFilter(DONE), Context.RECEIVER_NOT_EXPORTED);
                else c.registerReceiver(r, new IntentFilter(DONE));
                // (Android fills in how it went, so it has to be able to change it)
                int flags = PendingIntent.FLAG_UPDATE_CURRENT | (Build.VERSION.SDK_INT >= 31 ? PendingIntent.FLAG_MUTABLE : 0);
                x.commit(PendingIntent.getBroadcast(c, id, new Intent(DONE).setPackage(c.getPackageName()), flags).getIntentSender());
            }
        } catch (IOException | RuntimeException e) {
            if (id != -1) try {
                p.abandonSession(id);
            } catch (RuntimeException x) {
                // it has gone by itself
            }
            throw new IOException("It didn't install: " + e.getMessage(), e);
        }
    }
}
