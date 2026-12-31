package tropo.tab;

import android.content.ContentResolver;
import android.content.Context;
import android.content.SharedPreferences;
import android.media.AudioAttributes;
import android.media.AudioDeviceCallback;
import android.media.AudioDeviceInfo;
import android.media.AudioFormat;
import android.media.AudioManager;
import android.media.AudioTrack;
import android.media.SoundPool;
import android.os.Handler;
import android.os.HandlerThread;
import android.os.SystemClock;
import android.provider.Settings;
import android.util.Log;
import android.view.View;

import org.json.JSONException;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.util.HashMap;
import java.util.HashSet;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.atomic.AtomicInteger;

/**
 * Tropo's own sounds (res/raw/s_*.wav): what is under the finger, what has come, and warnings.
 *
 * What a radio's sound cable is plugged into (the headset jack, or a USB sound card: Sound) goes out on the air, and with VOX a
 * sound alone keys the radio. So none of these may ever be played into it. With anything plugged in there a tap is silent, and the
 * rest comes out of the tablet's own speaker and nowhere else: first silence, until Android says where it goes, and the sound
 * itself only when that is the speaker. While something is being played for a radio (Sound.Play), nothing sounds at all.
 */
final class Sfx {
    /** A tap; what has come of it, or by itself; a warning; what was asked for (it sounds with the others switched off); a warning that always sounds */
    static final int TOUCH = 0, NEWS = 1, WARNING = 2, ASKED = 3, MUST = 4;
    static final String[] NAMES = {"tap", "press", "nav", "back", "tab", "on", "off", "tick", "open", "close", "deny", "delete", "pin", "locate", "done",
        "error", "info", "ready", "message", "chat", "mail", "memo", "sent", "ack", "picture", "connect", "disconnect", "fix", "nofix", "shutter", "rec",
        "recstop", "start", "warn", "storm", "eased", "star1", "star2", "star3", "starlow", "startaken", "stardone"};
    private static final String PREFS = "sounds";
    /** So long is waited for Android to say where a sound goes, while only silence is played */
    private static final int WAIT_MS = 800;
    private static Sfx one;

    private final Context c;
    private final AudioManager m;
    private final Handler all, alone;
    private final AtomicInteger waiting = new AtomicInteger();
    private final Map<String, Integer> ids = new HashMap<>();
    private final Set<Integer> loaded = new HashSet<>();
    private final int[] streams = new int[8];
    private int at;
    private SoundPool pool;
    private volatile boolean touch, news, warnings;
    private volatile float level;
    /** Something is on its way out of the speaker alone (or was, till it is all played) */
    private volatile boolean sounding;
    private volatile String last = "{}";

    private static synchronized Sfx of(Context c) {
        if (one == null) one = new Sfx(c.getApplicationContext());
        return one;
    }

    private Sfx(Context c) {
        this.c = c;
        m = (AudioManager) c.getSystemService(Context.AUDIO_SERVICE);
        SharedPreferences p = c.getSharedPreferences(PREFS, Context.MODE_PRIVATE);
        touch = p.getBoolean("touch", true);
        news = p.getBoolean("news", true);
        warnings = p.getBoolean("warnings", true);
        level = p.getFloat("level", 0.55f);
        HandlerThread a = new HandlerThread("sfx"), b = new HandlerThread("sfx-alone");
        a.start();
        b.start();
        all = new Handler(a.getLooper());
        alone = new Handler(b.getLooper());
        all.post(this::load);
        // A cable that is plugged in while something sounds: it stops
        m.registerAudioDeviceCallback(new AudioDeviceCallback() {
            @Override
            public void onAudioDevicesAdded(AudioDeviceInfo[] added) {
                for (AudioDeviceInfo d : added) if (Sound.cable(d)) hush();
                clicks(Sound.cable(m));
            }

            @Override
            public void onAudioDevicesRemoved(AudioDeviceInfo[] gone) {
                clicks(Sound.cable(m));
            }
        }, all);
    }

    private void load() {
        pool = new SoundPool.Builder().setMaxStreams(streams.length).setAudioAttributes(kind(AudioAttributes.USAGE_MEDIA)).build();
        pool.setOnLoadCompleteListener((p, id, status) -> {
            if (status == 0) all.post(() -> loaded.add(id));
        });
        for (String n : NAMES) {
            int r = raw(n);
            if (r != 0) ids.put(n, pool.load(c, r, 1));
        }
    }

    private int raw(String name) {
        // (the package as the resources have it: a debug build's own name is another)
        return c.getResources().getIdentifier("s_" + name, "raw", c.getResources().getResourcePackageName(R.drawable.ic_note));
    }

    @SuppressWarnings("deprecation")
    private static AudioAttributes kind(int usage) {
        return new AudioAttributes.Builder().setUsage(usage).setContentType(AudioAttributes.CONTENT_TYPE_SONIFICATION)
                .setFlags(AudioAttributes.FLAG_LOW_LATENCY).build();
    }

    /** Read in, so that the first tap is heard at once */
    static void ready(Context c) {
        of(c);
    }

    /** Which of them sound, and how loud the taps and the news are, 0 to 100 (a warning has the tablet's own volume for alarms) */
    static void set(Context c, boolean touch, boolean news, boolean warnings, int percent) {
        Sfx s = of(c);
        float v = (float) Math.pow(Math.max(0, Math.min(100, percent)) / 100.0, 1.7);
        if (s.touch == touch && s.news == news && s.warnings == warnings && s.level == v) return;
        s.touch = touch;
        s.news = news;
        s.warnings = warnings;
        s.level = v;
        s.c.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit().putBoolean("touch", touch).putBoolean("news", news)
                .putBoolean("warnings", warnings).putFloat("level", v).apply();
    }

    /** One of NAMES. rate: so many times as high; full: as loud as it goes, whatever the taps are set to */
    static void play(Context c, String name, int kind, float rate, boolean full) {
        Sfx s = of(c);
        s.all.post(() -> s.sound(name, kind, rate, full));
    }

    /** What was last to sound, and how that went: {"name", "went": "pool", "speaker", or why it was silent} */
    static String last(Context c) {
        return of(c).last;
    }

    /** Before anything goes into a radio: whatever of this still sounds is stopped, and it is waited for that. (Sound.busy() holds by then: nothing new begins) */
    static void still() {
        Sfx s = one;
        if (s == null) return;
        s.all.post(s::hush);
        long end = SystemClock.elapsedRealtime() + 400;
        while (s.sounding && SystemClock.elapsedRealtime() < end) SystemClock.sleep(5);
    }

    private void went(String name, String how) {
        try {
            last = new JSONObject().put("name", name).put("went", how).toString();
        } catch (JSONException e) {
            throw new IllegalStateException(e);
        }
    }

    private void sound(String name, int kind, float rate, boolean full) {
        if (kind == TOUCH && !touch || kind == NEWS && !news || kind == WARNING && !warnings) {
            went(name, "switched off");
            return;
        }
        if (Sound.busy()) {
            went(name, "sending");
            return;
        }
        boolean cable = Sound.cable(m), warning = kind == WARNING || kind == MUST;
        if (cable && kind == TOUCH) {
            went(name, "cable");
            return;
        }
        float v = warning || full ? 1 : level;
        if (cable || warning) {
            if (waiting.get() >= 3) return;                 // (enough of them wait their turn)
            waiting.incrementAndGet();
            alone.post(() -> {
                try {
                    sounding = true;
                    went(name, Sound.busy() ? "sending" : speaker(name, v, warning && !cable));
                } catch (IOException | RuntimeException e) {
                    went(name, "failed");
                    Log.w("TropoTab", "Not heard: " + name + ": " + e);
                } finally {
                    sounding = false;
                    waiting.decrementAndGet();
                }
            });
            return;
        }
        Integer id = ids.get(name);
        if (id == null || !loaded.contains(id)) {
            went(name, "not there");
            return;
        }
        streams[at] = pool.play(id, v, v, kind, 0, Math.max(0.5f, Math.min(2, rate)));
        went(name, streams[at] == 0 ? "failed" : "pool");
        at = (at + 1) % streams.length;
    }

    /**
     * The clicks that Android gives everything else on the tablet (the web browser, its own settings) go into a cable too. Where the tablet is Tropo's they are
     * off for as long as there is one in, and on again after it, if they were
     */
    private void clicks(boolean cable) {
        if (!Owner.has(c) || !Settings.System.canWrite(c)) return;
        SharedPreferences p = c.getSharedPreferences(PREFS, Context.MODE_PRIVATE);
        ContentResolver r = c.getContentResolver();
        boolean ours = p.getBoolean("clicks", false);
        try {
            if (cable && !ours && Settings.System.getInt(r, Settings.System.SOUND_EFFECTS_ENABLED, 1) != 0) {
                p.edit().putBoolean("clicks", true).apply();
                Settings.System.putInt(r, Settings.System.SOUND_EFFECTS_ENABLED, 0);
            } else if (!cable && ours) {
                p.edit().putBoolean("clicks", false).apply();
                Settings.System.putInt(r, Settings.System.SOUND_EFFECTS_ENABLED, 1);
            }
        } catch (IllegalArgumentException | SecurityException e) {
            Log.w("TropoTab", "Android's clicks stay as they are: " + e);
        }
    }

    private void hush() {
        if (pool == null) return;
        for (int s : streams) if (s != 0) pool.stop(s);
    }

    private AudioDeviceInfo own() {
        for (AudioDeviceInfo d : m.getDevices(AudioManager.GET_DEVICES_OUTPUTS)) if (d.getType() == AudioDeviceInfo.TYPE_BUILTIN_SPEAKER) return d;
        return null;
    }

    /**
     * Out of the tablet's own speaker alone. With a cable in it goes as media does, which Android sends to one place only: an
     * alarm it would send to the speaker and into the cable both. How it went
     */
    private String speaker(String name, float v, boolean alarm) throws IOException {
        AudioDeviceInfo to = own();
        if (to == null) return "no speaker";
        byte[] w = wav(name);
        int rate = (w[24] & 255) | (w[25] & 255) << 8 | (w[26] & 255) << 16, bit = rate / 50 * 2;                // (20 ms of it)
        int size = Math.max(AudioTrack.getMinBufferSize(rate, AudioFormat.CHANNEL_OUT_MONO, AudioFormat.ENCODING_PCM_16BIT), 5 * bit);
        AudioTrack t = new AudioTrack(kind(alarm ? AudioAttributes.USAGE_ALARM : AudioAttributes.USAGE_MEDIA),
                new AudioFormat.Builder().setSampleRate(rate).setChannelMask(AudioFormat.CHANNEL_OUT_MONO)
                        .setEncoding(AudioFormat.ENCODING_PCM_16BIT).build(), size, AudioTrack.MODE_STREAM, AudioManager.AUDIO_SESSION_ID_GENERATE);
        try {
            if (t.getState() != AudioTrack.STATE_INITIALIZED || !t.setPreferredDevice(to)) return "failed";
            t.setVolume(v);
            t.play();
            byte[] none = new byte[bit];
            long end = SystemClock.elapsedRealtime() + WAIT_MS;
            while (t.getRoutedDevice() == null) {
                if (t.write(none, 0, bit) < 0) return "failed";
                if (SystemClock.elapsedRealtime() > end) return "nobody says where it goes";
            }
            for (int i = 44; i < w.length; i += bit) {
                AudioDeviceInfo now = t.getRoutedDevice();
                if (now == null || now.getType() != AudioDeviceInfo.TYPE_BUILTIN_SPEAKER || Sound.busy() || alarm && Sound.cable(m)) {
                    t.pause();
                    t.flush();
                    return i == 44 ? "not to the speaker" : "stopped";
                }
                if (t.write(w, i, Math.min(bit, w.length - i)) < 0) return "failed";
            }
            t.stop();                               // it plays what it still holds
            SystemClock.sleep(1000L * size / 2 / rate + 40);
            return "speaker";
        } finally {
            t.release();
        }
    }

    /** The whole file: 44 bytes of what it is, then 16-bit samples of one channel (tests/test_sound.py sees to that) */
    private byte[] wav(String name) throws IOException {
        int r = raw(name);
        if (r == 0) throw new IOException("no such sound");
        try (InputStream in = c.getResources().openRawResource(r)) {
            ByteArrayOutputStream b = new ByteArrayOutputStream();
            byte[] part = new byte[16384];
            for (int n; (n = in.read(part)) > 0;) b.write(part, 0, n);
            return b.toByteArray();
        }
    }

    /** For a button of the app's own, not of a page: its tap, and not the click that Android gives it, which goes into a cable as well */
    static void tap(View v, String name, View.OnClickListener does) {
        v.setSoundEffectsEnabled(false);
        v.setOnClickListener(b -> {
            play(b.getContext(), name, TOUCH, 1, false);
            does.onClick(b);
        });
    }
}
