package org.json;

import java.util.Map;
import java.util.TreeMap;

public class JSONObject {
    private final Map<String, Object> all = new TreeMap<>();

    public JSONObject put(String k, Object v) throws JSONException {
        if (k == null) throw new JSONException();
        all.put(k, v);
        return this;
    }

    @Override
    public String toString() {
        return all.toString();
    }
}
