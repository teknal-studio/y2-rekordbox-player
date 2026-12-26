/* Run the production title renderer against the Y2 theme's 480x360 layout. */
#include <assert.h>
#include <stdarg.h>
#include <stdbool.h>
#include <string.h>
#include "y2_version_label.h"

#define INNIOASIS_Y2
enum screen_type { SCREEN_MAIN };
#define FOR_NB_SCREENS(i) for (int i = 0; i < 1; ++i)
#define VP_FLAG_ALIGN_RIGHT 1
#define VP_FLAG_ALIGN_CENTER 2
#define VP_FLAG_ALIGNMENT_MASK (VP_FLAG_ALIGN_RIGHT | VP_FLAG_ALIGN_CENTER)
#define VP_FLAG_OWNER_UPDATE 0x2000
#define MIN(a,b) ((a) < (b) ? (a) : (b))
#define MAX(a,b) ((a) > (b) ? (a) : (b))
#define LINE_DESC_DEFINIT {0}
#define ICON_PADDING_S "1"
#define Icon_NOICON (-1)
#define Icon_Cursor 0
#define list_icon_width(screen) 18
#define skinlist_get_line_count(screen, list) (-1)
#define sb_set_title_text(title, icon, screen) false

struct viewport { int x, y, width, height, flags; };
struct line_desc { int height; bool scroll; };
struct screen {
    int screen_type;
    void (*scroll_stop_viewport)(const struct viewport *);
    struct viewport *(*set_viewport)(struct viewport *);
    int (*getstringsize)(const char *, int *, int *);
    void (*put_line)(int, int, struct line_desc *, const char *, ...);
};
struct gui_synclist {
    struct viewport *parent[1];
    int line_height[1], title_icon, dirty_tick;
    const char *title;
    bool show_icons;
    void *data;
};
struct list_putlineinfo_t;
typedef void list_draw_item(struct list_putlineinfo_t *);

static struct viewport parent[1], title_text[1], *active;
static int root_menu_, last_dirty_tick, flags;
static const char *Y2_FIRMWARE_VERSION;

static void gui_synclist_set_viewport_defaults(struct viewport *vp, int screen)
{
    *vp = (struct viewport){6, 3, 468, 354, flags};
}

#include "version_draw.inc"

static int titles, versions, glyph_width, row_height;
static bool scrolling;
static const char *expected;

static struct viewport *select_viewport(struct viewport *vp)
{
    struct viewport *previous = active;
    active = vp;
    return previous;
}

static void stop(const struct viewport *vp)
{
    if (vp == &version_vp)
        scrolling = false;
}

static int measure(const char *label, int *w, int *h)
{
    return glyph_width * strlen(label);
}

/* Both calls must use the same title line, including any extra padding. */
static void draw(int x, int y, struct line_desc *line, const char *fmt, ...)
{
    assert(active->y + y == 3 && active->height == row_height);
    assert(line->height == row_height);
    assert(active->flags == (expected ? VP_FLAG_OWNER_UPDATE : flags));
    va_list args;
    va_start(args, fmt);
    if (active == &version_vp)
    {
        assert(expected && !strcmp(fmt, "$*s$t"));
        int gap = va_arg(args, int);
        const char *label = va_arg(args, const char *);
        assert(!strcmp(label, expected) && gap > 0);
        int end = active->x + x + gap + measure(label, NULL, NULL);
        assert(active->x + active->width == 474);
        assert(line->scroll ? end > 474 : end == 474);
        scrolling = line->scroll;
        versions++;
    }
    else
    {
        assert(active == title_text && active->x + x == 6);
        if (strcmp(fmt, "$t"))
        {
            assert(!strcmp(fmt, "$1I$t") && va_arg(args, int) == 1);
            x += list_icon_width(SCREEN_MAIN);
        }
        const char *title = va_arg(args, const char *);
        assert(!strcmp(title, expected ? "Rockbox" : "Settings"));
        assert(x + measure(title, NULL, NULL) <= active->width || line->scroll);
        assert(active->x + active->width == (expected ? version_vp.x : 474));
        titles++;
    }
    va_end(args);
}

static void check(const char *version, bool icons, bool overflow)
{
    struct screen display = {SCREEN_MAIN, stop, select_viewport, measure, draw};
    struct gui_synclist list = {
        .parent = {parent}, .line_height = {row_height}, .title_icon = 1,
        .title = version ? "Rockbox" : "Settings", .show_icons = icons,
        .data = version ? &root_menu_ : NULL,
    };
    Y2_FIRMWARE_VERSION = version;
    expected = version && !*version ? "Version unknown" : version;
    titles = versions = 0;
    list_init_viewports(&list);
    assert(parent->y == 3 && parent->height == 354);
    assert(list_get_nb_lines(&list, SCREEN_MAIN) == 354 / row_height - 1);
    assert(draw_title(&display, &list, _default_listdraw_fn));
    assert(titles == 1 && versions == (version != NULL));
    assert(scrolling == overflow);
    assert(title_text->y + title_text->height == 3 + row_height);
    assert(parent->width == 468 && parent->flags == flags);
}

int main(void)
{
    const int alignments[] = {0, VP_FLAG_ALIGN_RIGHT, VP_FLAG_ALIGN_CENTER};
    for (size_t i = 0; i < sizeof(alignments) / sizeof(alignments[0]); ++i)
    {
        flags = VP_FLAG_OWNER_UPDATE | alignments[i];
        glyph_width = 12;
        row_height = 24;
        check("1.2.1", false, false);
        check("", false, false);
        row_height = 34;
        check("1.2.3-rc.2+7", true, false);
        check("1.2.3-rc.2+long-build-identifier-that-needs-to-scroll", true, true);
        check(NULL, false, false); /* leaving the menu stops the scroller */
        glyph_width = 24;
        row_height = 48;
        check("", true, true);
        check("1.2.1", false, false);
    }
}
