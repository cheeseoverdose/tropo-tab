package tropo.tab;

import android.content.Context;
import android.media.AudioAttributes;
import android.media.AudioDeviceInfo;
import android.media.AudioFormat;
import android.media.AudioManager;
import android.media.AudioRecord;
import android.media.AudioTrack;
import android.media.MediaRecorder;

import org.json.JSONException;
import org.json.JSONObject;

import java.io.File;
import java.io.IOException;
import java.io.RandomAccessFile;
import java.util.concurrent.atomic.AtomicInteger;

/**
 * Sound into the radio's microphone and out of its speaker, by the tablet's headset jack (the APRS-K1 cable's plug is a
 * phone's four-pole one) or a USB sound card: what aplay and arecord do on the Pi.
 */
public final class Sound {
    private Sound() {}

    private static AudioManager manager(Context c) {
        return (AudioManager) c.getSystemService(Context.AUDIO_SERVICE);
    }

    private static int rank(AudioDeviceInfo d) {
        switch (d.getType()) {
            case AudioDeviceInfo.TYPE_USB_DEVICE:
            case AudioDeviceInfo.TYPE_USB_ACCESSORY:
            case 22: // TYPE_USB_HEADSET, from Android 8 on
                return 2;
            case AudioDeviceInfo.TYPE_WIRED_HEADSET:
                return 1;
            case AudioDeviceInfo.TYPE_WIRED_HEADPHONES:
            case AudioDeviceInfo.TYPE_LINE_ANALOG:
                return 0;
            default:
                return -1;
        }
    }

    /** How much is being played for a radio at the moment: meanwhile the tablet makes no sound of its own (Sfx) */
    private static final AtomicInteger PLAYING = new AtomicInteger();

    static boolean busy() {
        return PLAYING.get() > 0;
    }

    /** Whether this is what a radio's cable goes into */
    static boolean cable(AudioDeviceInfo d) {
        return rank(d) >= 0;
    }

    static boolean cable(AudioManager m) {
        for (AudioDeviceInfo d : m.getDevices(AudioManager.GET_DEVICES_OUTPUTS)) if (cable(d)) return true;
        return false;
    }

    /** The device a radio's cable is on, for sound out or (in) for sound in: null when nothing is plugged in for that */
    private static AudioDeviceInfo device(Context c, boolean in) {
        AudioDeviceInfo best = null;
        for (AudioDeviceInfo d : manager(c).getDevices(in ? AudioManager.GET_DEVICES_INPUTS : AudioManager.GET_DEVICES_OUTPUTS))
            if (rank(d) >= 0 && (best == null || rank(d) > rank(best))) best = d;
        return best;
    }

    /** {"id", "name", "usb"} of what a radio's cable is plugged into, or null: the tablet's own speaker or microphone */
    public static String plugged(Context c, boolean in) {
        AudioDeviceInfo d = device(c, in);
        if (d == null) return null;
        boolean usb = rank(d) == 2;
        CharSequence n = d.getProductName();
        try {
            return new JSONObject().put("id", d.getId()).put("usb", usb)
                    .put("name", usb ? "USB: " + (n == null ? "sound card" : n) : "Headset jack").toString();
        } catch (JSONException e) {
            throw new IllegalStateException(e);
        }
    }

    /** A WAV (16-bit, one channel) being played: made, it plays by itself */
    public static final class Play {
        private volatile boolean stop;
        private volatile String error;
        private final Thread thread;

        public Play(Context c, String wav) throws IOException {
            final RandomAccessFile f = new RandomAccessFile(new File(wav), "r");
            final int[] fmt = header(f);        // rate, where the samples begin, how many bytes
            final AudioManager m = manager(c);
            final AudioDeviceInfo to = device(c, false);
            int out = AudioFormat.CHANNEL_OUT_MONO;
            // Half a second of it, in whole samples: SSTV's 22050 a second is no even number when halved
            int size = Math.max(AudioTrack.getMinBufferSize(fmt[0], out, AudioFormat.ENCODING_PCM_16BIT), fmt[0] / 2 * 2);
            final AudioTrack t = new AudioTrack(new AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_MEDIA)
                    .setContentType(AudioAttributes.CONTENT_TYPE_MUSIC).build(),
                    new AudioFormat.Builder().setSampleRate(fmt[0]).setChannelMask(out)
                            .setEncoding(AudioFormat.ENCODING_PCM_16BIT).build(),
                    size, AudioTrack.MODE_STREAM, AudioManager.AUDIO_SESSION_ID_GENERATE);
            if (t.getState() != AudioTrack.STATE_INITIALIZED) {
                f.close();
                throw new IOException("Android didn't open the sound output");
            }
            if (to != null) t.setPreferredDevice(to);
            thread = new Thread(() -> {
                try {
                    run(m, to, f, fmt, t);
                } finally {
                    PLAYING.decrementAndGet();
                }
            }, "sound-play");
            thread.setPriority(Thread.MAX_PRIORITY);
            PLAYING.incrementAndGet();
            thread.start();
        }

        @SuppressWarnings("deprecation")
        private void run(AudioManager m, AudioDeviceInfo to, RandomAccessFile f, int[] fmt, AudioTrack t) {
            // Into the radio the level is the page's alone: the tablet's own volume all the way up meanwhile, and nothing
            // else sounds (another app's music goes quiet, and so do Tropo's own sounds)
            Sfx.still();
            int was = -1;
            AudioManager.OnAudioFocusChangeListener none = change -> { };
            m.requestAudioFocus(none, AudioManager.STREAM_MUSIC, AudioManager.AUDIOFOCUS_GAIN_TRANSIENT_EXCLUSIVE);
            try {
                if (to != null) {
                    int now = m.getStreamVolume(AudioManager.STREAM_MUSIC), top = m.getStreamMaxVolume(AudioManager.STREAM_MUSIC);
                    if (now != top) {
                        m.setStreamVolume(AudioManager.STREAM_MUSIC, top, 0);
                        was = now;
                    }
                }
            } catch (RuntimeException e) {
                // Do not disturb may forbid it: it plays at the volume there is
            }
            try {
                byte[] b = new byte[8192];
                int left = fmt[2];
                long frames = 0;
                f.seek(fmt[1]);
                t.play();
                while (left > 0 && !stop) {
                    int n = f.read(b, 0, Math.min(b.length, left));
                    if (n <= 0) break;
                    int done = 0;
                    while (done < n && !stop) {
                        int w = t.write(b, done, n - done);
                        if (w < 0) throw new IOException("The sound output stopped (" + w + ")");
                        done += w;
                    }
                    left -= n;
                    frames += done / 2;
                }
                if (stop) {
                    t.pause();
                    t.flush();
                } else {
                    t.stop();                   // plays what it still holds
                    int at = -1, same = 0;
                    while (!stop && same < 20) {
                        int now = t.getPlaybackHeadPosition();
                        if (now >= frames) break;
                        same = now == at ? same + 1 : 0;
                        at = now;
                        Thread.sleep(25);
                    }
                }
            } catch (IOException | RuntimeException e) {
                error = e.getMessage() == null ? e.toString() : e.getMessage();
            } catch (InterruptedException e) {
                // told to end
            } finally {
                t.release();
                try {
                    f.close();
                    if (was >= 0) m.setStreamVolume(AudioManager.STREAM_MUSIC, was, 0);
                } catch (IOException | RuntimeException e) {
                    // nothing to do about it
                }
                m.abandonAudioFocus(none);
            }
        }

        /** Waits so many ms for its end: true when it has ended */
        public boolean ended(int ms) {
            try {
                thread.join(Math.max(1, ms));
            } catch (InterruptedException e) {
                Thread.currentThread().interrupt();
            }
            return !thread.isAlive();
        }

        public void stop() {
            stop = true;
        }

        public String error() {
            return error;
        }
    }

    private static int[] header(RandomAccessFile f) throws IOException {
        byte[] h = new byte[12];
        f.readFully(h);
        if (h[0] != 'R' || h[1] != 'I' || h[8] != 'W') throw new IOException("Not a WAV file");
        int rate = 0;
        while (true) {
            byte[] c = new byte[8];
            f.readFully(c);
            int n = (c[4] & 255) | (c[5] & 255) << 8 | (c[6] & 255) << 16 | (c[7] & 255) << 24;
            if (c[0] == 'f' && c[1] == 'm') {
                byte[] b = new byte[n];
                f.readFully(b);
                if (b[2] != 1 || b[14] != 16) throw new IOException("Not a 16-bit WAV with one channel");
                rate = (b[4] & 255) | (b[5] & 255) << 8 | (b[6] & 255) << 16;
            } else if (c[0] == 'd' && c[1] == 'a') {
                if (rate == 0) throw new IOException("Not a WAV file");
                return new int[] {rate, (int) f.getFilePointer(), n};
            } else {
                f.seek(f.getFilePointer() + n + (n & 1));
            }
        }
    }

    /** Listening: 16-bit samples, one channel, from what a radio's cable is plugged into */
    public static final class Listen {
        private final AudioRecord r;

        public Listen(Context c, int rate) throws IOException {
            AudioDeviceInfo from = device(c, true);
            if (from == null) throw new IOException("Nothing is plugged in to listen to");
            int min = AudioRecord.getMinBufferSize(rate, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT);
            try {
                // As it comes, without the tablet's own noise suppression: that takes a picture's tones for noise
                AudioManager m = manager(c);
                boolean raw = "true".equals(m.getProperty("android.media.property.SUPPORT_AUDIO_SOURCE_UNPROCESSED"));
                int source = raw ? 9 /* UNPROCESSED */ : MediaRecorder.AudioSource.VOICE_RECOGNITION;
                r = new AudioRecord(source, rate, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT,
                        Math.max(min, rate * 2));
                if (r.getState() != AudioRecord.STATE_INITIALIZED) throw new IOException("Android didn't open the sound input");
                r.setPreferredDevice(from);
                r.startRecording();
            } catch (RuntimeException e) {
                throw new IOException(e.getMessage() == null ? e.toString() : e.getMessage());
            }
        }

        /** The next so many bytes, waited for: fewer, or none, when it has ended */
        public byte[] read(int bytes) {
            byte[] b = new byte[bytes];
            int at = 0;
            while (at < bytes) {
                int n = r.read(b, at, bytes - at);
                if (n <= 0) break;
                at += n;
            }
            return at == bytes ? b : java.util.Arrays.copyOf(b, at);
        }

        public void stop() {
            try {
                r.stop();
            } catch (RuntimeException e) {
                // stopped already
            }
            r.release();
        }
    }
}
