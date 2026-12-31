/* Run the production title renderer against the Y2 theme's 480x360 layout. */
#include <assert.h>
#include <stdarg.h>
#include <stdbool.h>
#include <string.h>
#include "y2_version_label.h"

#define INNIOASIS_Y2
enum screen_type { SCREEN_MAIN };
#define NB_SCREENS 1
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
#define LCD_HEIGHT 360
#define STATUSBAR_HEIGHT 8
static enum statusbar_values { STATUSBAR_OFF, STATUSBAR_TOP, STATUSBAR_BOTTOM } bar_position;
static bool custom_bar;
#define statusbar_position(screen) bar_position
#define skin_has_file(skin, screen) custom_bar
#define skinlist_set_cfg(screen, cfg) ((void)0)
#define gui_synclist_init_display_settings(list) ((void)0)
#define list_init_item_height(list, screen) ((list)->line_height[screen] = row_height)

struct viewport { int x, y, width, height, flags; };
struct line_desc { int height; bool scroll; };
struct screen {
    int screen_type;
    void (*scroll_stop_viewport)(const struct viewport *);
    struct viewport *(*set_viewport)(struct viewport *);
    int (*getstringsize)(const char *, int *, int *);
    void (*put_line)(int, int, struct line_desc *, const char *, ...);
};
typedef char *(*list_get_name)(int, void *, char *, size_t);
struct gui_synclist {
    struct viewport *parent[1];
    int line_height[1], title_icon, dirty_tick;
    const char *title;
    bool show_icons;
    void *data;
    list_get_name callback_get_item_name;
    void *callback_get_item_icon, *callback_speak_item, *callback_draw_item;
    int nb_items, selected_item, selected_size, start_item[1], offset_position[1];
    int scheduled_talk_tick, last_talked_tick;
    bool scroll_all;
};
struct list_putlineinfo_t;
typedef void list_draw_item(struct list_putlineinfo_t *);

static struct viewport parent[1], title_text[1], *active;
static int root_menu_, last_dirty_tick, flags, row_height;
static const char *Y2_FIRMWARE_VERSION;

static void gui_synclist_set_viewport_defaults(struct viewport *vp, int screen)
{
    *vp = (struct viewport){6, 3, 468, 354, flags};
}

#include "version_draw.inc"

static int titles, versions, glyph_width;
static bool version_scrolling, title_scrolling;
static int version_stops, title_stops;
static const char *expected, *expected_title;

static struct viewport *select_viewport(struct viewport *vp)
{
    struct viewport *previous = active;
    active = vp;
    return previous;
}

static void stop(const struct viewport *vp)
{
    if (vp == &version_vp)
    {
        version_stops++;
        version_scrolling = false;
    }
    if (vp == title_text)
    {
        title_stops++;
        title_scrolling = false;
    }
}

static int measure(const char *label, int *w, int *h)
{
    return glyph_width * strlen(label);
}

/* Both calls must use the same title line, including any extra padding. */
static void draw(int x, int y, struct line_desc *line, const char *fmt, ...)
{
    assert(active->y + y == parent->y && active->height == row_height);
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
        version_scrolling = line->scroll;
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
        assert(!strcmp(title, expected_title));
        bool too_wide = x + measure(title, NULL, NULL) > active->width;
        if (expected)
            assert(line->scroll == too_wide);
        if (too_wide && line->scroll)
            title_scrolling = true;
        assert(active->x + active->width == (expected ? version_vp.x : 474));
        titles++;
    }
    va_end(args);
}

static void check(const char *title, const char *version, bool icons,
                  bool scroll_title, bool scroll_version)
{
    struct screen display = {SCREEN_MAIN, stop, select_viewport, measure, draw};
    /* do_menu reuses one list when entering and leaving submenus. */
    static struct gui_synclist list;
    gui_synclist_init(&list, NULL, version ? &root_menu_ : NULL, false, 1, NULL);
    list.title = title;
    list.title_icon = 1;
    list.show_icons = icons;
    Y2_FIRMWARE_VERSION = version;
    expected_title = title;
    expected = version && !*version ? "Version unknown" : version;
    titles = versions = title_stops = version_stops = 0;
    /* The theme's fixed viewport starts three pixels from either edge.
       The entire list is cleared on redraw, so keep it off the built-in bar. */
    bool builtin = version && !custom_bar;
    assert(parent->y == (builtin && bar_position == STATUSBAR_TOP ? 8 : 3));
    assert(parent->y + parent->height == (builtin && bar_position == STATUSBAR_BOTTOM ? 352 : 357));
    assert(list_get_nb_lines(&list, SCREEN_MAIN) == 354 / row_height - 1);
    assert(draw_title(&display, &list, _default_listdraw_fn));
    assert(titles == 1 && versions == (version != NULL));
    assert(title_stops && version_stops);
    assert(title_scrolling == scroll_title);
    assert(version_scrolling == scroll_version);
    assert(title_text->y + title_text->height == parent->y + row_height);
    assert(parent->width == 468 && parent->flags == flags);
}

int main(void)
{
    char longest[80];
    memset(longest, 'W', 79);
    longest[79] = '\0';
    const char *long_version = "1.2.3-rc.2+long-build-identifier-that-needs-to-scroll";
    const int alignments[] = {0, VP_FLAG_ALIGN_RIGHT, VP_FLAG_ALIGN_CENTER};
    for (size_t i = 0; i < sizeof(alignments) / sizeof(alignments[0]); ++i)
    {
        flags = VP_FLAG_OWNER_UPDATE | alignments[i];
        glyph_width = 12;
        row_height = 24;
        check("Y2-DJ", "1.2.1", false, false, false);
        check("DJ Sol", "", false, false, false);
        check(longest, "1.2.1", false, true, false);
        row_height = 34;
        check("DJ Sol", "1.2.3-rc.2+7", true, false, false);
        check("Y2-DJ", long_version, true, false, true);
        check(longest, "", true, true, false);
        check(longest, long_version, true, true, true);
        check("Settings", NULL, false, false, false); /* stops both scrollers */
        bar_position = STATUSBAR_TOP;
        check("Y2-DJ", "", false, false, false);
        check(longest, long_version, true, true, true);
        check("Settings", NULL, false, false, false);
        bar_position = STATUSBAR_BOTTOM;
        check(longest, "1.2.1", true, true, false);
        custom_bar = true;
        check("DJ Sol", "", false, false, false);
        custom_bar = false;
        bar_position = STATUSBAR_OFF;
        glyph_width = 24;
        row_height = 48;
        check("Y2-DJ", "", true, false, true);
        check(longest, "", true, true, true);
        check("Y2-DJ", "1.2.1", false, false, false);
    }
}
