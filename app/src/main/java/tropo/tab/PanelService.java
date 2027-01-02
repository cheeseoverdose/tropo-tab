package tropo.tab;

import android.app.AlarmManager;
import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.graphics.Color;
import android.hardware.usb.UsbManager;
import android.net.wifi.WifiManager;
import android.os.Build;
import android.os.Handler;
import android.os.IBinder;
import android.os.Looper;
import android.os.PowerManager;
import android.os.SystemClock;
import android.provider.Settings;
import android.util.Log;

import com.chaquo.python.PyException;

import java.io.PrintWriter;
import java.io.StringWriter;

/**
 * What runs while Tropo Tab is on: the Pi's panel (its web server, tropotab/panel.py, in this process) and, through Programs,
 * the bridge that has the radio's cable. A foreground service, so Android leaves it running with the screen off or another
 * app in front. It stops by itself when it has nothing to do: no cable, nobody looking, nothing under way.
 */
public final class PanelService extends Service {
    static final String STOP = "tropo.tab.STOP";
    private static final String RUNNING = "running", WARNINGS = "warnings2";      // (the first of that name had Android's sound)
    private static final int NOTE = 1, LOW = 2;
    private static final int LOW_PERCENT = 15;
    private static final long IDLE_MS = 15 * 60000L;
    /** For the Kestrel DROP's readings the tablet wakes every so often, for so long: the bridge asks for one every 15 seconds. And for a radio
     *  that is paired by Bluetooth, and away: whether it is back. One that has just gone is looked for so long before the tablet sleeps */
    private static final String WAKE = "tropo.tab.WAKE";
    private static final long READING_MS = 10 * 60000L, AWAKE_MS = 40000L, BACK_MS = 3 * 60000L;
    /** The driver of the SM-T380's touch screen in its LineageOS starts the chip again after a fault once, and then no more until the tablet has really slept: touch is dead till
     *  then (2 January 2027). So for so long after its screen has gone off the tablet may sleep, although a radio is connected by Bluetooth, which wakes it with what it sends */
    private static final long NAP_MS = 12000L;
    private static final String NAPPED = "tropo.tab.NAPPED";

    /** Where the panel is ("http://127.0.0.1:8088"), once it answers; what the page needs to be let in; how the start goes */
    static volatile String address, pass;
    static volatile String doing = "Starting";
    static volatile String failed;
    private static volatile boolean on;
    /** Whether the page is on the screen; whether Python has something under way; whether the user wants it kept running;
     *  whether what answers on the cable is a LilyGO radio, on a USB cable and not a programming cable; whether a Kestrel DROP is about, or
     *  a radio is to be looked for (it wakes for either now and then); whether a radio is connected by Bluetooth, which is as good as a cable */
    static volatile boolean visible;
    private static volatile boolean busy, stay, lily, drop, air;
    private static volatile String line = "";
    private static volatile long hid;               // when the page was last on the screen

    private final Handler main = new Handler(Looper.getMainLooper());
    private static volatile PanelService it;
    private PowerManager.WakeLock awake, reading;
    private PendingIntent alarm;                    // set for the next reading, with the screen off
    private WifiManager.WifiLock wifi;
    private WifiManager.MulticastLock everybody;    // with it Android lets in what is sent to everybody on the Wi-Fi (Tropo Chat)
    private long idleFrom, airAt, napTo;
    private boolean warned;
    private long lit, dark, asleep;                 // when the screen came on and went off; how long the tablet had slept by then, since it was started
    private int fingers;                            // felt by then
    private int dead;                               // ... and not one all the while the screen was on last: so many times over
    private boolean glass;                          // the system itself starts the chip of the touch screen again (Os.glass)
    private String faults = "";                     // ... and what it told of its faults last

    static void start(Context c) {
        Intent i = new Intent(c, PanelService.class);
        on = true;
        if (Build.VERSION.SDK_INT >= 26) c.startForegroundService(i);
        else c.startService(i);
    }

    static boolean on() {
        return on;
    }

    static boolean lily() {
        return lily;
    }

    /** The page has come on the screen, or gone from it */
    static void seen(boolean yes) {
        if (visible && !yes) hid = SystemClock.elapsedRealtime();
        visible = yes;
        PanelService s = it;
        if (s != null) s.main.postDelayed(s.now, yes ? 0 : 3000);
    }

    // --- What Python says (tropotab/panel.py) ---------------------------------------------------------------------------

    /** The panel answers now, at this address, to who shows this pass */
    public static void ready(String at, String with) {
        pass = with;
        address = at;
    }

    public static void doing(String what) {
        doing = what;
    }

    /** What the notification says (the cable, the radio), whether something is under way, whether it is to stay on, whether a
     *  LilyGO radio is what is on the cable, whether a DROP is about or a radio is to be looked for, whether that is there by Bluetooth */
    public static void state(String says, boolean isBusy, boolean toStay, boolean isLily, boolean isDrop, boolean isAir) {
        line = says == null ? "" : says;
        busy = isBusy;
        stay = toStay;
        lily = isLily;
        drop = isDrop;
        boolean came = isAir && !air;
        air = isAir;
        PanelService s = it;
        if (came && s != null) s.main.post(s.now);      // (with the screen off it may be about to sleep again)
    }

    // --- The service ------------------------------------------------------------------------------------------------------

    @Override
    public void onCreate() {
        super.onCreate();
        on = true;
        glass = Os.glass(this);
        address = pass = failed = null;
        doing = "Starting";
        busy = stay = lily = drop = air = false;
        line = "";
        channels();
        startForeground(NOTE, note());
        PowerManager p = (PowerManager) getSystemService(POWER_SERVICE);
        awake = p.newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "tropotab:radio");
        awake.setReferenceCounted(false);
        reading = p.newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "tropotab:kestrel");
        reading.setReferenceCounted(false);
        WifiManager w = (WifiManager) getApplicationContext().getSystemService(WIFI_SERVICE);
        wifi = w == null ? null : w.createWifiLock(WifiManager.WIFI_MODE_FULL, "tropotab:page");
        if (wifi != null) wifi.setReferenceCounted(false);
        everybody = w == null ? null : w.createMulticastLock("tropotab:chat");
        if (everybody != null) everybody.setReferenceCounted(false);
        it = this;
        IntentFilter f = new IntentFilter(UsbManager.ACTION_USB_DEVICE_ATTACHED);
        f.addAction(UsbManager.ACTION_USB_DEVICE_DETACHED);
        f.addAction(Intent.ACTION_BATTERY_CHANGED);
        f.addAction(Usb.ALLOWED);
        f.addAction(WAKE);
        f.addAction(NAPPED);
        f.addAction(Intent.ACTION_SCREEN_OFF);
        f.addAction(Intent.ACTION_SCREEN_ON);
        // (From Android 14 on an app has to say whether other apps may send it these: only Android itself, and this app)
        if (Build.VERSION.SDK_INT >= 33) registerReceiver(news, f, Context.RECEIVER_NOT_EXPORTED);
        else registerReceiver(news, f);
        idleFrom = SystemClock.elapsedRealtime();
        look.run();
        Thread t = new Thread(null, this::python, "panel", 8 << 20);
        t.start();
    }

    private void python() {
        try {
            App.python().getModule("tropotab.panel").callAttr("main");
        } catch (Throwable e) {
            Log.e("TropoTab", "The panel ended", e);
            StringWriter s = new StringWriter();
            if (e instanceof PyException) s.write(String.valueOf(e.getMessage()));
            e.printStackTrace(new PrintWriter(s));
            failed = s.toString();
        }
    }

    @Override
    public int onStartCommand(Intent intent, int flags, int id) {
        if (intent != null && STOP.equals(intent.getAction())) {
            quit(this);
            return START_NOT_STICKY;
        }
        return START_STICKY;
    }

    @Override
    public IBinder onBind(Intent intent) {
        return null;
    }

    /** All of it off: the radio's cable let go, the programs ended, this process too (Python can't be started twice in one) */
    public static void quit(Context c) {
        Context a = c.getApplicationContext();
        on = false;
        MainActivity.closeAll();
        new Thread(() -> {
            Programs.stopAll(a);
            new Handler(Looper.getMainLooper()).post(() -> {
                a.stopService(new Intent(a, PanelService.class));
                new Handler(Looper.getMainLooper()).postDelayed(
                        () -> android.os.Process.killProcess(android.os.Process.myPid()), 400);
            });
        }, "quit").start();
    }

    @Override
    public void onDestroy() {
        on = false;
        it = null;
        main.removeCallbacks(look);
        unregisterReceiver(news);
        sleep();
        awake.release();
        reading.release();
        if (wifi != null) wifi.release();
        if (everybody != null) everybody.release();
        super.onDestroy();
    }

    // --- The cable, the battery ---------------------------------------------------------------------------------------------

    private final BroadcastReceiver news = new BroadcastReceiver() {
        @Override
        public void onReceive(Context c, Intent i) {
            String a = i.getAction();
            if (Intent.ACTION_SCREEN_OFF.equals(a)) dark();
            if (Intent.ACTION_SCREEN_ON.equals(a)) light();
            if (NAPPED.equals(a)) settle();             // (now: in a moment it may sleep again)
            if (WAKE.equals(a)) {
                alarm = null;
                reading.acquire(AWAKE_MS);
            }
            if (UsbManager.ACTION_USB_DEVICE_ATTACHED.equals(a)) Usb.ask(c);
            if (!Intent.ACTION_BATTERY_CHANGED.equals(a)) main.postDelayed(now, 300);
            else battery();
        }
    };

    /** How long the tablet has really slept since it was started, its processor too */
    private static long asleep() {
        return SystemClock.elapsedRealtime() - SystemClock.uptimeMillis();
    }

    private void dark() {
        long now = SystemClock.elapsedRealtime(), most = Settings.System.getInt(getContentResolver(), Settings.System.SCREEN_OFF_TIMEOUT, 30000);
        // (by the power button, that is, and not by itself; and with the page in front)
        dead = lit != 0 && now - lit > 3000 && now - lit < most - 1500 && Grip.felt == fingers && (visible || now - hid < 3000) ? dead + 1 : 0;
        dark = now;
        asleep = asleep();
        if (glass || Usb.any(this) || busy) return;     // (there the system does it; or a cable keeps it awake by itself)
        napTo = now + NAP_MS;
        AlarmManager m = (AlarmManager) getSystemService(ALARM_SERVICE);
        if (m != null) m.setAndAllowWhileIdle(AlarmManager.ELAPSED_REALTIME_WAKEUP, napTo,
                PendingIntent.getBroadcast(this, 3, new Intent(NAPPED).setPackage(getPackageName()), PendingIntent.FLAG_IMMUTABLE));
    }

    private void light() {
        lit = SystemClock.elapsedRealtime();
        napTo = 0;
        fingers = Grip.felt;
        if (dark == 0) return;
        long off = lit - dark, slept = asleep() - asleep;
        if (dead > 0 || off > 60000) Grip.say(this, "Screen on after " + off / 1000 + " s, asleep for " + slept / 1000 + " of them" + (dead > 0 ? ". No finger was felt before that" : ""));
        if (dead > (glass ? 1 : 0) && off < 60000 && slept < 300) MainActivity.deaf();        // (there it has been started again just now: one more chance)
        if (glass) new Thread(this::chip, "glass").start();
    }

    /** Written down where the chip of the touch screen had a fault since the last time, or doesn't start, or no finger had been felt */
    private void chip() {
        String[] is = Os.glassSays();
        if (is[1].equals(faults) && dead == 0 && !is[0].contains("doesn't")) return;
        faults = is[1];
        Grip.say(this, "The touch screen's chip: " + is[0] + (is[1].isEmpty() ? "" : "; faults: " + is[1]));
    }

    private final Runnable now = this::settle;

    private final Runnable look = new Runnable() {
        @Override
        public void run() {
            settle();
            battery();
            main.postDelayed(this, 20000);
        }
    };

    /** Awake as long as there is a cable or something under way; off when there has been neither, and nobody looks, a while */
    private void settle() {
        if (air) airAt = SystemClock.elapsedRealtime();
        boolean cable = Usb.any(this) || airAt != 0 && SystemClock.elapsedRealtime() - airAt < BACK_MS;
        if (Usb.any(this) || busy || cable && SystemClock.elapsedRealtime() >= napTo) awake.acquire(10 * 60000L);
        else awake.release();
        if (wifi != null) {
            if (busy || stay) wifi.acquire();
            else wifi.release();
        }
        if (everybody != null) {        // (off the charger and with the screen off it would only wake the tablet, again and again)
            if (visible || Tablet.charging(this)) everybody.acquire();
            else everybody.release();
        }
        // (what holds the tablet awake lets the bridge read the DROP all the while; else it sleeps in between)
        if (!drop || cable || busy || visible) sleep();
        else if (alarm == null) wake();
        if (cable || busy || stay || visible || drop || address == null || Owner.has(this)) idleFrom = SystemClock.elapsedRealtime();
        else if (SystemClock.elapsedRealtime() - idleFrom > IDLE_MS) {
            quit(this);
            return;
        }
        NotificationManager m = (NotificationManager) getSystemService(NOTIFICATION_SERVICE);
        m.notify(NOTE, note());
    }

    /** With its screen off the tablet sleeps, and the DROP's readings would stop with it: it wakes for the next one. What the
     *  weather will do is told from hours of them (tropotab/foretell.py). A radio that is away is looked for then too */
    private void wake() {
        AlarmManager m = (AlarmManager) getSystemService(ALARM_SERVICE);
        if (m == null) return;
        alarm = PendingIntent.getBroadcast(this, 2, new Intent(WAKE).setPackage(getPackageName()), PendingIntent.FLAG_IMMUTABLE);
        long at = SystemClock.elapsedRealtime() + READING_MS;
        // (from Android 12 on an exact one needs a permission: there it may come some minutes later)
        if (Build.VERSION.SDK_INT >= 31) m.setAndAllowWhileIdle(AlarmManager.ELAPSED_REALTIME_WAKEUP, at, alarm);
        else m.setExactAndAllowWhileIdle(AlarmManager.ELAPSED_REALTIME_WAKEUP, at, alarm);
    }

    private void sleep() {
        if (alarm == null) return;
        AlarmManager m = (AlarmManager) getSystemService(ALARM_SERVICE);
        if (m != null) m.cancel(alarm);
        alarm = null;
    }

    /**
     * The radio's programming cable gets its power from the tablet, and its data line is the radio's PTT too: a cable left on
     * the radio without power can hold the radio on the air. So before the tablet runs flat with it in, it says so, aloud
     */
    private void battery() {
        int p = Tablet.percent(this);
        boolean low = p >= 0 && p <= LOW_PERCENT && !Tablet.charging(this) && Usb.keys(this) && !lily;
        NotificationManager m = (NotificationManager) getSystemService(NOTIFICATION_SERVICE);
        if (low && !warned) {
            m.notify(LOW, builder(WARNINGS).setSmallIcon(R.drawable.ic_note).setColor(Color.rgb(255, 167, 38))
                    .setContentTitle("Unplug the radio's cable")
                    .setContentText("The tablet is at " + p + " %. If it goes flat, the radio could be left transmitting.")
                    .setStyle(new Notification.BigTextStyle().bigText("The tablet is at " + p + " %. If it goes flat with the cable plugged in, "
                            + "the radio could be left transmitting. Unplug the cable from the radio first, or charge the tablet."))
                    .setContentIntent(open()).setAutoCancel(true).build());
            if (Owner.has(this)) lit();
            for (int k = 0; k < 3; k++) main.postDelayed(() -> Sfx.play(this, "warn", Sfx.MUST, 1, false), k * 2500L);
        }
        if (!low && warned) m.cancel(LOW);
        warned = low;
    }

    /** As the tablet's home screen it has no notifications over it: the screen on, where its page says it */
    @SuppressWarnings("deprecation")
    private void lit() {
        PowerManager.WakeLock on = ((PowerManager) getSystemService(POWER_SERVICE)).newWakeLock(
                PowerManager.SCREEN_BRIGHT_WAKE_LOCK | PowerManager.ACQUIRE_CAUSES_WAKEUP, "tropotab:warning");
        on.acquire(30000);
    }

    // --- Its notification ------------------------------------------------------------------------------------------------------

    private void channels() {
        if (Build.VERSION.SDK_INT < 26) return;
        NotificationManager m = (NotificationManager) getSystemService(NOTIFICATION_SERVICE);
        m.createNotificationChannel(new NotificationChannel(RUNNING, "Running", NotificationManager.IMPORTANCE_LOW));
        // (silent: Android's sound for it would go into a radio's sound cable as well as out of the speaker. It has Tropo's own: Sfx)
        NotificationChannel w = new NotificationChannel(WARNINGS, "Warnings", NotificationManager.IMPORTANCE_HIGH);
        w.setSound(null, null);
        m.createNotificationChannel(w);
        m.deleteNotificationChannel("warnings");
    }

    @SuppressWarnings("deprecation")
    private Notification.Builder builder(String channel) {
        if (Build.VERSION.SDK_INT >= 26) return new Notification.Builder(this, channel);
        Notification.Builder b = new Notification.Builder(this);
        return channel.equals(WARNINGS) ? b.setPriority(Notification.PRIORITY_MAX).setDefaults(Notification.DEFAULT_LIGHTS | Notification.DEFAULT_VIBRATE)
                : b.setPriority(Notification.PRIORITY_LOW);
    }

    private PendingIntent open() {
        return PendingIntent.getActivity(this, 0, new Intent(this, MainActivity.class), PendingIntent.FLAG_IMMUTABLE);
    }

    private Notification note() {
        PendingIntent stop = PendingIntent.getService(this, 1, new Intent(this, PanelService.class).setAction(STOP),
                PendingIntent.FLAG_IMMUTABLE);
        String says = line.isEmpty() ? (address == null ? "Starting" : "Running") : line;
        return builder(RUNNING).setSmallIcon(R.drawable.ic_note).setColor(Color.rgb(102, 187, 106)).setContentTitle("Tropo Tab")
                .setContentText(says).setContentIntent(open()).setOngoing(true).setShowWhen(false)
                .addAction(new Notification.Action.Builder(null, "Stop", stop).build()).build();
    }
}
