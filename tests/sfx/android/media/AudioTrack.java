package android.media;

import java.util.ArrayDeque;
import java.util.List;

/** What is written waits in a buffer and comes out in its own time, twenty milliseconds after twenty, wherever it goes at that moment */
public class AudioTrack {
    public static final int STATE_INITIALIZED = 1, MODE_STREAM = 1;
    public static AudioManager manager;
    private final AudioAttributes a;
    private final int rate, size;
    private final ArrayDeque<Short> held = new ArrayDeque<>();
    private volatile AudioDeviceInfo wish;
    private volatile boolean plays, gone;
    private volatile long since;
    private volatile int head;

    public static int getMinBufferSize(int rate, int mask, int enc) {
        return rate / 25 * 2;
    }

    public AudioTrack(AudioAttributes a, AudioFormat f, int size, int mode, int session) {
        this.a = a;
        this.size = size;
        rate = f.rate;
        Thread t = new Thread(this::out, "track");
        t.setDaemon(true);
        t.start();
    }

    private List<AudioDeviceInfo> goes() {
        AudioTrack l = manager.drags ? manager.latest : this;
        return manager.goes((l == null ? this : l).a.usage, (l == null ? this : l).wish);
    }

    private void out() {
        try {
            long next = System.nanoTime();
            while (!gone) {
                next += 20000000;
                long ms = (next - System.nanoTime()) / 1000000;
                if (ms > 0) Thread.sleep(ms);
                if (!plays) continue;
                synchronized (held) {
                    List<AudioDeviceInfo> to = goes();
                    for (int i = 0; i < rate / 50 && !held.isEmpty(); i++) {
                        short v = held.poll();
                        head++;
                        if (v != 0) for (AudioDeviceInfo d : to) if (v == 1000) d.radio++; else d.other++;
                    }
                    held.notifyAll();
                }
            }
        } catch (InterruptedException e) {
            // over
        }
    }

    public int getState() {
        return STATE_INITIALIZED;
    }

    public boolean setPreferredDevice(AudioDeviceInfo d) {
        wish = d;
        return true;
    }

    public AudioDeviceInfo getRoutedDevice() {
        return !plays || System.currentTimeMillis() - since < manager.slow ? null : goes().get(0);
    }

    public int setVolume(float v) {
        return 0;
    }

    public void play() {
        since = System.currentTimeMillis();
        plays = true;
        manager.latest = this;
    }

    public int write(byte[] b, int at, int n) {
        synchronized (held) {
            for (int i = 0; i + 1 < n; i += 2) {
                while (held.size() * 2 >= size && plays) {
                    try {
                        held.wait();
                    } catch (InterruptedException e) {
                        return i;
                    }
                }
                held.add((short) (b[at + i] & 255 | b[at + i + 1] << 8));
            }
        }
        return n;
    }

    public int getPlaybackHeadPosition() {
        return head;
    }

    public void pause() {
        plays = false;
    }

    public void flush() {
        synchronized (held) {
            held.clear();
        }
    }

    public void stop() {}

    public void release() {
        gone = true;
        if (manager.latest == this) manager.latest = null;
    }
}
