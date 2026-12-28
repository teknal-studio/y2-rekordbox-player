package org.rockbox;

public class Y2CardTest {
    public static void main(String[] events) {
        Y2CardState state = new Y2CardState();
        boolean available = false, busy = false, started = false, visible = false;
        long reopen = 0;
        for (String event : events) {
            if (event.equals("mount")) available = true;
            else if (event.equals("absent")) available = false;
            else if (event.equals("start")) started = true;
            else if (event.equals("busy")) busy = true;
            else if (event.equals("free")) busy = false;
            else if (event.equals("back")) state.hide();
            else {
                if (event.equals("reopen")) ++reopen;
                int phase = event.equals("failed") ? 6 : event.equals("index") ? 4 :
                        event.equals("ready") || event.equals("late") ? 5 : 3;
                long gen = event.equals("late") ? 1 : state.generation;
                int tracks = event.equals("tracks") || phase == 4 ? 1247 : 0;
                state.progress(new long[]{gen, gen, phase, tracks, phase == 4 ? 3 : 0, 10, reopen});
                if (event.equals("tracks")) {
                    System.out.println(state.tracks);
                } else if (phase == 4) {
                    System.out.println(state.step + "/" + state.maximum);
                }
            }
            if (state.change(available && started && !busy))
                System.out.println(state.generation + (state.mounted ? "+" : "-"));
            if (visible != state.visible) {
                visible = state.visible;
                System.out.println(visible ? "show" : "hide");
            }
        }
    }
}
