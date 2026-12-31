package android.media;

import java.util.ArrayList;
import java.util.Collections;
import java.util.List;

/** One of the tablet's sound outputs, and everything that has come out of it */
public class AudioDeviceInfo {
    public static final int TYPE_BUILTIN_SPEAKER = 2, TYPE_WIRED_HEADSET = 3, TYPE_WIRED_HEADPHONES = 4, TYPE_LINE_ANALOG = 5, TYPE_BLUETOOTH_A2DP = 8, TYPE_USB_DEVICE = 11,
        TYPE_USB_ACCESSORY = 12;
    private final int type;
    public final List<String> pool = Collections.synchronizedList(new ArrayList<>());
    /** What isn't silence, in samples: of a radio's own sound (all of it 1000), and of anything else */
    public volatile int radio, other;

    public AudioDeviceInfo(int type) {
        this.type = type;
    }

    public int getType() {
        return type;
    }

    public int getId() {
        return type;
    }

    public CharSequence getProductName() {
        return "output " + type;
    }
}
