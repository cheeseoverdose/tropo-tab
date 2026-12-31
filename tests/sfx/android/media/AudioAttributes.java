package android.media;

public class AudioAttributes {
    public static final int USAGE_MEDIA = 1, USAGE_ALARM = 4, CONTENT_TYPE_MUSIC = 2, CONTENT_TYPE_SONIFICATION = 4, FLAG_LOW_LATENCY = 256;
    public int usage;

    public static class Builder {
        private final AudioAttributes a = new AudioAttributes();

        public Builder setUsage(int u) {
            a.usage = u;
            return this;
        }

        public Builder setContentType(int t) {
            return this;
        }

        public Builder setFlags(int f) {
            return this;
        }

        public AudioAttributes build() {
            return a;
        }
    }
}
