package android.media;

import android.content.Context;

import java.util.ArrayList;
import java.util.Collections;
import java.util.List;

public class SoundPool {
    public static AudioManager manager;
    public static final List<Integer> stopped = Collections.synchronizedList(new ArrayList<>());
    private final List<String> names = new ArrayList<>();
    private OnLoadCompleteListener told;
    private int usage, last;

    public interface OnLoadCompleteListener {
        void onLoadComplete(SoundPool p, int id, int status);
    }

    public static class Builder {
        private final SoundPool p = new SoundPool();

        public Builder setMaxStreams(int n) {
            return this;
        }

        public Builder setAudioAttributes(AudioAttributes a) {
            p.usage = a.usage;
            return this;
        }

        public SoundPool build() {
            return p;
        }
    }

    public void setOnLoadCompleteListener(OnLoadCompleteListener l) {
        told = l;
    }

    public int load(Context c, int res, int priority) {
        names.add(c.getResources().name(res));
        told.onLoadComplete(this, names.size(), 0);
        return names.size();
    }

    public int play(int id, float l, float r, int priority, int loop, float rate) {
        for (AudioDeviceInfo d : manager.goes(usage, null)) d.pool.add(names.get(id - 1));
        return ++last;
    }

    public void stop(int stream) {
        stopped.add(stream);
    }
}
