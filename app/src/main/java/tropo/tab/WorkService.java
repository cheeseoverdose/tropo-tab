package tropo.tab;

import android.app.Service;
import android.content.Intent;
import android.os.Binder;
import android.os.IBinder;
import android.os.Process;
import android.util.Log;

/**
 * One of the Pi's programs in a process of its own, as systemd has it there: it runs from when the panel's service binds to
 * it, and ends with its process (Programs stops it). Python's side is tropotab/worker.py.
 */
public abstract class WorkService extends Service {
    private final Binder binder = new Binder();
    private boolean started;

    abstract String program();

    @Override
    public IBinder onBind(Intent intent) {
        if (!started) {
            started = true;
            Thread t = new Thread(null, () -> {
                try {
                    App.python().getModule("tropotab.worker").callAttr("main", program());
                } catch (Throwable e) {
                    Log.e("TropoTab", program() + " ended", e);
                }
                Process.killProcess(Process.myPid());       // Android starts it again while it is wanted
            }, program(), 4 << 20);
            t.start();
        }
        return binder;
    }

    @Override
    public void onDestroy() {
        super.onDestroy();
        Process.killProcess(Process.myPid());               // nobody wants it any more: what it has open is let go with it
    }

    /** The bridge: the owner of the radio's programming cable */
    public static final class Radio extends WorkService {
        @Override
        String program() {
            return "bridge";
        }
    }

    /** The SSTV receiver on the headset jack */
    public static final class Listen extends WorkService {
        @Override
        String program() {
            return "sstv";
        }
    }
}
