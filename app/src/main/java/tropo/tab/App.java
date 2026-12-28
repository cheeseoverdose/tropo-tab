package tropo.tab;

import android.annotation.SuppressLint;
import android.app.Application;
import android.content.Context;
import android.content.pm.ApplicationInfo;
import android.webkit.WebView;

import com.chaquo.python.Python;
import com.chaquo.python.android.AndroidPlatform;

import java.io.BufferedReader;
import java.io.FileReader;
import java.io.IOException;

/** The app in each of its processes: the page and the panel's programs in one, the radio's cable and the listening each in its own */
public final class App extends Application {
    @SuppressLint("StaticFieldLeak")
    private static Context context;

    @Override
    public void onCreate() {
        super.onCreate();
        context = this;
        if (getPackageName().equals(process())) Owner.starting(this);
        // A debug build's pages can be looked into from a computer (tests/on_device.py)
        if (debug(this) && getPackageName().equals(process())) WebView.setWebContentsDebuggingEnabled(true);
    }

    static boolean debug(Context c) {
        return (c.getApplicationInfo().flags & ApplicationInfo.FLAG_DEBUGGABLE) != 0;
    }

    /** This process's name: the app's own, or that with ":radio" or ":listen" after it */
    static String process() {
        try (BufferedReader r = new BufferedReader(new FileReader("/proc/self/cmdline"))) {
            String s = r.readLine();
            return s == null ? "" : s.trim().replace("\0", "");
        } catch (IOException e) {
            return "";
        }
    }

    /** For Python: what every class here wants first */
    public static Context context() {
        return context;
    }

    /** Python in this process, started the first time it is asked for. Takes a few seconds, so never on the main thread */
    static synchronized Python python() {
        if (!Python.isStarted()) Python.start(new AndroidPlatform(context));
        return Python.getInstance();
    }
}
