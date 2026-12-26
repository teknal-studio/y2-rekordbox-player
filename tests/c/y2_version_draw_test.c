#include <assert.h>
#include <string.h>
#include "y2_version_label.h"

#define VP_FLAG_ALIGN_RIGHT 1
#define VP_FLAG_ALIGN_CENTER 2
#define VP_FLAG_ALIGNMENT_MASK (VP_FLAG_ALIGN_RIGHT | VP_FLAG_ALIGN_CENTER)
#define VP_FLAG_OWNER_UPDATE 0x2000

struct viewport { int width, height, y, flags; };
struct screen {
    void (*scroll_stop_viewport)(const struct viewport *);
    struct viewport *(*set_viewport)(struct viewport *);
    void (*clear_viewport)(void);
    void (*getstringsize)(const char *, int *, int *);
    void (*putsxy)(int, int, const char *);
    void (*puts_scroll)(int, int, const char *);
};

static const char *Y2_FIRMWARE_VERSION;
#include "version_draw.inc"

static struct viewport *active;
static int right_edge;

static struct viewport *select_viewport(struct viewport *vp)
{
    struct viewport *previous = active;
    active = vp;
    return previous;
}

static void stop(const struct viewport *vp) {}
static void clear(void) {}
static void measure(const char *label, int *w, int *h) { *w = 10 * strlen(label); }

static void draw(int x, int y, const char *label)
{
    int width;
    measure(label, &width, NULL);
    /* Like putsxyofs, apply the active viewport's alignment to x. */
    if (active->flags & VP_FLAG_ALIGN_CENTER)
        x += (active->width - width) / 2;
    else if (active->flags & VP_FLAG_ALIGN_RIGHT)
        x = active->width - width - x;
    right_edge = x + width;
    assert(active->y + y == 32);
}

int main(void)
{
    struct screen display = {stop, select_viewport, clear, measure, draw, NULL};
    const char *versions[] = {"1.2.3-rc.2+7", "", NULL};
    const int alignments[] = {0, VP_FLAG_ALIGN_RIGHT, VP_FLAG_ALIGN_CENTER};
    for (int i = 0; versions[i]; ++i)
    {
        Y2_FIRMWARE_VERSION = versions[i];
        for (size_t j = 0; j < sizeof(alignments) / sizeof(alignments[0]); ++j)
        {
            int flags = VP_FLAG_OWNER_UPDATE | alignments[j];
            struct viewport menu = {480, 304, 56, flags};
            active = &menu;
            right_edge = 0;
            y2_draw_version(&display, &menu, 24);
            assert(right_edge == 480);
            assert(version_vp.flags == VP_FLAG_OWNER_UPDATE);
            assert(active == &menu && menu.flags == flags);
        }
    }
}
