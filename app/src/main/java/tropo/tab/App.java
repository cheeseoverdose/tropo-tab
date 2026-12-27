package tropo.tab;

import android.annotation.SuppressLint;
import android.app.Application;
import android.content.Context;

import com.chaquo.python.Python;
import com.chaquo.python.android.AndroidPlatform;

/** The app in each of its processes: the page and the panel's programs in one, the radio's cable and the listening each in its own */
public final class App extends Application {
    @SuppressLint("StaticFieldLeak")
    private static Context context;

    @Override
    public void onCreate() {
        super.onCreate();
        context = this;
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
