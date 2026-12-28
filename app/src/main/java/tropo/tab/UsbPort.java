package tropo.tab;

import android.content.Context;
import android.hardware.usb.UsbDevice;
import android.hardware.usb.UsbDeviceConnection;
import android.hardware.usb.UsbManager;

import com.hoho.android.usbserial.driver.FtdiSerialDriver;
import com.hoho.android.usbserial.driver.UsbSerialPort;

import java.io.IOException;

/**
 * A programming cable open: the bytes that come are kept as they come by a thread of its own (nothing is lost while the
 * program is busy), and read as a computer's serial port is. Python's side of it is tropotab/serialport.py, which the
 * Pi's programs and the firmware's own tools use in place of pyserial's port.
 */
public final class UsbPort {
    private static final int KEEP = 1 << 18;    // what waits to be read at most: the oldest goes

    private final UsbSerialPort port;
    private final byte[] ring = new byte[KEEP];
    private final Object lock = new Object();
    private int head, count;
    private String error;
    private volatile boolean open = true;
    private int baud;
    private long sentBy;                        // when what was written has left the cable's chip, by its speed

    private UsbPort(UsbSerialPort port) {
        this.port = port;
    }

    /** The port a name of Usb.list() stands for, opened, and its two control lines as they are to be. IOException says why it
     *  can't be */
    public static UsbPort open(Context context, String name, int baud, int bits, int stop, int parity, boolean dtr, boolean rts)
            throws IOException {
        UsbSerialPort p = Usb.find(context, name);
        if (p == null) throw new IOException("The cable isn't plugged in");
        UsbManager manager = (UsbManager) context.getSystemService(Context.USB_SERVICE);
        UsbDevice device = p.getDriver().getDevice();
        if (!manager.hasPermission(device)) throw new IOException("Android hasn't let Tropo Tab use the cable yet");
        UsbDeviceConnection c = manager.openDevice(device);
        if (c == null) throw new IOException("Android didn't open the cable: unplug it and plug it in again");
        p.open(c);
        UsbPort u = new UsbPort(p);
        try {
            // An FTDI chip keeps what came up to 16 ms before it hands it on: 1 ms, as each request waits for its answer
            if (p instanceof FtdiSerialDriver.FtdiSerialPort) ((FtdiSerialDriver.FtdiSerialPort) p).setLatencyTimer(1);
            u.set(baud, bits, stop, parity);
            // Both on, as Linux has them when a serial port is opened; both off for a T-Display P4 (tropotab/serialport.py)
            u.lines(dtr, rts);
        } catch (IOException | RuntimeException e) {
            u.close();
            throw e instanceof IOException ? (IOException) e : new IOException(e.toString());
        }
        Thread t = new Thread(u::listen, "usb-read");
        t.setDaemon(true);
        t.setPriority(Thread.MAX_PRIORITY);
        t.start();
        return u;
    }

    private void listen() {
        byte[] b = new byte[Math.max(256, port.getReadEndpoint().getMaxPacketSize() * 8)];
        String why = null;
        try {
            while (open) {
                int n = port.read(b, 0);        // waits for some, as long as it takes: with a time limit bytes get lost
                if (n > 0) keep(b, n);
            }
        } catch (IOException | RuntimeException e) {
            why = e.getMessage() == null ? e.toString() : e.getMessage();
        }
        synchronized (lock) {
            if (open) error = "The cable went: " + why;
            lock.notifyAll();
        }
    }

    private void keep(byte[] b, int n) {
        synchronized (lock) {
            for (int i = 0; i < n; i++) ring[(head + count + i) % KEEP] = b[i];
            count += n;
            if (count > KEEP) {
                head = (head + count - KEEP) % KEEP;
                count = KEEP;
            }
            lock.notifyAll();
        }
    }

    /** Up to size bytes: all of them as soon as they are here, else what came within wait ms (-1: however long) */
    public byte[] read(int size, int wait) throws IOException {
        long end = System.nanoTime() + wait * 1000000L;
        synchronized (lock) {
            while (count < size && error == null && open) {
                long left = (end - System.nanoTime()) / 1000000L;
                if (wait >= 0 && left <= 0) break;
                try {
                    lock.wait(wait < 0 ? 0 : Math.max(1, left));
                } catch (InterruptedException e) {
                    break;
                }
            }
            if (count == 0 && error != null) throw new IOException(error);
            if (count == 0 && !open) throw new IOException("The port is closed");
            byte[] out = new byte[Math.min(size, count)];
            for (int i = 0; i < out.length; i++) out[i] = ring[(head + i) % KEEP];
            head = (head + out.length) % KEEP;
            count -= out.length;
            return out;
        }
    }

    public int waiting() throws IOException {
        synchronized (lock) {
            if (count == 0 && error != null) throw new IOException(error);
            return count;
        }
    }

    /** What came and wasn't read, forgotten */
    public void forget() {
        synchronized (lock) {
            head = count = 0;
        }
    }

    public void write(byte[] b, int wait) throws IOException {
        long now = System.nanoTime();
        port.write(b, wait);
        sentBy = Math.max(now, sentBy) + b.length * 10L * 1000000000L / Math.max(1, baud);
    }

    /** Waits until what was written has gone out of the cable's chip (it takes bytes faster than it sends them) */
    public void drain() {
        long left = sentBy - System.nanoTime();
        if (left > 0) {
            try {
                Thread.sleep(left / 1000000L + 1, 0);
            } catch (InterruptedException e) {
                Thread.currentThread().interrupt();
            }
        }
    }

    /** How many bytes haven't gone out of the chip yet, about */
    public int unsent() {
        long left = sentBy - System.nanoTime();
        return left <= 0 ? 0 : (int) (left * baud / 10L / 1000000000L);
    }

    public void set(int baud, int bits, int stop, int parity) throws IOException {
        drain();
        port.setParameters(baud, bits, stop, parity);
        this.baud = baud;
    }

    public void lines(boolean dtr, boolean rts) throws IOException {
        try {
            port.setDTR(dtr);
            port.setRTS(rts);
        } catch (UnsupportedOperationException e) {
            // a chip without them
        }
    }

    public void close() {
        if (open && error == null) drain();     // some adapters send nothing ever after when they are closed while they send
        open = false;
        try {
            port.close();
        } catch (IOException | RuntimeException e) {
            // gone already
        }
        synchronized (lock) {
            lock.notifyAll();
        }
    }
}
