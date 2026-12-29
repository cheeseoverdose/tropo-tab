package tropo.tab;

import android.bluetooth.BluetoothAdapter;
import android.bluetooth.BluetoothDevice;
import android.bluetooth.BluetoothGatt;
import android.bluetooth.BluetoothGattCallback;
import android.bluetooth.BluetoothGattCharacteristic;
import android.bluetooth.BluetoothGattDescriptor;
import android.bluetooth.BluetoothGattService;
import android.bluetooth.BluetoothProfile;
import android.content.Context;
import android.os.SystemClock;

import java.io.IOException;
import java.util.UUID;

/**
 * A T-Beam with no cable in, as if it were on one: its cable's bytes over a Bluetooth service of its own (the firmware's
 * docs/cable.md, "By Bluetooth"), read and written as UsbPort's are. The two have to be paired (Ble.pair): what goes between
 * them is encrypted, and the T-Beam gives nothing to who isn't. Python's side of it is tropotab/serialport.py, as for a cable.
 */
public final class BlePort extends BluetoothGattCallback {
    static final UUID SERVICE = UUID.fromString("383d0001-7ca6-4489-9efd-34e225a795d0");
    private static final UUID TO = UUID.fromString("383d0002-7ca6-4489-9efd-34e225a795d0");
    private static final UUID FROM = UUID.fromString("383d0003-7ca6-4489-9efd-34e225a795d0");
    private static final UUID WANTED = UUID.fromString("00002902-0000-1000-8000-00805f9b34fb");
    private static final int KEEP = 1 << 16;    // what waits to be read at most: the oldest goes
    private static final int MOST = 495;        // in one packet: as the T-Beam's own (its main/cable_ble.c)

    private final Object lock = new Object();
    private final byte[] ring = new byte[KEEP];
    private int head, count;
    private BluetoothGatt gatt;
    private BluetoothGattCharacteristic to;
    private int mtu = 23;
    private boolean open = true, up, done;      // done: what was asked of Android last has been answered
    private int status;                         // ... and how
    private String error;

    private BlePort() {
    }

    /** The paired T-Beam with that address, connected to within so many ms. IOException says why it can't be */
    public static BlePort open(Context c, String address, int ms) throws IOException {
        BluetoothAdapter a = Ble.adapter(c);
        if (a == null) throw new IOException("This tablet has no Bluetooth");
        if (!a.isEnabled()) throw new IOException("Bluetooth is off on the tablet");
        BluetoothDevice d = a.getRemoteDevice(address);
        if (d.getBondState() != BluetoothDevice.BOND_BONDED) throw new IOException("The T-Beam isn't paired with the tablet any more");
        long end = SystemClock.elapsedRealtime() + ms;
        IOException why = null;
        // (Android's first try fails now and then for no reason that it gives: once more)
        for (int i = 0; i < 3 && SystemClock.elapsedRealtime() < end - 1000; i++) {
            BlePort p = new BlePort();
            try {
                p.begin(c, d, end);
                return p;
            } catch (IOException e) {
                p.close();
                why = e;
                if (p.up || p.status == 0) break;   // it was there, or didn't answer at all
                SystemClock.sleep(300);
            }
        }
        throw why == null ? new IOException("No connection") : why;
    }

    private void begin(Context c, BluetoothDevice d, long end) throws IOException {
        synchronized (lock) {
            try {
                gatt = d.connectGatt(c, false, this, BluetoothDevice.TRANSPORT_LE);
            } catch (RuntimeException e) {
                throw new IOException(e.getMessage());
            }
            if (gatt == null) throw new IOException("Android didn't connect");
            waitFor(end, "The T-Beam isn't in reach of Bluetooth");
            up = true;
            gatt.requestConnectionPriority(BluetoothGatt.CONNECTION_PRIORITY_HIGH);
            ask(gatt.requestMtu(517), Math.min(end, SystemClock.elapsedRealtime() + 3000), null);   // (smaller packets do too)
            ask(gatt.discoverServices(), end, "What it offers can't be read");
            BluetoothGattService s = gatt.getService(SERVICE);
            if (s == null) {
                // Android keeps what a device had to offer, and a new firmware may have more
                forgetServices();
                ask(gatt.discoverServices(), end, "What it offers can't be read");
                s = gatt.getService(SERVICE);
            }
            BluetoothGattCharacteristic from = s == null ? null : s.getCharacteristic(FROM);
            to = s == null ? null : s.getCharacteristic(TO);
            BluetoothGattDescriptor w = from == null ? null : from.getDescriptor(WANTED);
            if (to == null || w == null) throw new IOException("Its firmware has no Bluetooth for the tablet");
            gatt.setCharacteristicNotification(from, true);
            wanted(w);
            // This is the first thing that takes the keys of the two: Android encrypts, and asks again by itself
            ask(gatt.writeDescriptor(w), end, "The T-Beam doesn't know the tablet any more: pair them again");
        }
    }

    @SuppressWarnings("deprecation")
    private static void wanted(BluetoothGattDescriptor w) {
        w.setValue(BluetoothGattDescriptor.ENABLE_NOTIFICATION_VALUE);
    }

    private void forgetServices() {
        try {
            gatt.getClass().getMethod("refresh").invoke(gatt);
        } catch (ReflectiveOperationException | RuntimeException e) {
            // (this Android has no such thing, or doesn't let an app)
        }
    }

    /** Something was asked of Android: its answer (or, with no words for it, whatever it is). The lock is held */
    private void ask(boolean began, long end, String otherwise) throws IOException {
        if (!began) {
            if (otherwise == null) return;
            throw new IOException(otherwise);
        }
        waitFor(end, otherwise);
    }

    private void waitFor(long end, String otherwise) throws IOException {
        while (!done && error == null && open) {
            long left = end - SystemClock.elapsedRealtime();
            if (left <= 0) break;
            try {
                lock.wait(left);
            } catch (InterruptedException e) {
                throw new IOException("Stopped");
            }
        }
        boolean ok = done && status == BluetoothGatt.GATT_SUCCESS;
        done = false;
        if (error != null) throw new IOException(up ? error : otherwise == null ? error : otherwise);
        if (!ok && otherwise != null) throw new IOException(otherwise);
    }

    private void answered(int s) {
        synchronized (lock) {
            done = true;
            status = s;
            lock.notifyAll();
        }
    }

    // --- What Android says ------------------------------------------------------------------------------------------------

    @Override
    public void onConnectionStateChange(BluetoothGatt g, int s, int now) {
        if (now == BluetoothProfile.STATE_CONNECTED && s == BluetoothGatt.GATT_SUCCESS) {
            answered(s);
            return;
        }
        synchronized (lock) {
            status = s == 0 ? -1 : s;
            error = "The T-Beam went out of reach of Bluetooth, or off";
            lock.notifyAll();
        }
    }

    @Override
    public void onMtuChanged(BluetoothGatt g, int size, int s) {
        synchronized (lock) {
            if (s == BluetoothGatt.GATT_SUCCESS) mtu = size;
        }
        answered(s);
    }

    @Override
    public void onServicesDiscovered(BluetoothGatt g, int s) {
        answered(s);
    }

    @Override
    public void onDescriptorWrite(BluetoothGatt g, BluetoothGattDescriptor d, int s) {
        answered(s);
    }

    @Override
    public void onCharacteristicWrite(BluetoothGatt g, BluetoothGattCharacteristic ch, int s) {
        answered(s);
    }

    @Override
    @SuppressWarnings("deprecation")
    public void onCharacteristicChanged(BluetoothGatt g, BluetoothGattCharacteristic ch) {
        byte[] b = ch.getValue();
        if (b == null) return;
        synchronized (lock) {
            for (byte x : b) ring[(head + count++) % KEEP] = x;
            if (count > KEEP) {
                head = (head + count - KEEP) % KEEP;
                count = KEEP;
            }
            lock.notifyAll();
        }
    }

    // --- As a port ----------------------------------------------------------------------------------------------------------

    /** Up to size bytes: all of them as soon as they are here, else what came within wait ms (-1: however long) */
    public byte[] read(int size, int wait) throws IOException {
        long end = SystemClock.elapsedRealtime() + wait;
        synchronized (lock) {
            while (count < size && error == null && open) {
                long left = end - SystemClock.elapsedRealtime();
                if (wait >= 0 && left <= 0) break;
                try {
                    lock.wait(wait < 0 ? 0 : left);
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

    @SuppressWarnings("deprecation")
    public void write(byte[] b, int wait) throws IOException {
        long end = SystemClock.elapsedRealtime() + Math.max(wait, 1000);
        synchronized (lock) {
            int most = Math.min(MOST, mtu - 3);
            for (int at = 0; at < b.length; at += most) {
                if (error != null) throw new IOException(error);
                if (!open) throw new IOException("The port is closed");
                byte[] part = new byte[Math.min(most, b.length - at)];
                System.arraycopy(b, at, part, 0, part.length);
                to.setWriteType(BluetoothGattCharacteristic.WRITE_TYPE_NO_RESPONSE);
                to.setValue(part);
                done = false;
                // (it takes one at a time, and says no while it is still at the last)
                while (!gatt.writeCharacteristic(to)) {
                    if (error != null || !open || SystemClock.elapsedRealtime() >= end) throw new IOException(error != null ? error : "Bluetooth takes nothing more");
                    try {
                        lock.wait(10);
                    } catch (InterruptedException e) {
                        throw new IOException("Stopped");
                    }
                }
                waitFor(end, "Bluetooth takes nothing more");
            }
        }
    }

    public void drain() {
        // (write comes back when it has gone)
    }

    public int unsent() {
        return 0;
    }

    /** A cable's speed and its lines: there are none */
    public void set(int baud, int bits, int stop, int parity) {
    }

    public void lines(boolean dtr, boolean rts) {
    }

    public void close() {
        BluetoothGatt g;
        synchronized (lock) {
            g = gatt;
            gatt = null;
            open = false;
            lock.notifyAll();
        }
        if (g == null) return;
        try {
            g.disconnect();
            g.close();
        } catch (RuntimeException e) {
            // gone already
        }
    }
}
