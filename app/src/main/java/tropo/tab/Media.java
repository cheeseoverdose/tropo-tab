package tropo.tab;

import android.graphics.Bitmap;
import android.graphics.Color;
import android.graphics.pdf.PdfRenderer;
import android.media.AudioFormat;
import android.media.MediaCodec;
import android.media.MediaExtractor;
import android.media.MediaFormat;
import android.os.ParcelFileDescriptor;
import android.util.Log;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;

/** What ffmpeg and pdftoppm do on the Pi, by Android's own parts: a recording's sound, a PDF's pages as pictures */
public final class Media {
    private Media() {}

    /** A recording's (or a video's) sound: 16-bit samples, one channel, at its own rate */
    public static final class Pcm {
        public final int rate;
        public final byte[] data;

        Pcm(int rate, byte[] data) {
            this.rate = rate;
            this.data = data;
        }
    }

    /** At most so many seconds of it. IOException when Android can't read it, or there is no sound in it */
    public static Pcm sound(String path, int most) throws IOException {
        MediaExtractor x = new MediaExtractor();
        MediaCodec codec = null;
        try {
            x.setDataSource(path);
            MediaFormat f = null;
            for (int i = 0; i < x.getTrackCount() && f == null; i++) {
                String mime = x.getTrackFormat(i).getString(MediaFormat.KEY_MIME);
                if (mime != null && mime.startsWith("audio/")) {
                    f = x.getTrackFormat(i);
                    x.selectTrack(i);
                }
            }
            if (f == null) throw new IOException("There's no sound in it");
            codec = MediaCodec.createDecoderByType(f.getString(MediaFormat.KEY_MIME));
            codec.configure(f, null, null, 0);
            codec.start();
            return decode(x, codec, f, most);
        } catch (IllegalStateException | IllegalArgumentException e) {      // (a CodecException is one of these)
            throw new IOException(e.getMessage() == null ? "Android can't read it" : e.getMessage());
        } finally {
            if (codec != null) codec.release();
            x.release();
        }
    }

    private static Pcm decode(MediaExtractor x, MediaCodec codec, MediaFormat f, int most) throws IOException {
        Out out = new Out(f);
        boolean fed = false, done = false;
        MediaCodec.BufferInfo b = new MediaCodec.BufferInfo();
        long end = System.nanoTime() + 120000000000L;
        while (!done && out.seconds() < most) {
            if (System.nanoTime() > end) throw new IOException("Android took too long to read it");
            if (!fed) {
                int i = codec.dequeueInputBuffer(5000);
                if (i >= 0) {
                    int n = x.readSampleData(codec.getInputBuffer(i), 0);
                    fed = n < 0;
                    codec.queueInputBuffer(i, 0, Math.max(0, n), fed ? 0 : x.getSampleTime(),
                            fed ? MediaCodec.BUFFER_FLAG_END_OF_STREAM : 0);
                    if (!fed) x.advance();
                }
            }
            int i = codec.dequeueOutputBuffer(b, 5000);
            if (i == MediaCodec.INFO_OUTPUT_FORMAT_CHANGED) {
                out.says(codec.getOutputFormat());
            } else if (i >= 0) {
                ByteBuffer d = codec.getOutputBuffer(i);
                if (d != null && b.size > 0) {
                    byte[] raw = new byte[b.size];
                    d.position(b.offset);
                    d.get(raw);
                    out.take(raw, b.presentationTimeUs);
                }
                codec.releaseOutputBuffer(i, false);
                done = (b.flags & MediaCodec.BUFFER_FLAG_END_OF_STREAM) != 0;
            }
        }
        return out.end();
    }

    /**
     * What a decoder gives, to samples of one channel. What it says its sound is isn't always so (Android 9's AAC decoder gave
     * one channel and said two), so the first buffers wait here till their times tell: from one buffer's time to the next's is
     * as long as what is in it lasts. When it lasts that long only as what the file says it holds, that is what it is.
     */
    private static final class Out {
        private final int inRate, inCh;
        private int rate, ch;
        private boolean floats, sure;
        private final List<byte[]> first = new ArrayList<>();
        private final List<Long> times = new ArrayList<>();
        private final ByteArrayOutputStream out = new ByteArrayOutputStream();

        Out(MediaFormat f) {
            inRate = rate = f.getInteger(MediaFormat.KEY_SAMPLE_RATE);
            inCh = ch = f.getInteger(MediaFormat.KEY_CHANNEL_COUNT);
        }

        void says(MediaFormat o) {
            settle();
            rate = o.getInteger(MediaFormat.KEY_SAMPLE_RATE);
            ch = o.getInteger(MediaFormat.KEY_CHANNEL_COUNT);
            floats = o.containsKey("pcm-encoding") && o.getInteger("pcm-encoding") == AudioFormat.ENCODING_PCM_FLOAT;
            sure = ch == inCh && rate == inRate;
        }

        void take(byte[] raw, long us) {
            if (sure) {
                mono(raw);
                return;
            }
            first.add(raw);
            times.add(us);
            if (first.size() == 6) settle();
        }

        /** Which it is, by the buffers that are here */
        private void settle() {
            if (first.isEmpty()) return;
            long bytes = 0;
            for (int i = 0; i + 1 < first.size(); i++) bytes += first.get(i).length;
            double s = (times.get(times.size() - 1) - times.get(0)) / 1e6, best = 0.15;
            int r = rate, c = ch;
            for (int k = 0; k < 4 && s > 0; k++) {
                int r1 = k % 2 == 0 ? rate : inRate, c1 = k < 2 ? ch : inCh;
                double off = Math.abs(bytes / (double) (c1 * (floats ? 4 : 2)) / r1 / s - 1);
                if (off < best - 0.01) {
                    best = off;
                    r = r1;
                    c = c1;
                }
            }
            if (r != rate || c != ch) Log.w("TropoTab", "The decoder says " + ch + " channel(s) at " + rate + " Hz; by its times it is "
                    + c + " at " + r);
            rate = r;
            ch = c;
            sure = true;
            for (byte[] b : first) mono(b);
            first.clear();
            times.clear();
        }

        private void mono(byte[] raw) {
            ByteBuffer d = ByteBuffer.wrap(raw).order(ByteOrder.nativeOrder());
            int frames = raw.length / (ch * (floats ? 4 : 2));
            byte[] o = new byte[frames * 2];
            for (int i = 0; i < frames; i++) {
                float sum = 0;
                for (int c = 0; c < ch; c++) sum += floats ? d.getFloat() * 32768f : d.getShort();
                int v = Math.max(-32768, Math.min(32767, Math.round(sum / ch)));
                o[2 * i] = (byte) v;
                o[2 * i + 1] = (byte) (v >> 8);
            }
            out.write(o, 0, o.length);
        }

        double seconds() {
            return out.size() / 2.0 / rate;
        }

        Pcm end() {
            settle();
            Log.i("TropoTab", String.format(Locale.ROOT, "A recording: %d channel(s) at %d Hz in the file, %d at %d from the decoder, %.2f s",
                    inCh, inRate, ch, rate, seconds()));
            return new Pcm(rate, out.toByteArray());
        }
    }

    /** How many pages a PDF has */
    public static int pages(String pdf) throws IOException {
        try (ParcelFileDescriptor fd = ParcelFileDescriptor.open(new File(pdf), ParcelFileDescriptor.MODE_READ_ONLY);
             PdfRenderer r = new PdfRenderer(fd)) {
            return r.getPageCount();
        } catch (SecurityException e) {
            throw new IOException("It is locked with a password");
        }
    }

    /** A page of a PDF (from 0) as a PNG, so many dots an inch, but at most so many pixels on its longer side */
    public static void page(String pdf, int page, int dpi, int most, String png) throws IOException {
        try (ParcelFileDescriptor fd = ParcelFileDescriptor.open(new File(pdf), ParcelFileDescriptor.MODE_READ_ONLY);
             PdfRenderer r = new PdfRenderer(fd); PdfRenderer.Page p = r.openPage(page)) {
            double k = Math.min(dpi / 72.0, (double) most / Math.max(p.getWidth(), p.getHeight()));
            Bitmap b = Bitmap.createBitmap((int) Math.round(p.getWidth() * k), (int) Math.round(p.getHeight() * k),
                    Bitmap.Config.ARGB_8888);
            try {
                b.eraseColor(Color.WHITE);
                p.render(b, null, null, PdfRenderer.Page.RENDER_MODE_FOR_DISPLAY);
                try (FileOutputStream o = new FileOutputStream(png)) {
                    if (!b.compress(Bitmap.CompressFormat.PNG, 100, o)) throw new IOException("The page didn't fit");
                }
            } finally {
                b.recycle();
            }
        } catch (SecurityException e) {
            throw new IOException("It is locked with a password");
        } catch (OutOfMemoryError e) {
            throw new IOException("The page is too big for the tablet's memory");
        }
    }
}
