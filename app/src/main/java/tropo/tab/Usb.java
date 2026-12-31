package tropo.tab;

import android.app.PendingIntent;
import android.content.Context;
import android.content.Intent;
import android.hardware.usb.UsbConstants;
import android.hardware.usb.UsbDevice;
import android.hardware.usb.UsbManager;
import android.os.Build;

import com.hoho.android.usbserial.driver.CdcAcmSerialDriver;
import com.hoho.android.usbserial.driver.ProbeTable;
import com.hoho.android.usbserial.driver.UsbSerialDriver;
import com.hoho.android.usbserial.driver.UsbSerialPort;
import com.hoho.android.usbserial.driver.UsbSerialProber;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.util.ArrayList;
import java.util.List;

/** The USB serial cables plugged into the tablet: a programming cable's chip (CH340, CP210x, FTDI, PL2303, CDC), or a LilyGO
 *  radio on an ordinary one (the ESP32-S3's own port, or the CH343P in a T-Display P4: CDC too) */
public final class Usb {
    static final String ALLOWED = "tropo.tab.USB_ALLOWED";

    private Usb() {}

    private static List<UsbSerialDriver> drivers(UsbManager m) {
        List<UsbSerialDriver> found = new ArrayList<>(UsbSerialProber.getDefaultProber().findAllDrivers(m));
        // Chips of WCH's that speak plain CDC and aren't in the library's list (a few newer cables have them)
        ProbeTable more = new ProbeTable();
        for (int pid : new int[] {0x55d2, 0x55d3, 0x55d4, 0x55d5, 0x55d8}) more.addProduct(0x1a86, pid, CdcAcmSerialDriver.class);
        for (UsbSerialDriver d : new UsbSerialProber(more).findAllDrivers(m)) {
            boolean have = false;
            for (UsbSerialDriver f : found) have |= f.getDevice().getDeviceName().equals(d.getDevice().getDeviceName());
            if (!have) found.add(d);
        }
        return found;
    }

    private static UsbManager manager(Context c) {
        return (UsbManager) c.getSystemService(Context.USB_SERVICE);
    }

    private static String name(UsbSerialPort p) {
        String dev = p.getDriver().getDevice().getDeviceName();
        return p.getPortNumber() == 0 ? dev : dev + "#" + p.getPortNumber();
    }

    /** [{"name", "vid", "pid", "chip", "product", "allowed"}], a steady order: the name is what UsbPort.open takes */
    public static String list(Context c) {
        JSONArray out = new JSONArray();
        UsbManager m = manager(c);
        if (m == null) return out.toString();
        List<UsbSerialPort> ports = new ArrayList<>();
        for (UsbSerialDriver d : drivers(m)) ports.addAll(d.getPorts());
        ports.sort((a, b) -> name(a).compareTo(name(b)));
        for (UsbSerialPort p : ports) {
            UsbDevice d = p.getDriver().getDevice();
            try {
                String product = null;
                try {
                    product = d.getProductName();
                } catch (SecurityException e) {
                    // not allowed to ask it yet
                }
                out.put(new JSONObject().put("name", name(p)).put("vid", d.getVendorId()).put("pid", d.getProductId())
                        .put("chip", p.getDriver().getClass().getSimpleName().replace("SerialDriver", ""))
                        .put("product", product == null ? "" : product).put("allowed", m.hasPermission(d)));
            } catch (JSONException e) {
                throw new IllegalStateException(e);
            }
        }
        return out.toString();
    }

    /** What else is on the tablet's USB port, that list() leaves out because nothing Tropo knows answers there: a memory stick, a keyboard, or a radio
     *  whose firmware makes something else of its plug: [{"vid", "pid", "product"}]. For a page that has to say why it doesn't see a radio */
    public static String others(Context c) {
        JSONArray out = new JSONArray();
        UsbManager m = manager(c);
        if (m == null) return out.toString();
        List<String> known = new ArrayList<>();
        for (UsbSerialDriver d : drivers(m)) known.add(d.getDevice().getDeviceName());
        for (UsbDevice d : m.getDeviceList().values()) {
            if (known.contains(d.getDeviceName()) || d.getDeviceClass() == UsbConstants.USB_CLASS_HUB) continue;
            try {
                String product = null;
                try {
                    product = d.getProductName();
                } catch (SecurityException e) {
                    // not allowed to ask it
                }
                out.put(new JSONObject().put("vid", d.getVendorId()).put("pid", d.getProductId()).put("product", product == null ? "" : product));
            } catch (JSONException e) {
                throw new IllegalStateException(e);
            }
        }
        return out.toString();
    }

    static UsbSerialPort find(Context c, String name) {
        UsbManager m = manager(c);
        if (m == null) return null;
        for (UsbSerialDriver d : drivers(m))
            for (UsbSerialPort p : d.getPorts())
                if (name(p).equals(name)) return p;
        return null;
    }

    static boolean any(Context c) {
        UsbManager m = manager(c);
        return m != null && !drivers(m).isEmpty();
    }

    /** Whether one of them can hold a radio on the air once it has no power: a programming cable can, on the radio's PTT. A
     *  LilyGO radio's own USB port (Espressif's) isn't one. A T-Display P4's chip is in programming cables too, so of that one
     *  only what answers on it says which it is (PanelService.state) */
    static boolean keys(Context c) {
        UsbManager m = manager(c);
        if (m == null) return false;
        for (UsbSerialDriver d : drivers(m)) if (d.getDevice().getVendorId() != 0x303a) return true;
        return false;
    }

    /** Android's own question, for each cable it hasn't let the app use yet. How many it asks about */
    static int ask(Context c) {
        UsbManager m = manager(c);
        if (m == null) return 0;
        int n = 0;
        for (UsbSerialDriver d : drivers(m)) {
            if (m.hasPermission(d.getDevice())) continue;
            Intent i = new Intent(ALLOWED).setPackage(c.getPackageName());
            // (Android fills in the answer, so it has to be able to change it)
            int flags = Build.VERSION.SDK_INT >= 31 ? PendingIntent.FLAG_MUTABLE : 0;
            m.requestPermission(d.getDevice(), PendingIntent.getBroadcast(c, d.getDevice().getDeviceId(), i, flags));
            n++;
        }
        return n;
    }
}
