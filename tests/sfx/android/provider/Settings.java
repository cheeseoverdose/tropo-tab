package android.provider;

import android.content.ContentResolver;
import android.content.Context;

public class Settings {
    public static class System {
        public static final String SOUND_EFFECTS_ENABLED = "sound_effects_enabled";
        public static volatile int clicks = 1;

        public static boolean canWrite(Context c) {
            return true;
        }

        public static int getInt(ContentResolver r, String k, int v) {
            return clicks;
        }

        public static boolean putInt(ContentResolver r, String k, int v) {
            clicks = v;
            return true;
        }
    }
}
