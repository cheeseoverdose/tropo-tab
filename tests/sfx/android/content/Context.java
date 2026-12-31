package android.content;

/** Just as much of Android as Sfx.java and Sound.java ask for (SfxTry.java) */
public class Context {
    public static final String AUDIO_SERVICE = "audio";
    public static final int MODE_PRIVATE = 0;
    public final android.media.AudioManager audio = new android.media.AudioManager();
    private final SharedPreferences prefs = new SharedPreferences();
    private final android.content.res.Resources res;

    public Context(String raw) {
        res = new android.content.res.Resources(raw);
    }

    public Object getSystemService(String n) {
        return audio;
    }

    public android.content.res.Resources getResources() {
        return res;
    }

    public String getPackageName() {
        return "io.github.cheeseoverdose.tropotab.debug";
    }

    public ContentResolver getContentResolver() {
        return new ContentResolver();
    }

    public Context getApplicationContext() {
        return this;
    }

    public SharedPreferences getSharedPreferences(String n, int mode) {
        return prefs;
    }
}
