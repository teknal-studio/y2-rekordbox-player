/* Host test for the Y2 hold's native side (button-innioasis-y1.c): a whole
 * Back press reaches Rockbox as the events a physical press makes, and the
 * hold flag is kept for the theme and repaints it.
 *
 * test_y2_hold_native.py copies the block between the "Y2 hold" markers
 * into hold.inc and builds it here, with JNI and the queue stubbed.
 */
#include <stdbool.h>
#include <stdio.h>

#define JNIEXPORT
#define JNICALL
typedef void JNIEnv;
typedef void *jclass;
typedef bool jboolean;

#define BUTTON_MENU   0x00000020
#define BUTTON_REL    0x02000000
#define BUTTON_REPEAT 0x04000000
#define BUTTON_REDRAW 0x20000000

static unsigned posted[16];
static int nposted, ready_waits, poweroff_resets;

static void button_queue_post(long id, long data) { (void)data; posted[nposted++] = (unsigned)id; }
static bool ready = true;
bool is_rockbox_ready(void) { return ready; }
static void wait_rockbox_ready(void) { ready_waits++; }
static void reset_poweroff_timer(void) { poweroff_resets++; }

#include "hold.inc"

static int failures;
#define CHECK(cond, what) do { if (cond) printf("ok   %s\n", what); \
    else { failures++; printf("FAIL %s\n", what); } } while (0)

int main(void)
{
    nposted = 0;
    Java_org_rockbox_RockboxFramebuffer_nativeBackPress(NULL, NULL, false);
    CHECK(nposted == 2 && posted[0] == BUTTON_MENU
          && posted[1] == (BUTTON_MENU | BUTTON_REL),
          "a short Back press posts a press then a release");

    nposted = 0;
    Java_org_rockbox_RockboxFramebuffer_nativeBackPress(NULL, NULL, true);
    CHECK(nposted == 3 && posted[0] == BUTTON_MENU
          && posted[1] == (BUTTON_MENU | BUTTON_REPEAT)
          && posted[2] == (BUTTON_MENU | BUTTON_REL),
          "a long Back press posts a press, a repeat, then a release");
    CHECK(ready_waits == 2 && poweroff_resets == 2,
          "a Back press waits for Rockbox and counts as activity");

    CHECK(!y2_hold_active(), "hold starts off");
    nposted = 0;
    Java_org_rockbox_RockboxFramebuffer_nativeSetHold(NULL, NULL, true);
    CHECK(y2_hold_active(), "hold on is kept");
    CHECK(nposted == 1 && posted[0] == BUTTON_REDRAW, "turning hold on repaints");
    Java_org_rockbox_RockboxFramebuffer_nativeSetHold(NULL, NULL, false);
    CHECK(!y2_hold_active(), "hold off is kept");

    /* Before Rockbox runs (its start postponed for disk mode or a playlist
     * sync), waiting would block Android's main thread, and the broadcasts
     * that start Rockbox with it: a Back press then is dropped. */
    ready = false;
    nposted = 0;
    ready_waits = 0;
    Java_org_rockbox_RockboxFramebuffer_nativeBackPress(NULL, NULL, true);
    CHECK(nposted == 0 && ready_waits == 0,
          "a Back press before Rockbox runs is dropped, without waiting");
    Java_org_rockbox_RockboxFramebuffer_nativeSetHold(NULL, NULL, true);
    CHECK(y2_hold_active() && nposted == 0,
          "hold before Rockbox runs is kept, with no repaint posted");

    return failures != 0;
}
