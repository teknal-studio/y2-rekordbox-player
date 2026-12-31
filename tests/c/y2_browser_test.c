/* Run the native browser and worker together. Only the screen and user
 * input are simulated. A swap happens before the nested screen returns. */
#include <assert.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>
#include "y2_card.h"

void y2_card_notify(void) {}

#define INNIOASIS_Y2
#define HAVE_TAGCACHE
#define HAVE_QUICKSCREEN
#define MAX_PATH 260
enum { SHOW_SUPPORTED, SHOW_ID3DB, NUM_FILTER_MODES, SHOW_M3U };
enum { GO_TO_PREVIOUS = -2, GO_TO_ROOT, GO_TO_FILEBROWSER, GO_TO_DBBROWSER,
       GO_TO_WPS, GO_TO_PLUGIN, GO_TO_PREVIOUS_MUSIC, GO_TO_SHORTCUTMENU };
enum { ACTION_STD_OK = 1, ACTION_STD_CANCEL, ACTION_TREE_STOP, ACTION_STD_MENU,
       ACTION_TREE_WPS, ACTION_TREE_PGLEFT, ACTION_STD_QUICKSCREEN, ACTION_TREE_HOTKEY, ACTION_STD_CONTEXT };
enum { ONPLAY_OK, ONPLAY_MAINMENU, ONPLAY_REVEAL_FILE, ONPLAY_RELOAD_DIR,
       ONPLAY_START_PLAY, ONPLAY_PLUGIN, ONPLAY_NO_CUSTOMACTION,
       ONPLAY_CUSTOMACTION_SHUFFLE_SONGS };
enum { CONTEXT_TREE, CONTEXT_ID3DB, Icon_NOICON, BROWSE_SELECTONLY = 1,
       BROWSE_SELECTED = 2, BROWSE_NO_CONTEXT_MENU = 4, ATTR_DIRECTORY = 8,
       FILE_ATTR_AUDIO, QUICKSCREEN_IN_USB, QUICKSCREEN_GOTO_SHORTCUTS_MENU,
       SYS_EVENT = 0x4000, SYS_USB_CONNECTED };
struct browse_context { int dirfilter, icon, flags; const char *root; };
static struct tree_context {
    int *dirfilter, selected_item, dirlevel, currtable, currextra;
    int special_entry_count, dirlength;
    struct browse_context *browse;
    bool is_browsing;
    char currdir[MAX_PATH];
} tc;
static struct { int last_screen; char browse_last_folder[MAX_PATH]; } global_status;
static struct {
    int dirfilter;
    bool browse_current, sort_case, shortcuts_replaces_qs;
    char start_directory[MAX_PATH];
} global_settings;
static int last_screen, curr_context, lasttable, lastextra;
static char current_track_path[MAX_PATH], lastdir[MAX_PATH];
static bool start_wps, reload_dir;
struct entry { int attr; char *name; };
static struct entry unused_entry;
static struct tree_context *tree_get_context(void) { return &tc; }
#define get_valid_entry(...) (&unused_entry)
#define get_current_file(...) false
#define tagcache_is_usable() (y2_card_ready() != 0)
#define tagtree_ready() true
#define tagtree_get_attr(...) FILE_ATTR_AUDIO
#define tagtree_get_title(...) ""
#define tagtree_get_entry_name(...) ((void)0)
#define tagtree_enter(...) 0
#define tagtree_exit(...) ((void)0)
#define ft_enter(...) 0
#define ft_exit(...) 0
#define ft_assemble_path(...) ((void)0)
#define fix_path_part(...) ((void)0)
#define list_stop_handler() false
#define push_current_activity(...) ((void)0)
#define pop_current_activity(...) ((void)0)
#define pop_current_activity_without_refresh(...) ((void)0)
#define splash(...) ((void)0)
#define splashf(...) ((void)0)
#define keyclick_set_callback(...) ((void)0)
#define gui_synclist_do_button(...) ((void)0)
#define gui_synclist_get_sel_pos(...) 0
#define gui_synclist_select_item(...) ((void)0)
#define gui_synclist_draw(...) assert(0)
static int exit_to_new_screen(int screen) { return screen; }
static int system_events;
static int default_event_handler(int event)
{
    if (event & SYS_EVENT)
        ++system_events;
    return event;
}
#define IS_SYSEVENT(event) ((event) & SYS_EVENT)
#define storage_spin()
#define FOR_NB_SCREENS(i) for (int i=0; i<0; i++)
static struct { void (*scroll_stop)(void); } screens[1];
static int dirbrowse(void);

/* The selection is cached, but resolving a filename acquires a real reader. */
struct tagentry { int extraseek, customaction; };
struct tagcache_search { int type; };
static int current_offset, readers, lookups;
static const int current_entry_count = 1, tag_filename = 1;
static struct tagentry cached = {7, 42};
static struct tagentry *get_entries(struct tree_context *c)
{
    assert(c == &tc);
    return &cached;
}
#define logf(...) ((void)0)
#define cpu_boost(...) ((void)0)
#define retrieve_entries(...) (-1)

static bool tagcache_search(struct tagcache_search *search, int tag)
{
    search->type = tag;
    if (!y2_card_enter(y2_card_ready()))
        return false;
    ++readers;
    return true;
}

static void tagcache_search_finish(struct tagcache_search *search)
{
    assert(search->type == tag_filename);
    --readers;
    y2_card_leave();
}

static bool tagcache_retrieve(struct tagcache_search *search, int row, int tag,
                              char *buf, int size)
{
    assert(row == cached.extraseek && tag == search->type);
    ++lookups;
    return snprintf(buf, size, "song.mp3") < size;
}

static int actions, draws, scans, action;
static const char *next;
static const char card_a[] = "0123456789abcdef0123456789abcdef";
static const char card_b[] = "abcdef0123456789abcdef0123456789";

static int browser(void *param);
static bool build(const char *dest, const char *old, bool update)
{
    (void)dest;
    (void)old;
    (void)update;
    struct y2_status s;
    assert(y2_card_state(&s) == Y2_SCANNING && !s.reopen);
    if (!scans) {
        /* Opening Database during the automatic scan only reopens progress. */
        assert(browser((void *)(intptr_t)GO_TO_DBBROWSER) == GO_TO_PREVIOUS);
        assert(y2_card_state(&s) == Y2_SCANNING && s.reopen == 1);
    }
    ++scans;
    return true;
}

static void mount_card(int generation, const char *cid)
{
    char cwd[512];
    FILE *f = fopen("sys/disk/device/cid", "w");
    assert(f && fputs(cid, f) >= 0 && !fclose(f));
    y2_card_mount(generation, true, getcwd(cwd, sizeof(cwd)));
    y2_card_work(build);
}

static int rockbox_browse(struct browse_context *browse)
{
    tc.browse = browse;
    tc.dirfilter = &browse->dirfilter;
    tc.is_browsing = true;
    tc.dirlength = 1;
    int result = dirbrowse();
    tc.browse = NULL;
    tc.dirfilter = NULL;
    tc.is_browsing = false;
    return result;
}

static int update_dir(void)
{
    assert(++draws == 1); /* never redraw a cached row after the swap */
    return 1;
}

static int get_one_action(void)
{
    assert(++actions == 1);
    if (action == SYS_EVENT)
        y2_card_mount(4, false, "");
    return action;
}
#define get_action(...) get_one_action()

static void inside_screen(void);
static int onplay(char *path, int attr, int context, bool hotkey, int customaction)
{
    assert(path && attr == FILE_ATTR_AUDIO && context == CONTEXT_ID3DB);
    assert(!hotkey && customaction == cached.customaction);
    inside_screen();
    return ONPLAY_START_PLAY;
}
#define quickscreen_show(...) (inside_screen(), 0)
#define do_shortcut_menu(...) (inside_screen(), GO_TO_PREVIOUS)

#include "browser.inc"

static void inside_screen(void)
{
    int before = scans;
    char path[32];
    assert(!database_browser_stale());
    assert(tagtree_get_custom_action(&tc) == cached.customaction);
    assert(tagtree_get_filename(&tc, path, sizeof(path)) == 0);
    assert(lookups == 1 && !readers);
    if (!next)
        return;

    y2_card_mount(4, false, "");
    mount_card(5, next);
    assert(scans == before + 1 && y2_card_ready());
    assert(actions == 1 && database_browser_stale());
    assert(tagtree_get_custom_action(&tc) == ONPLAY_NO_CUSTOMACTION);
    assert(tagtree_get_filename(&tc, path, sizeof(path)) < 0);
    struct tagcache_search search;
    assert(!browser_search(&search, tag_filename));
    assert(lookups == 1 && !readers);
}

int main(int argc, char **argv)
{
    assert(argc == 2);
    mount_card(1, card_b);
    mount_card(2, card_a);
    assert(scans == 2);
    action = ACTION_STD_CONTEXT;
    int expected = GO_TO_PREVIOUS;
    if (!strcmp(argv[1], "context")) {
        next = card_b;
    } else if (!strcmp(argv[1], "quick")) {
        action = ACTION_STD_QUICKSCREEN;
        next = card_a; /* even reinsertion of A invalidates its cached rows */
    } else if (!strcmp(argv[1], "shortcuts")) {
        action = ACTION_STD_QUICKSCREEN;
        global_settings.shortcuts_replaces_qs = true;
        next = "bad";
    } else if (!strcmp(argv[1], "shutdown")) {
        action = SYS_EVENT;
    } else {
        assert(!strcmp(argv[1], "unchanged"));
        expected = GO_TO_WPS;
    }
    assert(browser((void *)(intptr_t)GO_TO_DBBROWSER) == expected);
    assert(!database_browser_stale() && actions == 1 && draws == 1);
    assert(system_events == (action == SYS_EVENT));
}
