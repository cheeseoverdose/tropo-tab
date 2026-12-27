package tropo.tab;

import android.app.ActivityManager;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.content.ServiceConnection;
import android.os.IBinder;
import android.os.Process;

import java.util.HashMap;
import java.util.List;
import java.util.Map;

/** The panel's service starts and stops the other programs by this ("bridge", "sstv"): systemctl on the Pi */
public final class Programs {
    private static final Map<String, ServiceConnection> wanted = new HashMap<>();

    private Programs() {}

    private static Class<?> service(String name) {
        return name.equals("bridge") ? WorkService.Radio.class : WorkService.Listen.class;
    }

    private static String process(Context c, String name) {
        return c.getPackageName() + (name.equals("bridge") ? ":radio" : ":listen");
    }

    private static int pid(Context c, String name) {
        ActivityManager m = (ActivityManager) c.getSystemService(Context.ACTIVITY_SERVICE);
        List<ActivityManager.RunningAppProcessInfo> all = m == null ? null : m.getRunningAppProcesses();
        if (all != null)
            for (ActivityManager.RunningAppProcessInfo p : all)
                if (p.processName.equals(process(c, name))) return p.pid;
        return 0;
    }

    /** Wanted (it is started again by itself should it end), and as important to Android as the service that wants it */
    public static synchronized boolean start(Context c, String name) {
        if (wanted.containsKey(name)) return true;
        ServiceConnection k = new ServiceConnection() {
            @Override
            public void onServiceConnected(ComponentName n, IBinder b) {}

            @Override
            public void onServiceDisconnected(ComponentName n) {}
        };
        boolean ok = c.bindService(new Intent(c, service(name)), k, Context.BIND_AUTO_CREATE | Context.BIND_IMPORTANT);
        if (ok) wanted.put(name, k);
        else c.unbindService(k);
        return ok;
    }

    /** Not wanted, and its process gone when this returns (a few seconds at most): what it had open is free */
    public static synchronized boolean stop(Context c, String name) {
        ServiceConnection k = wanted.remove(name);
        if (k != null) c.unbindService(k);
        long end = System.nanoTime() + 5000000000L;
        int pid;
        while ((pid = pid(c, name)) != 0 && System.nanoTime() < end) {
            Process.killProcess(pid);
            try {
                Thread.sleep(40);
            } catch (InterruptedException e) {
                Thread.currentThread().interrupt();
                break;
            }
        }
        return pid == 0;
    }

    public static synchronized boolean wanted(String name) {
        return wanted.containsKey(name);
    }

    public static boolean running(Context c, String name) {
        return pid(c, name) != 0;
    }

    static void stopAll(Context c) {
        stop(c, "bridge");
        stop(c, "sstv");
    }
}
