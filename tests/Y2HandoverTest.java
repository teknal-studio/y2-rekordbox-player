package org.rockbox;

import android.os.Handler;

class Y2CardMonitor {
    static boolean busy = true, suspended;
    static void suspend() { suspended = true; }
    static boolean draining() { return busy; }
}

class RockboxFramebuffer {
    static int stops;
    static void nativeButtonHandler(int key, boolean down) {
        assert Y2CardMonitor.suspended && !Y2CardMonitor.busy;
        if (down) ++stops;
    }
}

public class Y2HandoverTest {
    private static int shares;
    public static void main(String[] args) {
        Y2StartGate.SHARED.prepare();
        assert Y2StartGate.SHARED.claimStart();
        Y2RockboxHandover.exitThen(new Runnable() {
            public void run() { ++shares; }
        });
        for (int i = 0; i < 50; ++i) Handler.tick();
        assert shares == 0 && RockboxFramebuffer.stops == 0;
        Y2CardMonitor.busy = false;
        Handler.tick();
        assert RockboxFramebuffer.stops == 1 && shares == 0;
        Y2StartGate.SHARED.exited();
        Y2RockboxHandover.rockboxExited();
        assert shares == 1 && Handler.next == null;
    }
}
