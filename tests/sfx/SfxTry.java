import android.content.Context;
import android.media.AudioDeviceInfo;
import android.media.AudioManager;
import android.media.AudioTrack;
import android.media.SoundPool;
import android.provider.Settings;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;

import tropo.tab.SfxDoor;
import tropo.tab.Sound;

/**
 * Whether one of Tropo's own sounds can get into a radio: the app's Sfx.java and Sound.java as they are, on a pretended Android that has a speaker and,
 * now and then, a cable in its headset jack, and that behaves as badly as Android might. Each output counts what comes out of it (tests/test_sound.py)
 */
public final class SfxTry {
    static final int TAP = 0, NEWS = 1, WARNING = 2, ASKED = 3, MUST = 4;
    static Context c;
    static AudioManager m;
    static AudioDeviceInfo speaker, cable;
    static int n;

    static void fresh() {
        speaker = new AudioDeviceInfo(AudioDeviceInfo.TYPE_BUILTIN_SPEAKER);
        cable = new AudioDeviceInfo(AudioDeviceInfo.TYPE_WIRED_HEADSET);
        m.out.clear();
        m.out.add(speaker);
        m.stubborn = m.drags = m.both = false;
        m.slow = 30;
        SoundPool.stopped.clear();
        SfxDoor.set(c, true, true, true, 70);
    }

    static void wait(int ms) throws InterruptedException {
        Thread.sleep(ms);
    }

    static void is(boolean yes, String what) {
        n++;
        if (!yes) throw new AssertionError(what + "; the speaker " + speaker.pool + " " + speaker.other + ", the cable " + cable.pool + " " + cable.other + " " + cable.radio
                + ", last " + SfxDoor.last(c));
    }

    static void silent(String what) {
        is(cable.pool.isEmpty() && cable.other == 0, "into the radio: " + what);
    }

    /** Two seconds of a radio's own sound: every sample of it 1000 */
    static String wav() throws IOException {
        int rate = 24000, n = 2 * rate;
        ByteArrayOutputStream b = new ByteArrayOutputStream();
        b.write("RIFF\0\0\0\0WAVEfmt ".getBytes("ISO-8859-1"));
        for (int[] v : new int[][] {{16, 4}, {1, 2}, {1, 2}, {rate, 4}, {2 * rate, 4}, {2, 2}, {16, 2}}) for (int i = 0; i < v[1]; i++) b.write(v[0] >> 8 * i);
        b.write("data".getBytes("ISO-8859-1"));
        for (int i = 0; i < 4; i++) b.write(2 * n >> 8 * i);
        for (int i = 0; i < n; i++) {
            b.write(1000);
            b.write(1000 >> 8);
        }
        File f = File.createTempFile("radio", ".wav");
        f.deleteOnExit();
        try (FileOutputStream o = new FileOutputStream(f)) {
            o.write(b.toByteArray());
        }
        return f.getPath();
    }

    public static void main(String[] a) throws Exception {
        c = new Context(a[0]);
        m = c.audio;
        AudioTrack.manager = SoundPool.manager = m;
        fresh();
        SfxDoor.play(c, "tap", TAP);
        wait(300);

        // Nothing plugged in: a tap and a message at once, a warning by way of the alarms
        fresh();
        SfxDoor.play(c, "tap", TAP);
        SfxDoor.play(c, "message", NEWS);
        wait(200);
        is(speaker.pool.toString().equals("[tap, message]"), "both of them");
        SfxDoor.play(c, "warn", WARNING);
        wait(2300);
        is(speaker.other > 30000 && SfxDoor.last(c).contains("speaker"), "the warning");

        // A cable in: no tap at all; the others out of the speaker, and none of it into the cable
        for (int kind : new int[] {TAP, NEWS, WARNING, ASKED, MUST}) {
            fresh();
            m.plug(cable);
            wait(50);
            SfxDoor.play(c, "ack", kind);
            wait(900);
            silent("kind " + kind);
            is(kind == TAP ? speaker.other == 0 && speaker.pool.isEmpty() && SfxDoor.last(c).contains("cable") : speaker.other > 10000, "kind " + kind + " out of the speaker");
        }

        // An Android that sends an alarm both ways, whatever it is asked, and tells of the speaker only
        fresh();
        m.plug(cable);
        m.both = true;
        SfxDoor.play(c, "warn", WARNING);
        SfxDoor.play(c, "warn", MUST);
        wait(4500);
        silent("an alarm that goes both ways");
        is(speaker.other > 60000, "both of them");

        // An Android that doesn't do as it is asked, or doesn't say where it goes: then there is none
        fresh();
        m.plug(cable);
        m.stubborn = true;
        for (int kind : new int[] {NEWS, WARNING, ASKED, MUST}) SfxDoor.play(c, "message", kind);
        wait(1500);
        silent("a stubborn Android");
        is(speaker.other == 0, "nothing at all then");
        fresh();
        m.plug(cable);
        m.slow = 1000000;
        SfxDoor.play(c, "message", NEWS);
        wait(1300);
        silent("one that doesn't say");
        is(speaker.other == 0 && SfxDoor.last(c).contains("nobody says"), "nothing at all then either");

        // A cable that is plugged in while something sounds: a tap's and a message's are stopped, and a warning, which goes to both by then, with it
        fresh();
        SfxDoor.play(c, "message", NEWS);
        wait(60);
        m.plug(cable);
        wait(100);
        is(SoundPool.stopped.size() > 0, "stopped");
        fresh();
        SfxDoor.play(c, "storm", WARNING);
        wait(700);
        int so = speaker.other;
        is(so > 5000, "it sounds");
        m.plug(cable);
        wait(600);
        is(cable.other <= 24000 * 0.06, "no more than a moment of it: " + cable.other);
        int then = cable.other + speaker.other;
        wait(300);
        is(cable.other + speaker.other == then, "and it has stopped");

        // While a radio is being played to: nothing of ours anywhere, whatever is asked for. After it they are back
        fresh();
        m.plug(cable);
        Sound.Play p = new Sound.Play(c, wav());
        wait(200);
        for (int kind : new int[] {TAP, NEWS, WARNING, ASKED, MUST}) SfxDoor.play(c, "chat", kind);
        wait(1300);
        is(!p.ended(1), "it still plays");
        silent("while it sends");
        is(speaker.other == 0 && speaker.pool.isEmpty(), "nor out of the speaker");
        p.ended(4000);
        is(cable.radio == 48000 && p.error() == null, "the radio has all of its own: " + cable.radio + " " + p.error());
        wait(100);
        SfxDoor.play(c, "ack", NEWS);
        wait(900);
        is(speaker.other > 10000, "back again");
        silent("after it");

        // One that sounds as a radio's begins, on an Android that then sends both the radio's way: it is stopped first
        fresh();
        m.plug(cable);
        m.drags = true;
        SfxDoor.play(c, "storm", WARNING);
        wait(700);
        is(speaker.other > 5000, "it sounds");
        p = new Sound.Play(c, wav());
        wait(1000);
        silent("one that was still sounding");
        p.stop();
        p.ended(2000);

        // Android's own clicks: off while there is a cable in, and on again after it, unless they were off anyway
        for (int was : new int[] {1, 0}) {
            fresh();
            m.unplug(cable);
            wait(50);
            Settings.System.clicks = was;
            m.plug(cable);
            wait(80);
            is(Settings.System.clicks == 0, "Android's clicks with a cable in");
            m.unplug(cable);
            wait(80);
            is(Settings.System.clicks == was, "and without");
        }

        // Switched off, each by itself; the battery's warning, and what is asked for, sound all the same
        fresh();
        SfxDoor.set(c, false, false, false, 70);
        for (int kind : new int[] {TAP, NEWS, WARNING}) SfxDoor.play(c, "ack", kind);
        wait(500);
        is(speaker.other == 0 && speaker.pool.isEmpty(), "all off");
        SfxDoor.play(c, "ack", ASKED);
        SfxDoor.play(c, "ack", MUST);
        wait(900);
        is(speaker.pool.size() == 1 && speaker.other > 10000, "those two aren't");
        System.out.println(n + " things as they should be");
        System.exit(0);
    }
}
