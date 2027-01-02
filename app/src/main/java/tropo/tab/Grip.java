package tropo.tab;

import android.app.Activity;
import android.content.Context;
import android.os.SystemClock;
import android.util.SparseArray;
import android.view.InputDevice;
import android.view.MotionEvent;
import android.view.View;

import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.RandomAccessFile;
import java.nio.charset.StandardCharsets;
import java.text.SimpleDateFormat;
import java.util.Date;
import java.util.HashSet;
import java.util.Locale;
import java.util.Set;

/**
 * The fingers on a window of Tropo's, without those that only hold the tablet. To Android a thumb that rests on the edge of the glass is a finger like any other: the next one
 * is a second finger then, which presses nothing on a page. Held like that the tablet seemed dead (2 January 2027). So a finger that has kept still at the edge for a moment, or
 * anywhere for some seconds (the glass may only think that it is there), counts no more once another one comes down. (Nor is the screen turned with a thumb there: Tilt)
 */
final class Grip {
    /** Where the events go on to: the window's own way with them */
    interface Way {
        boolean give(MotionEvent e);
    }

    /** One on the glass: where it came down or last went from, and since when it has kept to that */
    private static final class Finger {
        float x, y;
        long since;
    }

    private static final int EDGE_MM = 5, STILL_MM = 2;             // so near the edge; and so far it may roll without having moved
    private static final long SOON_MS = 500, LATE_MS = 5000;        // it rests after so long at the edge, and elsewhere
    /** How many fingers have come down on Tropo's windows, one after another */
    static volatile int felt;
    private static final long MOST = 64 << 10;                      // of what is written down

    private final Activity a;
    private final Way way;
    private final float mm;
    private final SparseArray<Finger> on = new SparseArray<>();     // by Android's number for each
    private final Set<Integer> rest = new HashSet<>();              // ... of those that count no more
    private boolean told, own;              // the window has a finger down; and by events made here, which its end has to come by too
    private long began, used;

    Grip(Activity a, Way way) {
        this.a = a;
        this.way = way;
        mm = a.getResources().getDisplayMetrics().density * 160 / 25.4f;
    }

    private boolean atEdge(Finger f) {
        View v = a.getWindow().getDecorView();
        float e = EDGE_MM * mm;
        return f.x < e || f.y < e || f.x > v.getWidth() - e || f.y > v.getHeight() - e;
    }

    private boolean rests(Finger f, long now) {
        return now - f.since >= (atEdge(f) ? SOON_MS : LATE_MS);
    }

    private void put(MotionEvent e, int i) {
        Finger f = on.get(e.getPointerId(i));
        float x = e.getX(i), y = e.getY(i);
        if (f != null && Math.hypot(x - f.x, y - f.y) < STILL_MM * mm) return;
        if (f == null) on.put(e.getPointerId(i), f = new Finger());
        f.x = x;
        f.y = y;
        f.since = e.getEventTime();
    }

    /** Each event of the window's, before anything in it has it (dispatchTouchEvent) */
    boolean give(MotionEvent e) {
        if (!e.isFromSource(InputDevice.SOURCE_TOUCHSCREEN)) return way.give(e);
        int i = e.getActionIndex(), id = e.getPointerId(i);
        switch (e.getActionMasked()) {
            case MotionEvent.ACTION_DOWN:
                felt++;
                on.clear();
                rest.clear();
                put(e, i);
                told = true;
                own = false;
                return way.give(e);
            case MotionEvent.ACTION_POINTER_DOWN:
                boolean holds = true;               // all that are down already only hold the tablet
                for (int k = 0; k < on.size(); k++) holds &= rest.contains(on.keyAt(k)) || rests(on.valueAt(k), e.getEventTime());
                if (holds) {
                    if (told) pass(made(e, MotionEvent.ACTION_CANCEL, id, false));
                    if (rest.size() < on.size()) say("Held at " + where() + ": not counted, for a finger at " + at(e.getX(i), e.getY(i)));
                    for (int k = 0; k < on.size(); k++) rest.add(on.keyAt(k));
                    told = own = true;
                    began = e.getEventTime();
                }
                put(e, i);
                return own ? pass(made(e, holds ? MotionEvent.ACTION_DOWN : e.getActionMasked(), id, true)) : way.give(e);
            case MotionEvent.ACTION_MOVE:
                for (int k = 0; k < e.getPointerCount(); k++) put(e, k);
                return own ? !told || pass(made(e, e.getActionMasked(), id, true)) : way.give(e);
            case MotionEvent.ACTION_POINTER_UP:
                if (!own) {
                    on.remove(id);
                    return way.give(e);
                }
                if (!rest.contains(id)) {
                    told = on.size() - rest.size() > 1;
                    pass(made(e, told ? e.getActionMasked() : MotionEvent.ACTION_UP, id, true));
                    used = e.getEventTime();
                }
                on.remove(id);
                rest.remove(id);
                return true;
            case MotionEvent.ACTION_UP:
            case MotionEvent.ACTION_CANCEL:
                boolean was = told, mine = own;
                MotionEvent last = was && mine ? made(e, e.getActionMasked(), id, true) : null;
                used = used();
                on.clear();
                rest.clear();
                told = own = false;
                return !was || (mine ? pass(last) : way.give(e));
            default:
                return way.give(e);
        }
    }

    private boolean pass(MotionEvent e) {
        boolean yes = way.give(e);
        e.recycle();
        return yes;
    }

    /** That event with only the fingers that count (with: the one it is about too), as if it were all there was */
    private MotionEvent made(MotionEvent e, int what, int about, boolean with) {
        int n = 0, at = 0;
        int[] which = new int[e.getPointerCount()];
        for (int k = 0; k < which.length; k++) {
            int id = e.getPointerId(k);
            if (rest.contains(id) || id == about && !with) continue;
            if (id == about) at = n;
            which[n++] = k;
        }
        MotionEvent.PointerProperties[] who = new MotionEvent.PointerProperties[n];
        for (int k = 0; k < n; k++) e.getPointerProperties(which[k], who[k] = new MotionEvent.PointerProperties());
        if (what == MotionEvent.ACTION_POINTER_DOWN || what == MotionEvent.ACTION_POINTER_UP) what |= at << MotionEvent.ACTION_POINTER_INDEX_SHIFT;
        int past = what == MotionEvent.ACTION_MOVE ? e.getHistorySize() : 0;
        MotionEvent m = MotionEvent.obtain(own ? began : e.getDownTime(), past > 0 ? e.getHistoricalEventTime(0) : e.getEventTime(), what, n, who, places(e, which, n, past > 0 ? 0 : -1),
                e.getMetaState(), e.getButtonState(), e.getXPrecision(), e.getYPrecision(), e.getDeviceId(), e.getEdgeFlags(), e.getSource(), e.getFlags());
        for (int h = 1; h < past; h++) m.addBatch(e.getHistoricalEventTime(h), places(e, which, n, h), e.getMetaState());
        if (past > 0) m.addBatch(e.getEventTime(), places(e, which, n, -1), e.getMetaState());
        return m;
    }

    private static MotionEvent.PointerCoords[] places(MotionEvent e, int[] which, int n, int past) {
        MotionEvent.PointerCoords[] c = new MotionEvent.PointerCoords[n];
        for (int k = 0; k < n; k++) {
            c[k] = new MotionEvent.PointerCoords();
            if (past < 0) e.getPointerCoords(which[k], c[k]);
            else e.getHistoricalPointerCoords(which[k], past, c[k]);
        }
        return c;
    }

    /** When a finger that does something was last on the glass: now, while one is (0: none was yet) */
    long used() {
        for (int k = 0; k < on.size(); k++) if (!rest.contains(on.keyAt(k)) && !rests(on.valueAt(k), SystemClock.uptimeMillis())) return SystemClock.uptimeMillis();
        return used;
    }

    // --- Written down, for whoever looks for the reason when it seems dead again (data/touch.log, by way of tropotab/claude.py) ----------------------------

    private static String at(float x, float y) {
        return Math.round(x) + "," + Math.round(y);
    }

    /** Those on the glass, and for how long each has kept still */
    String where() {
        StringBuilder s = new StringBuilder();
        for (int k = 0; k < on.size(); k++) {
            Finger f = on.valueAt(k);
            s.append(k > 0 ? " and " : "").append(at(f.x, f.y)).append(String.format(Locale.ENGLISH, " (%.1f s)", (SystemClock.uptimeMillis() - f.since) / 1000f));
        }
        return s.toString();
    }

    void say(String what) {
        say(a.getApplicationContext(), what);
    }

    static void say(Context c, String what) {
        String line = new SimpleDateFormat("yyyy-MM-dd HH:mm:ss", Locale.ENGLISH).format(new Date()) + "  " + what + "\n";
        new Thread(() -> write(c, line), "touch").start();
    }

    private static synchronized void write(Context c, String line) {
        File f = new File(c.getFilesDir(), "data/touch.log");
        try {
            byte[] kept = new byte[0];
            if (f.length() > MOST) try (RandomAccessFile r = new RandomAccessFile(f, "r")) {        // (its newer half)
                r.seek(f.length() - MOST / 2);
                r.readLine();
                kept = new byte[(int) (r.length() - r.getFilePointer())];
                r.readFully(kept);
            }
            try (FileOutputStream o = new FileOutputStream(f, kept.length == 0)) {
                o.write(kept);
                o.write(line.getBytes(StandardCharsets.UTF_8));
            }
        } catch (IOException e) {
            // it isn't worth more
        }
    }
}
