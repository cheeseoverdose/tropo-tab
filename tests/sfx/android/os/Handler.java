package android.os;

import java.util.concurrent.LinkedBlockingQueue;

public class Handler {
    private final Looper l;

    public Handler(Looper l) {
        this.l = l;
    }

    public boolean post(Runnable r) {
        return l.all.add(r);
    }

    static Looper run(String name) {
        Looper l = new Looper();
        Thread t = new Thread(() -> {
            try {
                while (true) l.all.take().run();
            } catch (InterruptedException e) {
                // over
            }
        }, name);
        t.setDaemon(true);
        t.start();
        return l;
    }

    public static class Queue extends LinkedBlockingQueue<Runnable> {
        private static final long serialVersionUID = 1;
    }
}
