package org.rockbox;

/** Replay startup events without Android or a wall clock. */
public final class Y2BootReplay {
    public static void main(String[] args) {
        Y2BootProgress boot = new Y2BootProgress();
        long surface = 0, token = 0;
        int ticks = 0;
        final int[] changes = {0};
        Runnable view = new Runnable() {
            public void run() { ++changes[0]; }
        };
        for (String arg : args) {
            String[] a = arg.split(":");
            if ("done".equals(arg)) boot.complete();
            else if ("fail".equals(arg)) boot.fail();
            else if ("cancel".equals(arg)) boot.cancel();
            else if ("event".equals(a[0]))
                boot.nativeEvent(Integer.parseInt(a[1]), a.length > 2 ? Integer.parseInt(a[2]) : 0,
                                 a.length > 3 ? Integer.parseInt(a[3]) : 0);
            else if ("unavailable".equals(arg)) boot.unavailable();
            else if ("input".equals(arg)) System.out.println(boot.snapshot().inputReady);
            else if ("surface".equals(arg)) surface = boot.attachSurface();
            else if ("detach".equals(arg)) boot.detachSurface(surface);
            else if ("capture".equals(arg)) token = boot.frameToken(surface);
            else if ("finish".equals(arg)) boot.framePosted(token);
            else if ("prompt".equals(arg)) boot.promptDrawn();
            else if ("bind".equals(arg)) boot.subscribe(view);
            else if ("unbind".equals(arg)) boot.unsubscribe(view);
            else if ("notifications".equals(arg)) System.out.println(changes[0]);
            else if ("tick".equals(arg)) System.out.println(Y2BootProgress.dots(ticks++));
            else if ("post".equals(arg)) boot.framePosted(boot.frameToken(surface));
            else if ("count".equals(a[0]))
                boot.count(Integer.parseInt(a[1]), Integer.parseInt(a[2]));
            else if ("show".equals(arg)) {
                Y2BootProgress.Snapshot s = boot.snapshot();
                System.out.println(s.visible ? s.older + "|" + s.newer + "|" + s.task
                        + "|" + s.count + "|" + s.warning : "hidden");
            } else boot.begin(Y2BootProgress.Stage.valueOf(arg));
        }
    }
}
