# Hold: a software hold switch for the Y2

Short design (a small change), agreed with Ben on 2026-11-29.

## Why

The old iPods had a hold switch so the click wheel couldn't be pressed by
accident in a pocket or bag. The Y2 has no such switch. Hold gives it one,
in software: a long Back press locks the click wheel buttons, and the same
press unlocks them.

It is for listening with the Y2 itself. At a deck it doesn't matter:
Rockbox isn't running in disk mode.

## Goals

- Hold Back (the Y2's Back/Menu button) for 4 seconds to turn hold on;
  the same to turn it off.
- From 1 second into the press, a countdown ring over the current screen
  shows the time left. Letting go while the ring shows cancels: nothing
  happens.
- When the ring completes, hold toggles, the Y2 buzzes once, and
  "HOLD ON" or "HOLD OFF" shows briefly.
- While hold is on, the click wheel buttons do nothing but show
  "HOLD ACTIVE / Hold Back to turn off" for about 1.5 seconds. Another
  press while it shows keeps it up.
- Blocked: the wheel, Centre, Play/Pause, Previous/Next, and Back's
  ordinary presses.
- A lock icon in the MacClassic-Dark status bar while hold is on.

## Non-goals

- The volume keys are not blocked (Ben).
- The Power button is not blocked; Android owns it.
- Hold is not remembered: it is off whenever the Rockbox app starts,
  including after a reboot and after disk mode.

## Anti-goals

- Back must still work as today for short presses. (In lists it now acts on
  release rather than on press: the length of a tap, about a tenth of a
  second.)
- A press made under hold must never reach Rockbox, not even as idle
  activity (so pocket presses can't keep the Y2 from auto-powering off).
- A hold started by mistake must be escapable without side effects.

## Approaches

1. **Android layer (picked).** All button presses pass through
   `RockboxFramebuffer` before Rockbox. Hold lives there: blocked presses
   are dropped, and the ring, message and buzz are an Android view over
   the Rockbox surface, so no Rockbox screen needs redrawing.
2. **Inside Rockbox (C).** Hold in the Y2 button driver, ring and message
   drawn by Rockbox. A live overlay on any screen, and restoring that
   screen afterwards, means touching every screen's drawing loop. More
   code and riskier for the same result.
3. **Rockbox's built-in key lock.** Works only in Now Playing, toggled by
   a key combination, no countdown. Too much would have to change.

Ben picked 1.

## How it works

Back timing, measured from the press, all handled in Java:

| Let go at       | What Rockbox gets                                    |
|-----------------|------------------------------------------------------|
| under 0.3 s     | a normal Back press (as today)                       |
| 0.3 s to 1 s    | a long press, delivered on release: main menu in Now Playing; in lists, up one level, as today's Back hold does |
| 1 s to 4 s      | nothing (the ring was showing: cancel)               |
| held to 4 s     | nothing; hold toggles at the 4 s mark                |

0.3 s is Rockbox's first repeat (button.c's REPEAT_START), today's
long-press point. Back is therefore never passed to Rockbox while still
down. The one change to the meaning of a Back hold is that the menu opens
on release, not while held (Ben chose this).

While hold is on, a Back press shorter than 4 s does nothing but show the
message; only the full 4 s hold (with the ring) turns hold off.

Rockbox needs:

- a way to receive a Back long press as a single event from Java, mapped
  everywhere today's `BUTTON_MENU|BUTTON_REPEAT` is;
- a JNI setter for the hold state, so the skin hold tag (`%mh`) reports
  it, without engaging Rockbox's own soft lock.

## Look

In the style of the disk mode and playlist sync screens: white monospace
on black.

```
┌──────────────────────┐
│   (screen behind,    │
│      dimmed)         │
│        ╭───╮         │
│       ◜  2  ◝        │   ring filling over 3 s,
│        ╰───╯         │   whole seconds left in the middle
│     HOLD TO LOCK     │   ("HOLD TO UNLOCK" when on)
└──────────────────────┘
```

The message is the same box without the ring: "HOLD ACTIVE" and, smaller,
"Hold Back to turn off".

## My calls (Ben to check)

- The message says "Back", not "Menu".
- Buzz: one short pulse through the existing vibration path, at the
  toggle only.
- The lock icon: MacClassic-Dark already has a padlock slot (`hold.bmp`,
  `%?mh`) on Now Playing; making `%mh` report hold is enough. The lists
  have no status bar in this theme, so it shows on Now Playing only.

## Left to the builder

- The exact JNI/keymap mechanism for the long press.
- Where the hold logic lives (a small plain-Java class, testable like
  `Y2PlaylistStore`, is preferred over growing `RockboxFramebuffer`).
- **Must check:** the path keys take while the screen is off, and gate it
  too. Hold matters most in a pocket, with the screen dark. The ring and
  message can't show then; the block and the buzz must still work.
- Centre's existing long-press handling in `RockboxFramebuffer` must be
  skipped under hold.
