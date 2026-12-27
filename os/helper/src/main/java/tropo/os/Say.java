package tropo.os;

import android.content.ContentProvider;
import android.content.ContentValues;
import android.database.Cursor;
import android.net.Uri;
import android.os.Bundle;
import android.provider.Settings;

/**
 * Whether Tropo is to have the tablet at its next start: "own", "1" or "0". It is kept among Android's settings, where
 * own.sh looks at each start; with nothing there, as on a new tablet, it is to.
 */
public final class Say extends ContentProvider {
    static final String OWN = "tropo_own";

    @Override
    public boolean onCreate() {
        return true;
    }

    @Override
    public Bundle call(String what, String value, Bundle more) {
        if ("own".equals(what) && ("1".equals(value) || "0".equals(value)))
            Settings.Global.putString(getContext().getContentResolver(), OWN, value);
        return null;
    }

    @Override
    public Cursor query(Uri u, String[] a, String b, String[] d, String e) {
        return null;
    }

    @Override
    public String getType(Uri u) {
        return null;
    }

    @Override
    public Uri insert(Uri u, ContentValues v) {
        return null;
    }

    @Override
    public int delete(Uri u, String a, String[] b) {
        return 0;
    }

    @Override
    public int update(Uri u, ContentValues v, String a, String[] b) {
        return 0;
    }
}
