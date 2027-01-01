package org.rockbox;

import java.io.File;
import java.io.FileOutputStream;

/** Exercise the non-forced service path, including loss between the two
 * directory renames. All folders are disposable host fixtures. */
public final class Y2StoreReplay implements Y2PlaylistStore.Observer {
    private final File dir, export, live, stamp;
    private final Y2CardState state;
    private int rebuilds;
    private boolean eject;

    private Y2StoreReplay(File root) {
        dir = root;
        state = new Y2CardState(dir);
        export = new File(root, "export.pdb");
        stamp = new File(root, "playlists.stamp");
        live = new File(root, "Rekordbox Playlists") {
            @Override public boolean renameTo(File destination) {
                boolean ok = super.renameTo(destination);
                if (ok && eject) state.lose(Y2CardState.CARD, false);
                return ok;
            }
        };
    }

    public void rebuilding() { ++rebuilds; }
    public void playlistWritten(int done, int total) {}

    private void sync(String owner, boolean expected, int count) {
        state.observe(Y2CardState.Mount.MOUNTED);
        Y2PlaylistStore store = new Y2PlaylistStore(export, live, stamp, owner,
                                                    state, state.generation());
        if (store.sync(this, false, false) != expected || rebuilds != count)
            throw new AssertionError(owner + " rebuilds=" + rebuilds + " " + Y2PlaylistStore.lastError);
    }

    private void run() throws Exception {
        sync("A", true, 1);
        sync("A", true, 1);
        eject = true;
        sync("B", false, 2);
        if (!new File(live, "Top Hits.m3u8").isFile()) throw new AssertionError("lost A");
        eject = false;
        sync("A", true, 2); // rollback preserved A's stamp and manifest
        sync("B", true, 3); // identical export but a different owner
        sync(null, true, 4);
        sync(null, true, 5);
        if (!export.renameTo(new File(dir, "backup.pdb"))) throw new AssertionError();
        sync("C", false, 5);
        new FileOutputStream(export).close();
        sync("C", false, 6);
        sync("C", false, 6); // suppressing a retry must not enable the mirror
    }

    public static void main(String[] args) throws Exception {
        new Y2StoreReplay(new File(args[0])).run();
    }
}
