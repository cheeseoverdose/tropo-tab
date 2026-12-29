package tropo.tab;

import android.Manifest;
import android.bluetooth.BluetoothAdapter;
import android.bluetooth.BluetoothDevice;
import android.bluetooth.BluetoothGatt;
import android.bluetooth.BluetoothGattCallback;
import android.bluetooth.BluetoothGattCharacteristic;
import android.bluetooth.BluetoothGattService;
import android.bluetooth.BluetoothManager;
import android.bluetooth.BluetoothProfile;
import android.bluetooth.le.BluetoothLeScanner;
import android.bluetooth.le.ScanCallback;
import android.bluetooth.le.ScanFilter;
import android.bluetooth.le.ScanRecord;
import android.bluetooth.le.ScanResult;
import android.bluetooth.le.ScanSettings;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.content.pm.PackageManager;
import android.location.LocationManager;
import android.os.Build;
import android.os.Handler;
import android.os.HandlerThread;
import android.os.ParcelUuid;
import android.os.PowerManager;
import android.os.SystemClock;
import android.util.Log;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.UUID;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.LinkedBlockingQueue;
import java.util.concurrent.TimeUnit;

/**
 * Bluetooth LE, a step at a time: found, connected to, read, for the Kestrel DROP. tropotab/bluetooth.py makes of it the
 * few things of the bleak library that the Pi's bridge uses. Of a DROP it only ever reads. A T-Beam is found here too, and paired
 * with; what goes between the two is BlePort's.
 */
public final class Ble {
    private Ble() {}

    // Each device as the look for it gave it. One with an address it made up for itself (many small ones) is only connected to
    // as that: by the address alone Android takes it for a registered one, which is another
    private static final Map<String, BluetoothDevice> HEARD = new ConcurrentHashMap<>();
    // The one last connected to: with the screen off that is looked for by its address too
    private static final String LAST = "last";

    private static android.content.SharedPreferences kept(Context c) {
        return c.getSharedPreferences("bluetooth", Context.MODE_PRIVATE);
    }

    static BluetoothAdapter adapter(Context c) {
        BluetoothManager m = (BluetoothManager) c.getSystemService(Context.BLUETOOTH_SERVICE);
        return m == null ? null : m.getAdapter();
    }

    private static boolean may(Context c, String permission) {
        return c.checkSelfPermission(permission) == PackageManager.PERMISSION_GRANTED;
    }

    /** What keeps the tablet from looking for Bluetooth devices now, in words; null for nothing */
    public static String trouble(Context c) {
        BluetoothAdapter a = adapter(c);
        if (a == null) return "This tablet has no Bluetooth";
        // (Android 12 and later: made of BLUETOOTH and BLUETOOTH_ADMIN as the app is installed, see the manifest)
        if (Build.VERSION.SDK_INT >= 31 && (!may(c, "android.permission.BLUETOOTH_SCAN") || !may(c, "android.permission.BLUETOOTH_CONNECT")))
            return "Tropo Tab isn't allowed to use Bluetooth";
        if (!may(c, Manifest.permission.ACCESS_FINE_LOCATION))
            return "Tropo Tab isn't allowed to look for Bluetooth devices (Android calls that Location)";
        if (!a.isEnabled()) return "Bluetooth is off on the tablet";
        return locates(c) ? null : "Location is off on the tablet: Android finds no Bluetooth devices without it";
    }

    /** Android's Location is on */
    private static boolean locates(Context c) {
        LocationManager l = (LocationManager) c.getSystemService(Context.LOCATION_SERVICE);
        if (l == null) return false;
        if (Build.VERSION.SDK_INT >= 28) return l.isLocationEnabled();
        try {
            return l.isProviderEnabled(LocationManager.GPS_PROVIDER) || l.isProviderEnabled(LocationManager.NETWORK_PROVIDER);
        } catch (RuntimeException e) {          // no such provider
            return false;
        }
    }

    // --- Paired with a T-Beam (tropotab/air.py) ---------------------------------------------------------------------------------

    /** Paired with a device that shows a code, which is given here: Android would ask for it in a window of its own, which has no
     *  place where Tropo has the tablet to itself. IOException says why it didn't come to that within so many ms */
    public static void pair(Context c, String address, String code, int ms) throws IOException {
        BluetoothAdapter a = adapter(c);
        if (a == null || !a.isEnabled()) throw new IOException("Bluetooth is off on the tablet");
        BluetoothDevice heard = HEARD.get(address), d = heard == null ? a.getRemoteDevice(address) : heard;
        long end = SystemClock.elapsedRealtime() + ms;
        // (from an earlier time: it may not know the tablet any more, and now it has a new code for it)
        if (d.getBondState() != BluetoothDevice.BOND_NONE) unpair(c, address);
        Object lock = new Object();
        boolean[] asked = {false};
        BroadcastReceiver r = new BroadcastReceiver() {
            @Override
            public void onReceive(Context x, Intent i) {
                BluetoothDevice of = i.getParcelableExtra(BluetoothDevice.EXTRA_DEVICE);
                if (of == null || !of.getAddress().equals(d.getAddress())) return;
                if (BluetoothDevice.ACTION_PAIRING_REQUEST.equals(i.getAction())) {
                    asked[0] = true;
                    boolean took = of.setPin(code.getBytes(StandardCharsets.UTF_8));
                    Log.i("TropoTab", "The T-Beam's code was asked for (" + i.getIntExtra(BluetoothDevice.EXTRA_PAIRING_VARIANT, -1) + "): " + took);
                    if (isOrderedBroadcast()) abortBroadcast();
                }
                synchronized (lock) {
                    lock.notifyAll();
                }
            }
        };
        IntentFilter f = new IntentFilter(BluetoothDevice.ACTION_PAIRING_REQUEST);
        f.addAction(BluetoothDevice.ACTION_BOND_STATE_CHANGED);
        f.setPriority(IntentFilter.SYSTEM_HIGH_PRIORITY - 1);
        // (on a thread of its own: this one waits)
        HandlerThread t = new HandlerThread("pair");
        t.start();
        if (Build.VERSION.SDK_INT >= 33) c.registerReceiver(r, f, null, new Handler(t.getLooper()), Context.RECEIVER_EXPORTED);
        else c.registerReceiver(r, f, null, new Handler(t.getLooper()));
        try {
            if (!d.createBond()) throw new IOException("Android didn't begin to pair");
            boolean began = false;
            synchronized (lock) {
                while (true) {
                    int s = d.getBondState();
                    if (s == BluetoothDevice.BOND_BONDED) return;
                    if (s == BluetoothDevice.BOND_BONDING) began = true;
                    else if (began) throw new IOException(asked[0] ? "The T-Beam didn't take that code. It shows another one now" :
                            "The T-Beam didn't pair: its Bluetooth page has to be open");
                    long left = end - SystemClock.elapsedRealtime();
                    if (left <= 0) throw new IOException("The T-Beam didn't answer: is it on, and near?");
                    try {
                        lock.wait(Math.min(left, 300));
                    } catch (InterruptedException e) {
                        throw new IOException("Stopped");
                    }
                }
            }
        } finally {
            c.unregisterReceiver(r);
            t.quitSafely();
        }
    }

    public static boolean paired(Context c, String address) {
        BluetoothAdapter a = adapter(c);
        try {
            return a != null && a.isEnabled() && a.getRemoteDevice(address).getBondState() == BluetoothDevice.BOND_BONDED;
        } catch (RuntimeException e) {
            return false;
        }
    }

    /** Android has no such thing for an app, but its own Settings use this */
    public static void unpair(Context c, String address) {
        BluetoothAdapter a = adapter(c);
        if (a == null || !a.isEnabled()) return;
        BluetoothDevice d = a.getRemoteDevice(address);
        try {
            d.getClass().getMethod(d.getBondState() == BluetoothDevice.BOND_BONDING ? "cancelBondProcess" : "removeBond").invoke(d);
        } catch (ReflectiveOperationException | RuntimeException e) {
            Log.w("TropoTab", "Android keeps it paired: " + e);
        }
        for (int i = 0; i < 30 && d.getBondState() != BluetoothDevice.BOND_NONE; i++) SystemClock.sleep(100);
    }

    /** A look for devices: next() gives each one heard, once for all that it says of itself, until stop() */
    public static final class Scan extends ScanCallback {
        private final LinkedBlockingQueue<Object> heard = new LinkedBlockingQueue<>(500);
        private final Map<String, String> told = new ConcurrentHashMap<>();
        private BluetoothLeScanner scanner;

        /**
         * service: with the screen off Android wants to be told what for, and gives only what offers this. closely: it listens all
         * the time, not for a quarter of it, so that one which says seldom that it is there is found in seconds
         */
        public Scan(Context c, String service, boolean closely) throws IOException {
            BluetoothAdapter a = adapter(c);
            scanner = a == null ? null : a.getBluetoothLeScanner();
            if (scanner == null) throw new IOException("Bluetooth is off on the tablet");
            PowerManager p = (PowerManager) c.getSystemService(Context.POWER_SERVICE);
            List<ScanFilter> filters = null;
            if (p != null && !p.isInteractive()) {
                filters = new ArrayList<>();
                filters.add(new ScanFilter.Builder().setServiceUuid(new ParcelUuid(UUID.fromString(service))).build());
                String last = kept(c).getString(LAST, null);
                if (last != null) filters.add(new ScanFilter.Builder().setDeviceAddress(last).build());
            }
            ScanSettings s = new ScanSettings.Builder().setScanMode(closely ? ScanSettings.SCAN_MODE_LOW_LATENCY
                    : ScanSettings.SCAN_MODE_BALANCED).build();
            try {
                scanner.startScan(filters, s, this);
            } catch (RuntimeException e) {      // no permission, or the adapter just went off
                throw new IOException(e.getMessage());
            }
        }

        @Override
        public void onScanResult(int type, ScanResult r) {
            // (each says so several times a second: only what is new goes on)
            ScanRecord rec = r.getScanRecord();
            String says = rec == null ? "" : rec.getDeviceName() + " " + rec.getServiceUuids();
            if (!says.equals(told.put(r.getDevice().getAddress(), says))) heard.offer(r);
        }

        @Override
        public void onBatchScanResults(List<ScanResult> all) {
            for (ScanResult r : all) onScanResult(0, r);
        }

        /** How many different devices so far */
        public int count() {
            return told.size();
        }

        @Override
        public void onScanFailed(int code) {
            heard.offer("Android didn't start looking (code " + code + ")");
        }

        /** The next one heard within so many ms: {"address", "name", "local", "services", "rssi"}, or null */
        public String next(int ms) throws IOException {
            Object o;
            try {
                o = heard.poll(ms, TimeUnit.MILLISECONDS);
            } catch (InterruptedException e) {
                return null;
            }
            if (o == null) return null;
            if (o instanceof String) throw new IOException((String) o);
            ScanResult r = (ScanResult) o;
            if (HEARD.size() > 500) HEARD.clear();
            HEARD.put(r.getDevice().getAddress(), r.getDevice());
            ScanRecord rec = r.getScanRecord();
            JSONArray services = new JSONArray();
            if (rec != null && rec.getServiceUuids() != null)
                for (ParcelUuid u : rec.getServiceUuids()) services.put(u.getUuid().toString());
            String name = null;
            try {
                name = r.getDevice().getName();
            } catch (SecurityException e) {
                // not allowed to ask
            }
            try {
                return new JSONObject().put("address", r.getDevice().getAddress()).put("name", name == null ? "" : name)
                        .put("local", rec == null || rec.getDeviceName() == null ? "" : rec.getDeviceName())
                        .put("services", services).put("rssi", r.getRssi()).toString();
            } catch (JSONException e) {
                throw new IllegalStateException(e);
            }
        }

        public void stop() {
            BluetoothLeScanner s = scanner;
            scanner = null;
            try {
                if (s != null) s.stopScan(this);
            } catch (RuntimeException e) {
                // Bluetooth went off meanwhile
            }
        }
    }

    /** One device, connected */
    public static final class Link extends BluetoothGattCallback {
        private final Object lock = new Object();
        private BluetoothGatt gatt;
        private boolean up, ready, answered;
        private int status;
        private byte[] value;

        /** Connected, its services known: IOException when that takes longer than so many ms, or fails */
        public Link(Context c, String address, int ms) throws IOException {
            BluetoothAdapter a = adapter(c);
            if (a == null || !a.isEnabled()) throw new IOException("Bluetooth is off on the tablet");
            BluetoothDevice d = HEARD.get(address.toUpperCase(java.util.Locale.ROOT));
            if (d == null) d = a.getRemoteDevice(address.toUpperCase(java.util.Locale.ROOT));
            try {
                gatt = Build.VERSION.SDK_INT >= 23 ? d.connectGatt(c, false, this, BluetoothDevice.TRANSPORT_LE)
                        : d.connectGatt(c, false, this);
            } catch (RuntimeException e) {
                throw new IOException(e.getMessage());
            }
            if (gatt == null) throw new IOException("Android didn't connect");
            long end = System.nanoTime() + ms * 1000000L;
            synchronized (lock) {
                while (!ready && status == 0) if (!await(end)) break;
                if (ready) {
                    kept(c).edit().putString(LAST, d.getAddress()).apply();
                    return;
                }
            }
            close();
            throw new IOException(status == 0 ? "No connection in " + ms / 1000 + " s" : "The connection failed (" + status + ")");
        }

        private boolean await(long end) {
            long left = (end - System.nanoTime()) / 1000000L;
            if (left <= 0) return false;
            try {
                lock.wait(left);
            } catch (InterruptedException e) {
                return false;
            }
            return true;
        }

        @Override
        public void onConnectionStateChange(BluetoothGatt g, int s, int now) {
            if (now == BluetoothProfile.STATE_CONNECTED && s == BluetoothGatt.GATT_SUCCESS) {
                synchronized (lock) {
                    up = true;
                }
                g.discoverServices();
                return;
            }
            synchronized (lock) {
                up = false;
                status = s == 0 ? -1 : s;
                answered = true;
                lock.notifyAll();
            }
        }

        @Override
        public void onServicesDiscovered(BluetoothGatt g, int s) {
            synchronized (lock) {
                if (s == BluetoothGatt.GATT_SUCCESS) ready = true;
                else status = s;
                lock.notifyAll();
            }
        }

        @Override
        @SuppressWarnings("deprecation")
        public void onCharacteristicRead(BluetoothGatt g, BluetoothGattCharacteristic ch, int s) {
            synchronized (lock) {
                value = s == BluetoothGatt.GATT_SUCCESS ? ch.getValue() : null;
                answered = true;
                lock.notifyAll();
            }
        }

        public boolean connected() {
            synchronized (lock) {
                return up && ready && gatt != null;
            }
        }

        /** A characteristic's value: IOException when it can't be read within so many ms */
        public byte[] read(String uuid, int ms) throws IOException {
            BluetoothGatt g = gatt;
            if (g == null || !connected()) throw new IOException("Not connected");
            UUID want = UUID.fromString(uuid);
            BluetoothGattCharacteristic ch = null;
            for (BluetoothGattService s : g.getServices())
                if (ch == null) ch = s.getCharacteristic(want);
            if (ch == null) throw new IOException("It has no characteristic " + uuid);
            long end = System.nanoTime() + ms * 1000000L;
            synchronized (lock) {
                answered = false;
                value = null;
                if (!g.readCharacteristic(ch)) throw new IOException("Android didn't ask for " + uuid);
                while (!answered) if (!await(end)) break;
                if (value == null) throw new IOException(answered ? "It didn't give " + uuid : "No answer for " + uuid);
                return value;
            }
        }

        public void close() {
            BluetoothGatt g;
            synchronized (lock) {
                g = gatt;
                gatt = null;
                up = false;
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
}
