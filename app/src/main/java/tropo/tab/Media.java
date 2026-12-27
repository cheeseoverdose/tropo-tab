package tropo.tab;

import android.graphics.Bitmap;
import android.graphics.Color;
import android.graphics.pdf.PdfRenderer;
import android.media.AudioFormat;
import android.media.MediaCodec;
import android.media.MediaExtractor;
import android.media.MediaFormat;
import android.os.ParcelFileDescriptor;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;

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
            // All of it, with the hundredths of a second of silence that a file says to leave off its ends: Android 9 reads that
            // wrongly where a file counts its tracks' time and its own in different units, and left off the first second
            f.setInteger("encoder-delay", 0);
            f.setInteger("encoder-padding", 0);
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
        int rate = f.getInteger(MediaFormat.KEY_SAMPLE_RATE), ch = f.getInteger(MediaFormat.KEY_CHANNEL_COUNT);
        boolean floats = false, fed = false, done = false;
        ByteArrayOutputStream out = new ByteArrayOutputStream();
        MediaCodec.BufferInfo b = new MediaCodec.BufferInfo();
        long end = System.nanoTime() + 120000000000L;
        while (!done && out.size() < 2L * rate * most) {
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
                MediaFormat o = codec.getOutputFormat();
                rate = o.getInteger(MediaFormat.KEY_SAMPLE_RATE);
                ch = o.getInteger(MediaFormat.KEY_CHANNEL_COUNT);
                floats = o.containsKey("pcm-encoding") && o.getInteger("pcm-encoding") == AudioFormat.ENCODING_PCM_FLOAT;
            } else if (i >= 0) {
                ByteBuffer d = codec.getOutputBuffer(i);
                if (d != null && b.size > 0) {
                    d.position(b.offset);
                    d.limit(b.offset + b.size);
                    mono(d.order(ByteOrder.nativeOrder()), ch, floats, out);
                }
                codec.releaseOutputBuffer(i, false);
                done = (b.flags & MediaCodec.BUFFER_FLAG_END_OF_STREAM) != 0;
            }
        }
        return new Pcm(rate, out.toByteArray());
    }

    private static void mono(ByteBuffer d, int ch, boolean floats, ByteArrayOutputStream out) {
        int frames = d.remaining() / (ch * (floats ? 4 : 2));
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
