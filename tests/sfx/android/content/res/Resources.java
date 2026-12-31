package android.content.res;

import java.io.File;
import java.io.FileInputStream;
import java.io.IOException;
import java.io.InputStream;
import java.util.Arrays;
import java.util.List;

public class Resources {
    private final String raw;
    private final List<String> names;

    public Resources(String raw) {
        this.raw = raw;
        String[] n = new File(raw).list();
        Arrays.sort(n);
        names = Arrays.asList(n);
    }

    public String getResourcePackageName(int id) {
        return "tropo.tab";
    }

    public int getIdentifier(String name, String type, String pack) {
        return pack.equals("tropo.tab") && type.equals("raw") ? names.indexOf(name + ".wav") + 1 : 0;
    }

    public InputStream openRawResource(int id) {
        try {
            return new FileInputStream(new File(raw, names.get(id - 1)));
        } catch (IOException e) {
            throw new IllegalStateException(e);
        }
    }

    public String name(int id) {
        return names.get(id - 1).substring(2).replace(".wav", "");
    }
}
