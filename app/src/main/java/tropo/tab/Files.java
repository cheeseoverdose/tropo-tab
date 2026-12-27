package tropo.tab;

import android.content.ContentProvider;
import android.content.ContentResolver;
import android.content.ContentValues;
import android.content.Context;
import android.database.Cursor;
import android.database.MatrixCursor;
import android.media.MediaScannerConnection;
import android.net.Uri;
import android.os.Build;
import android.os.Environment;
import android.os.ParcelFileDescriptor;
import android.provider.OpenableColumns;
import android.webkit.MimeTypeMap;

import java.io.File;
import java.io.FileNotFoundException;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;

/** Files given to other apps (an update to Android's installer, a place for the camera app's photo), and files saved in Downloads */
public final class Files extends ContentProvider {
    /** The one folder other apps can be given something from, each time by an address of its own */
    static File folder(Context c) {
        File f = new File(c.getCacheDir(), "out");
        f.mkdirs();
        return f;
    }

    static Uri uri(Context c, File f) {
        return new Uri.Builder().scheme("content").authority(c.getPackageName() + ".files").appendPath(f.getName()).build();
    }

    private File file(Uri u) throws FileNotFoundException {
        String n = u.getLastPathSegment();
        if (u.getPathSegments().size() != 1 || n == null || n.contains("/") || n.startsWith(".")) throw new FileNotFoundException();
        return new File(folder(getContext()), n);
    }

    @Override
    public boolean onCreate() {
        return true;
    }

    @Override
    public ParcelFileDescriptor openFile(Uri u, String mode) throws FileNotFoundException {
        return ParcelFileDescriptor.open(file(u), ParcelFileDescriptor.parseMode(mode));
    }

    @Override
    public String getType(Uri u) {
        return type(u.getLastPathSegment());
    }

    static String type(String name) {
        String end = name == null ? "" : name.substring(name.lastIndexOf('.') + 1).toLowerCase(java.util.Locale.ROOT);
        String t = MimeTypeMap.getSingleton().getMimeTypeFromExtension(end);
        return t != null ? t : end.equals("apk") ? "application/vnd.android.package-archive" : "application/octet-stream";
    }

    @Override
    public Cursor query(Uri u, String[] what, String sel, String[] args, String order) {
        String[] have = {OpenableColumns.DISPLAY_NAME, OpenableColumns.SIZE};
        MatrixCursor c = new MatrixCursor(what == null ? have : what, 1);
        try {
            File f = file(u);
            MatrixCursor.RowBuilder r = c.newRow();
            for (String w : what == null ? have : what)
                r.add(w.equals(have[0]) ? f.getName() : w.equals(have[1]) ? (Object) f.length() : null);
        } catch (FileNotFoundException e) {
            // no row
        }
        return c;
    }

    @Override
    public Uri insert(Uri u, ContentValues v) {
        return null;
    }

    @Override
    public int delete(Uri u, String sel, String[] args) {
        return 0;
    }

    @Override
    public int update(Uri u, ContentValues v, String sel, String[] args) {
        return 0;
    }

    /** A file into the tablet's Downloads, under a name of its own there: that name. Up to Android 9 it needs Storage allowed */
    static String save(Context c, String name, String type, InputStream in) throws IOException {
        name = name.replaceAll("[\\\\/:*?\"<>|\\p{Cntrl}]", "_");
        if (name.isEmpty() || name.startsWith(".")) name = "file" + name;
        if (Build.VERSION.SDK_INT >= 29) {
            ContentValues v = new ContentValues();
            v.put(OpenableColumns.DISPLAY_NAME, name);
            v.put("mime_type", type == null ? type(name) : type);
            v.put("is_pending", 1);
            ContentResolver r = c.getContentResolver();
            Uri u = r.insert(Uri.parse("content://media/external/downloads"), v);
            if (u == null) throw new IOException("Android didn't take the file");
            try (OutputStream o = r.openOutputStream(u)) {
                copy(in, o);
            } catch (IOException e) {
                r.delete(u, null, null);
                throw e;
            }
            v.clear();
            v.put("is_pending", 0);
            r.update(u, v, null, null);
            return name;
        }
        File d = Environment.getExternalStoragePublicDirectory(Environment.DIRECTORY_DOWNLOADS);
        d.mkdirs();
        int dot = name.lastIndexOf('.');
        String stem = dot > 0 ? name.substring(0, dot) : name, end = dot > 0 ? name.substring(dot) : "";
        File f = new File(d, name);
        for (int i = 1; f.exists(); i++) f = new File(d, stem + " (" + i + ")" + end);
        try (OutputStream o = new FileOutputStream(f)) {
            copy(in, o);
        } catch (IOException e) {
            f.delete();
            throw e;
        }
        MediaScannerConnection.scanFile(c, new String[] {f.getPath()}, null, null);     // so a computer sees it over USB
        return f.getName();
    }

    static void copy(InputStream in, OutputStream out) throws IOException {
        byte[] b = new byte[1 << 16];
        for (int n; (n = in.read(b)) > 0; ) out.write(b, 0, n);
    }
}
