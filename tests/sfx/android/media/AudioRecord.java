package android.media;

public class AudioRecord {
    public static final int STATE_INITIALIZED = 1, RECORDSTATE_RECORDING = 3;

    public AudioRecord(int source, int rate, int mask, int enc, int size) {}

    public static int getMinBufferSize(int rate, int mask, int enc) {
        return rate / 10;
    }

    public int getState() {
        return 0;
    }

    public int getRecordingState() {
        return 0;
    }

    public boolean setPreferredDevice(AudioDeviceInfo d) {
        return true;
    }

    public AudioDeviceInfo getRoutedDevice() {
        return null;
    }

    public void startRecording() {}

    public int read(byte[] b, int at, int n) {
        return -1;
    }

    public void stop() {}

    public void release() {}
}
