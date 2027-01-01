package org.rockbox;

import java.io.File;

/** Exercise the same transitions and private records as the service. */
public final class Y2CardReplay {
    public static void main(String[] args) throws Exception {
        File dir = new File(args[0]);
        Y2CardState state = new Y2CardState(dir);
        long token = 0;
        for (int i = 1; i < args.length; ++i) {
            String event = args[i];
            if (event.equals("restart")) state = new Y2CardState(dir);
            else if (event.equals("mount")) state.observe(Y2CardState.Mount.MOUNTED);
            else if (event.equals("capture")) token = state.generation();
            else if (event.equals("publish")) System.out.println(state.isCurrent(token));
            else if (event.equals("clean")) state.databaseClean();
            else if (event.equals("root")) state.rootReached();
            else if (event.equals("cid")) System.out.println(Y2CardState.cardId(dir));
            else if (event.startsWith("prepare:")) {
                String id = event.substring(8);
                state.prepare(id.equals("?") ? null : id);
                System.out.println(state.reset + "/" + state.returnToRoot);
            } else if (event.equals("checking") || event.equals("pending")) {
                state.observe(event.equals("checking") ? Y2CardState.Mount.CHECKING
                                                       : Y2CardState.Mount.PENDING);
                state.prepare(null);
                System.out.println(state.reset);
            } else {
                boolean changed = state.lose(event.equals("internal") ? "/storage/sdcard0"
                          : Y2CardState.CARD, event.equals("usb"));
                if (changed) state.recordLoss();
                System.out.println(changed);
            }
        }
    }
}
