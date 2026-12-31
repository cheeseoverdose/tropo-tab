package tropo.tab;

import android.content.Context;

/** Into the app's own package, for SfxTry */
public final class SfxDoor {
    public static void play(Context c, String name, int kind) {
        Sfx.play(c, name, kind, 1, false);
    }

    public static void set(Context c, boolean touch, boolean news, boolean warnings, int percent) {
        Sfx.set(c, touch, news, warnings, percent);
    }

    public static String last(Context c) {
        return Sfx.last(c);
    }
}
