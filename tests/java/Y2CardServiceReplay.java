package org.rockbox;

import java.io.File;
import java.security.Permission;
import java.util.concurrent.BlockingQueue;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.LinkedBlockingQueue;
import java.util.concurrent.TimeUnit;

/** Android substitutes for the production receiver, handover and worker.
 * Each run uses a disposable app directory and a read-only card. */
public class Y2CardServiceReplay {
    static final String CARD = Y2CardState.CARD;
    static final Context ctx = new Context();
    static final CountDownLatch blocked = new CountDownLatch(1), release = new CountDownLatch(1);
    static boolean shared;

    private static void completeSync() throws Exception {
        int starts = ctx.starts;
        while (Y2PlaylistSync.holdsStart()) Handler.next();
        assert ctx.starts == starts + 1;
    }

    private static void stalledStartup(String mode) throws Exception {
        boolean worker = mode.startsWith("worker");
        boolean usb = mode.startsWith("usb");
        boolean waitingForInput = mode.endsWith("input");
        if (worker) {
            assert blocked.await(10, TimeUnit.SECONDS);
        } else {
            completeSync();
            Y2StartGate.SHARED.prepare();
            if (waitingForInput) {
                Y2BootProgress.SHARED.ready = false;
                assert Y2StartGate.SHARED.claimStart();
            }
        }
        if (usb) {
            Y2RockboxHandover.exitThen(new Runnable() {
                public void run() { shared = true; }
            });
        }
        Environment.queries = 0;
        ctx.event(Intent.ACTION_MEDIA_EJECT, CARD);
        assert RockboxService.stops == (worker ? 0 : 1);
        assert RockboxFramebuffer.buttons == 0;
        if (usb) {
            Handler.next(); // loss was recorded, USB still owns the handover
            assert Handler.timeout == null && !shared && !Process.killed;
            if (waitingForInput) {
                Y2RockboxHandover.inputAvailable();
                Handler.next();
                assert !shared && RockboxFramebuffer.buttons == 2;
                Y2RockboxHandover.rockboxExited();
            } else {
                assert !Y2StartGate.SHARED.claimStart();
                Y2RockboxHandover.startCancelled();
            }
            Handler.next();
            assert shared && !Process.killed;
            return;
        }
        assert Handler.timeout != null;
        if (mode.endsWith("first")) {
            Handler.timeout.run();
            assert !Process.killed;
            Handler.next(); // recording completed after the deadline
        } else {
            Handler.next();
            assert !Process.killed;
            Handler.timeout.run();
        }
        assert Process.killed && new File("card.removed").exists();
        assert ctx.starts == (worker ? 0 : 1);
    }

    public static void main(String[] args) throws Exception {
        final String mode = args[0];
        // Fail on attempts, even when the read-only mount rejects the write.
        System.setSecurityManager(new SecurityManager() {
            public void checkPermission(Permission p) {}
            public void checkRead(String file) {
                if (!mode.startsWith("worker") || !file.equals("/sys/class/mmc_host")) return;
                blocked.countDown();
                try { assert release.await(15, TimeUnit.SECONDS); }
                catch (InterruptedException e) { throw new AssertionError(e); }
            }
            public void checkWrite(String file) { assert !file.startsWith(CARD) : file; }
            public void checkDelete(String file) { checkWrite(file); }
        });
        if (mode.startsWith("check")) {
            Y2CardState previous = new Y2CardState(ctx.getFilesDir());
            previous.observe(Y2CardState.Mount.MOUNTED);
            previous.prepare("A", false);
            previous.databaseClean();
            Environment.status = Environment.MEDIA_CHECKING;
            Y2PlaylistSync.start(ctx);
            completeSync();
            Y2CardState state = Y2PlaylistSync.card();
            assert !state.mounted() && !state.reset && !state.returnToRoot;
            boolean removed = !mode.equals("check");
            if (removed) {
                ctx.event(mode.equals("check-bad") ? Intent.ACTION_MEDIA_BAD_REMOVAL
                        : Intent.ACTION_MEDIA_REMOVED, CARD);
                assert Y2PlaylistSync.holdsStart() : "lost removal while checking";
                long token = state.generation();
                ctx.event(Intent.ACTION_MEDIA_REMOVED, CARD);
                assert state.generation() == token;
                completeSync();
            }
            // Restart with the same card. Normal checking preserves resume.
            Y2CardState next = new Y2CardState(ctx.getFilesDir());
            next.observe(Y2CardState.Mount.MOUNTED);
            next.prepare("A", false);
            assert next.reset == removed && next.returnToRoot == removed;
            return;
        }
        Y2PlaylistSync.start(ctx);
        if (!mode.equals("running")) {
            try { stalledStartup(mode); }
            finally { release.countDown(); }
            return;
        }
        completeSync();
        Y2CardState state = Y2PlaylistSync.card();
        assert state.catalog && state.mounted();
        long first = state.generation();
        ctx.event(Intent.ACTION_MEDIA_REMOVED, "/storage/sdcard0");
        assert state.isCurrent(first);

        // USB can take and release storage before the first native start.
        Y2DiskMode.sharing = true;
        ctx.event(Intent.ACTION_MEDIA_EJECT, CARD);
        ctx.event(Intent.ACTION_MEDIA_SHARED, CARD);
        assert state.isCurrent(first) && !new File("card.removed").exists();
        Y2DiskMode.sharing = false;
        ctx.event("android.intent.action.UMS_DISCONNECTED", null);
        completeSync();
        assert !state.isCurrent(first) && state.catalog;

        Y2StartGate.SHARED.prepare();
        assert Y2StartGate.SHARED.claimStart();
        Environment.queries = 0;
        ctx.event(Intent.ACTION_MEDIA_EJECT, CARD);
        ctx.event(Intent.ACTION_MEDIA_UNMOUNTED, CARD);
        ctx.event(Intent.ACTION_MEDIA_BAD_REMOVAL, CARD);
        ctx.event(Intent.ACTION_MEDIA_REMOVED, CARD);
        assert RockboxService.stops == 1 && Environment.queries == 0;
        assert !state.mounted() && !state.catalog;
        assert Y2PlaylistSync.holdsStart();
        // A quick replacement cannot publish in an outgoing native process.
        ctx.event(Intent.ACTION_MEDIA_MOUNTED, CARD);
        assert Handler.timeout != null && !state.mounted();
        Handler.timeout.run();
        while (!Process.killed) Handler.next();
        assert new File("card.removed").exists() && ctx.starts == 2;
        assert RockboxFramebuffer.buttons == 2;
    }
}

class Context {
    BroadcastReceiver receiver;
    int starts;
    File getFilesDir() { return new File("."); }
    void registerReceiver(BroadcastReceiver r, IntentFilter f) { receiver = r; }
    void sendBroadcast(Intent i) {
        assert i.action.equals(Y2PlaylistSync.ACTION_RETRY_START);
        ++starts;
    }
    void event(String action, String path) { receiver.onReceive(this, new Intent(action, path)); }
}
abstract class BroadcastReceiver { public abstract void onReceive(Context c, Intent i); }
class Intent {
    static final String ACTION_MEDIA_EJECT = "eject", ACTION_MEDIA_MOUNTED = "mounted",
        ACTION_MEDIA_REMOVED = "removed", ACTION_MEDIA_BAD_REMOVAL = "bad",
        ACTION_MEDIA_UNMOUNTED = "unmounted", ACTION_MEDIA_SHARED = "shared";
    final String action;
    final File path;
    Intent(String action) { this(action, null); }
    Intent(String action, String path) {
        this.action = action;
        this.path = path == null ? null : new File(path);
    }
    String getAction() { return action; }
    File getData() { return path; }
}
class IntentFilter {
    IntentFilter(String first) {}
    void addAction(String a) {}
    void addDataScheme(String s) {}
}
class Handler {
    static BlockingQueue<Runnable> tasks = new LinkedBlockingQueue<Runnable>();
    static Runnable timeout;
    Handler(Looper l) {}
    void post(Runnable r) { tasks.add(r); }
    void postDelayed(Runnable r, long delay) { assert delay == 2000; timeout = r; }
    void removeCallbacks(Runnable r) { if (r == timeout) timeout = null; }
    static void next() throws Exception {
        Runnable r = tasks.poll(30, TimeUnit.SECONDS);
        assert r != null : "startup stalled";
        r.run();
    }
}
class Looper { static Looper getMainLooper() { return null; } }
class Environment {
    static final String MEDIA_MOUNTED = "mounted", MEDIA_MOUNTED_READ_ONLY = "mounted_ro",
        MEDIA_CHECKING = "checking", MEDIA_SHARED = "shared";
    static int queries;
    static String getExternalStorageState() { queries++; return MEDIA_MOUNTED; }
    static String status = MEDIA_MOUNTED_READ_ONLY;
    static String getStorageState(File f) { queries++; return status; }
}
class Process {
    static boolean killed;
    static int myPid() { return 1; }
    static void killProcess(int id) { assert !killed; killed = true; }
}
class Log {
    static void d(String tag, String line) {}
    static void w(String tag, String line) {}
    static void e(String tag, String line, Throwable t) { throw new AssertionError(t); }
}
class Y2DiskMode {
    static boolean sharing;
    static boolean sharing() { return sharing; }
    static boolean holdsStart() { return sharing; }
    static void retryShare() {}
}
class Y2PlaylistSyncActivity {
    static void show(Context ctx) {}
    static void hide() {}
    static void progress(int i, int n) {}
    static void failed() { throw new AssertionError(Y2PlaylistStore.lastError); }
}
class RockboxService {
    static int stops;
    static void stopForCardLoss() { assert Environment.queries == 0; ++stops; }
}
class RockboxFramebuffer {
    static int buttons;
    static void nativeButtonHandler(int code, boolean down) {
        assert RockboxService.stops == 1;
        ++buttons;
    }
}
class Y2BootProgress {
    static final Y2BootProgress SHARED = new Y2BootProgress();
    boolean ready = true;
    boolean inputReady() { return ready; }
}
