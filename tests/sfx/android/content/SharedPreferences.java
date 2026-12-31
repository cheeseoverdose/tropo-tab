package android.content;

import java.util.HashMap;
import java.util.Map;

public class SharedPreferences {
    private final Map<String, Object> all = new HashMap<>();

    public boolean getBoolean(String k, boolean v) {
        return (Boolean) all.getOrDefault(k, v);
    }

    public float getFloat(String k, float v) {
        return (Float) all.getOrDefault(k, v);
    }

    public Editor edit() {
        return new Editor();
    }

    public class Editor {
        public Editor putBoolean(String k, boolean v) {
            all.put(k, v);
            return this;
        }

        public Editor putFloat(String k, float v) {
            all.put(k, v);
            return this;
        }

        public void apply() {}
    }
}
