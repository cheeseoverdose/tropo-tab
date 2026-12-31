package android.media;

import android.os.Handler;

import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.CopyOnWriteArrayList;

/** Where Android sends what: media into a cable where there is one, an alarm into it and out of the speaker both */
public class AudioManager {
    public static final int GET_DEVICES_INPUTS = 1, GET_DEVICES_OUTPUTS = 2, STREAM_MUSIC = 3, AUDIOFOCUS_GAIN_TRANSIENT_EXCLUSIVE = 4, AUDIO_SESSION_ID_GENERATE = 0;
    public final List<AudioDeviceInfo> out = new CopyOnWriteArrayList<>();
    /** It doesn't heed what a sound wishes for; it takes so long to say where one goes; and all that plays goes where the last to begin goes */
    public volatile boolean stubborn, drags;
    /** An alarm goes both ways whatever it wishes for, and Android says only the first of the two */
    public volatile boolean both;
    public volatile long slow;
    volatile AudioTrack latest;
    private AudioDeviceCallback told;
    private Handler by;

    public interface OnAudioFocusChangeListener {
        void onAudioFocusChange(int change);
    }

    public AudioDeviceInfo[] getDevices(int which) {
        return which == GET_DEVICES_OUTPUTS ? out.toArray(new AudioDeviceInfo[0]) : new AudioDeviceInfo[0];
    }

    public void registerAudioDeviceCallback(AudioDeviceCallback c, Handler h) {
        told = c;
        by = h;
        h.post(() -> c.onAudioDevicesAdded(getDevices(GET_DEVICES_OUTPUTS)));
    }

    public void plug(AudioDeviceInfo d) {
        out.add(d);
        if (told != null) by.post(() -> told.onAudioDevicesAdded(new AudioDeviceInfo[] {d}));
    }

    public void unplug(AudioDeviceInfo d) {
        out.remove(d);
        if (told != null) by.post(() -> told.onAudioDevicesRemoved(new AudioDeviceInfo[] {d}));
    }

    List<AudioDeviceInfo> goes(int usage, AudioDeviceInfo wish) {
        List<AudioDeviceInfo> l = new ArrayList<>();
        if (wish != null && !stubborn && !(both && usage == AudioAttributes.USAGE_ALARM)) {
            l.add(wish);
            return l;
        }
        AudioDeviceInfo speaker = null, cable = null;
        for (AudioDeviceInfo d : out) if (d.getType() == AudioDeviceInfo.TYPE_BUILTIN_SPEAKER) speaker = d; else if (d.getType() != AudioDeviceInfo.TYPE_BLUETOOTH_A2DP) cable = d;
        if (cable == null || usage == AudioAttributes.USAGE_ALARM) l.add(speaker);
        if (cable != null) l.add(cable);
        return l;
    }

    public String getProperty(String k) {
        return null;
    }

    public int getStreamVolume(int s) {
        return 7;
    }

    public int getStreamMaxVolume(int s) {
        return 15;
    }

    public void setStreamVolume(int s, int v, int flags) {}

    public int requestAudioFocus(OnAudioFocusChangeListener l, int s, int how) {
        return 1;
    }

    public int abandonAudioFocus(OnAudioFocusChangeListener l) {
        return 1;
    }
}
