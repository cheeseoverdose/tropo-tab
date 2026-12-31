package android.os;

public class HandlerThread {
    private final String name;
    private Looper l;

    public HandlerThread(String name) {
        this.name = name;
    }

    public void start() {
        l = Handler.run(name);
    }

    public Looper getLooper() {
        return l;
    }
}
