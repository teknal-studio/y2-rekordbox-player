package org.rockbox;

import java.io.File;
import java.nio.file.Files;
import java.security.Permission;
import java.util.concurrent.BlockingQueue;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.LinkedBlockingQueue;
import java.util.concurrent.TimeUnit;

/** Android substitutes for the production receiver, handover and worker.
 * Each run uses a disposable app directory and a read-only card. */
public class Y2CardServiceReplay {
    static final String CARD = Y2CardState.CARD;
    static final String HOME = "/storage/sdcard0";
    static final String A = "11111111111111111111111111111111";
    static final String B = "22222222222222222222222222222222";
    static final Context ctx = new Context();
    static final CountDownLatch blocked = new CountDownLatch(1), release = new CountDownLatch(1);
    static boolean shared;

    private static void completeSync() throws Exception {
        int starts = ctx.starts;
        while (Y2PlaylistSync.holdsStart()) Handler.next();
        assert ctx.starts == starts + 1;
    }

    private static File seedCard() throws Exception {
        File card = new File("mmc/mmc1/mmc1:0001");
        assert card.mkdirs();
        Files.write(new File(card, "type").toPath(), "SD".getBytes("US-ASCII"));
        File cid = new File(card, "cid");
        Files.write(cid.toPath(), A.getBytes("US-ASCII"));
        Files.write(new File("database.owner").toPath(), A.getBytes("US-ASCII"));
        return cid;
    }

    private static void usbReturn(String mode) throws Exception {
        File cid = seedCard();
        File owner = new File("database.owner");
        File loss = new File("card.removed");
        Y2PlaylistSync.start(ctx);
        completeSync();
        Y2CardState state = Y2PlaylistSync.card();
        long mounted = state.generation();
        assert state.preparedMount() && state.catalog && !state.reset;
        assert !Y2StartGate.SHARED.processUsed();

        Y2DiskMode.sharing = true;
        Environment.home = Environment.status = Environment.MEDIA_SHARED;
        ctx.event(Intent.ACTION_MEDIA_SHARED, HOME);
        ctx.event(Intent.ACTION_MEDIA_SHARED, CARD);
        // Disk mode sees the cable disconnect first, before either volume returns.
        Y2DiskMode.sharing = false;
        ctx.event("android.intent.action.UMS_DISCONNECTED", null);
        long shared = state.generation();
        Environment.status = Environment.MEDIA_UNMOUNTED;
        ctx.event(Intent.ACTION_MEDIA_UNMOUNTED, CARD);
        assert state.generation() == shared && !loss.exists() : "USB unmount recorded as loss";
        assert !state.isCurrent(mounted) && !state.catalog;
        assert ctx.starts == 1 && RockboxService.stops == 0;

        boolean absent = mode.equals("return-absent");
        boolean swap = mode.equals("return-swap");
        if (absent) {
            // The remount check alone has to notice the missing card.
            Environment.status = Environment.MEDIA_REMOVED;
        } else {
            Environment.status = Environment.MEDIA_CHECKING;
            ctx.event(Intent.ACTION_MEDIA_CHECKING, CARD);
            if (swap) Files.write(cid.toPath(), B.getBytes("US-ASCII"));
            Environment.status = Environment.MEDIA_MOUNTED;
            ctx.event(Intent.ACTION_MEDIA_MOUNTED, CARD);
        }
        assert ctx.starts == 1 && !loss.exists() && owner.exists();
        Environment.home = Environment.MEDIA_MOUNTED;
        ctx.event(Intent.ACTION_MEDIA_MOUNTED, HOME);
        completeSync();
        assert state.preparedMount() == !absent && state.catalog == !absent;
        assert state.reset == (absent || swap) && state.returnToRoot == (absent || swap);
        assert loss.exists() == absent && owner.exists() == !absent;
        if (!absent) assert A.equals(new String(Files.readAllBytes(owner.toPath()), "US-ASCII"));
        System.out.println(mode + " " + state.preparedMount() + " " + state.reset
                + " " + state.returnToRoot);
    }

    private static void pendingMount(String mode) throws Exception {
        File cid = seedCard();
        File owner = new File("database.owner");
        File loss = new File("card.removed");
        boolean recorded = mode.equals("pending-recorded");
        if (recorded) assert loss.createNewFile();

        if (mode.equals("pending-usb")) {
            Y2PlaylistSync.start(ctx);
            completeSync();
            assert Y2PlaylistSync.card().mounted() && !Y2PlaylistSync.card().reset;
            Y2DiskMode.sharing = true;
            ctx.event(Intent.ACTION_MEDIA_SHARED, CARD);
            Environment.status = Environment.MEDIA_UNMOUNTED;
            Y2DiskMode.sharing = false;
            ctx.event("android.intent.action.UMS_DISCONNECTED", null);
        } else {
            Environment.status = Environment.MEDIA_UNMOUNTED;
            Y2PlaylistSync.start(ctx);
        }
        completeSync();
        Y2CardState state = Y2PlaylistSync.card();
        assert !state.mounted() && !state.catalog;
        assert state.reset == recorded && state.returnToRoot == recorded : mode;
        if (recorded) return;
        // Repeating the startup sample or broadcasting that same state isn't a loss.
        ctx.event(Intent.ACTION_MEDIA_MOUNTED, "/storage/sdcard0");
        ctx.event(Intent.ACTION_MEDIA_UNMOUNTED, CARD);
        assert !Y2PlaylistSync.holdsStart() && !loss.exists() : "repeated startup unmount";
        if (mode.equals("pending-idle")) return;

        boolean active = mode.equals("pending-active");
        if (active) {
            Y2StartGate.SHARED.prepare();
            assert Y2StartGate.SHARED.claimStart();
            Y2BootProgress.SHARED.ready = false;
        }
        boolean swap = mode.equals("pending-swap");
        boolean eject = mode.equals("pending-eject");
        if (!swap && !eject) {
            Environment.status = Environment.MEDIA_CHECKING;
            ctx.event(Intent.ACTION_MEDIA_CHECKING, CARD);
            assert !state.mounted() && !state.catalog && !state.reset && !state.returnToRoot;
            assert !Y2PlaylistSync.holdsStart();
        }
        if (eject || mode.equals("pending-unmount") || mode.equals("pending-poll")) {
            Environment.status = Environment.MEDIA_UNMOUNTED;
            if (mode.equals("pending-poll"))
                ctx.event(Intent.ACTION_MEDIA_MOUNTED, "/storage/sdcard0");
            else ctx.event(eject ? Intent.ACTION_MEDIA_EJECT : Intent.ACTION_MEDIA_UNMOUNTED, CARD);
            completeSync();
            assert loss.exists() && !owner.exists() && state.reset && state.returnToRoot;
            return;
        }
        if (swap) Files.write(cid.toPath(), B.getBytes("US-ASCII"));
        Environment.status = Environment.MEDIA_MOUNTED;
        ctx.event(Intent.ACTION_MEDIA_MOUNTED, CARD);
        if (active) {
            // A no-card process has started. The mount requires a fresh process,
            // even when Android is still waiting for native input to be ready.
            assert Handler.timeout != null && RockboxService.stops == 0;
            // A late initCard after claimStart must not adopt the new mount.
            assert state.mounted() && !state.preparedMount() : "unverified mount reached native startup";
            Handler.timeout.run();
            assert Process.killed && !loss.exists();
            Y2CardState restarted = new Y2CardState(ctx.getFilesDir());
            restarted.observe(Y2CardState.Mount.MOUNTED);
            restarted.prepare(Y2CardState.cardId(new File("mmc")));
            assert !restarted.reset && !restarted.returnToRoot;
            return;
        }
        completeSync();
        assert state.preparedMount() && state.catalog && !state.sessionOnly();
        assert state.reset == swap && state.returnToRoot == swap;
        assert !loss.exists() && A.equals(new String(Files.readAllBytes(owner.toPath()), "US-ASCII"));
        if (!swap) {
            ctx.event(Intent.ACTION_MEDIA_UNMOUNTED, CARD);
            completeSync();
            assert loss.exists() && !owner.exists() && state.reset && state.returnToRoot;
        }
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
                if (!mode.startsWith("worker") || !file.equals("mmc")) return;
                blocked.countDown();
                try { assert release.await(15, TimeUnit.SECONDS); }
                catch (InterruptedException e) { throw new AssertionError(e); }
            }
            public void checkWrite(String file) { assert !file.startsWith(CARD) : file; }
            public void checkDelete(String file) { checkWrite(file); }
        });
        if (mode.startsWith("return-")) {
            usbReturn(mode);
            return;
        }
        if (mode.startsWith("pending-")) {
            pendingMount(mode);
            return;
        }
        if (mode.startsWith("check")) {
            Y2CardState previous = new Y2CardState(ctx.getFilesDir());
            previous.observe(Y2CardState.Mount.MOUNTED);
            previous.prepare("A");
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
            next.prepare("A");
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
        assert state.isCurrent(first);
        ctx.event(Intent.ACTION_MEDIA_SHARED, CARD);
        assert !state.isCurrent(first) && !new File("card.removed").exists();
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
    final java.util.Set<String> actions = new java.util.HashSet<String>();
    int starts;
    File getFilesDir() { return new File("."); }
    void registerReceiver(BroadcastReceiver r, IntentFilter f) {
        receiver = r;
        actions.addAll(f.actions);
    }
    void sendBroadcast(Intent i) {
        assert i.action.equals(Y2PlaylistSync.ACTION_RETRY_START);
        ++starts;
    }
    void event(String action, String path) {
        if (actions.contains(action)) receiver.onReceive(this, new Intent(action, path));
    }
}
abstract class BroadcastReceiver { public abstract void onReceive(Context c, Intent i); }
class Intent {
    static final String ACTION_MEDIA_EJECT = "eject", ACTION_MEDIA_MOUNTED = "mounted",
        ACTION_MEDIA_REMOVED = "removed", ACTION_MEDIA_BAD_REMOVAL = "bad",
        ACTION_MEDIA_UNMOUNTED = "unmounted", ACTION_MEDIA_SHARED = "shared",
        ACTION_MEDIA_CHECKING = "checking";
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
    final java.util.Set<String> actions = new java.util.HashSet<String>();
    IntentFilter(String first) { addAction(first); }
    void addAction(String a) { actions.add(a); }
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
        MEDIA_CHECKING = "checking", MEDIA_SHARED = "shared", MEDIA_UNMOUNTED = "unmounted",
        MEDIA_REMOVED = "removed";
    static int queries;
    static String home = MEDIA_MOUNTED;
    static String getExternalStorageState() { queries++; return home; }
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
