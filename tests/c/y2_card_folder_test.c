/* Eject while recursive or random folder advance waits in ft_load. */
#include <assert.h>
#include <stdbool.h>
#include <pthread.h>
#include <stdlib.h>
#include <string.h>
#include <sys/types.h>

enum { MAX_PATH = 32, ATTR_DIRECTORY = 1, FILE_ATTR_MASK = 6, FILE_ATTR_AUDIO = 2,
       SORT_ALPHA, SORT_DATE, SORT_TYPE, SORT_ALPHA_REVERSED, SORT_DATE_REVERSED,
       SORT_TYPE_REVERSED, FOLDER_ADVANCE_RANDOM, SHOW_MUSIC, SHOW_ALL };
static struct playlist_info { const char *filename; int dirlen, amount; bool started; }
    current_playlist = { .filename = "/", .dirlen = 2 };
static struct {
    int next_folder, sort_dir;
    bool constrain_next_folder, playlist_shuffle;
    char start_directory[MAX_PATH];
} global_settings;
static int filter = 44;
static struct tree_context { int *dirfilter; int sort_dir, filesindir; }
    tree = { &filter, 55, 1 };
static struct entry { int attr; const char *name; } mock_entries[] = { { ATTR_DIRECTORY, "A" } };
static pthread_mutex_t lock = PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t changed = PTHREAD_COND_INITIALIZER;
static bool lost, blocked, random_mode;
static int loads, closes, reads, locks;
static bool y2_card_lost(void) { return lost; }
static int ft_load(struct tree_context *tc, const char *dir) {
    assert(!y2_card_lost() && tc == &tree && dir);
    if (++loads == 1 && !random_mode) return 0;
    pthread_mutex_lock(&lock);
    blocked = true;
    pthread_cond_signal(&changed);
    while (!lost) pthread_cond_wait(&changed, &lock);
    pthread_mutex_unlock(&lock);
    mock_entries[0].attr = FILE_ATTR_AUDIO; /* stale success must not start music */
    return 0;
}
static int fake_read(void *dest, int len) {
    assert(!lost);
    if (++reads == 1) *(int *)dest = 1;
    else strcpy(dest, "A");
    return len;
}
#define tree_get_context() (&tree)
#define tree_lock_cache(tc) (++locks)
#define tree_unlock_cache(tc) (--locks)
#define tree_get_entries(tc) mock_entries
#define action_userabort(tmo) false
#define PATH_ROOTSTR "/"
#define path_append(dst,sep,src,n) (strcpy(dst,src), strlen(src))
#define strmemccpy(dst,src,n) strcpy(dst,src)
#define splash(...) abort()
#define open(...) 4
#define lseek(fd,off,whence) ((void)(off))
#define read(fd,dst,n) fake_read(dst,n)
#define close(fd) (++closes)
#define reload_directory() ((void)0)
#define playlist_create(...) (abort(), -1)
#define playlist_shuffle(...) abort()
#define ft_build_playlist(...) abort()
#define INNIOASIS_Y2
static bool present, reset;
static struct { int resume_index; } global_status;
#define y2_card_present() (present && !lost)
#define y2_reset_database() reset
#define y2_card_return_to_root() false
#define playlist_y2_internal_queue() false
#include "folder.inc"

static void *advance(void *arg) {
    assert(create_and_play_dir(-1, true) < 0);
    return arg;
}

int main(int argc, char **argv) {
    assert(argc == 2);
    assert(playlist_resume() < 0);
    present = reset = true;
    global_status.resume_index = -1;
    assert(playlist_resume() < 0);
    global_status.resume_index = 0;
    assert(playlist_resume() == 0);
    random_mode = !strcmp(argv[1], "random");
    if (random_mode) global_settings.next_folder = FOLDER_ADVANCE_RANDOM;
    pthread_t worker;
    pthread_create(&worker, NULL, advance, NULL);
    pthread_mutex_lock(&lock);
    while (!blocked) pthread_cond_wait(&changed, &lock);
    lost = true;
    pthread_cond_signal(&changed);
    pthread_mutex_unlock(&lock);
    pthread_join(worker, NULL);
    assert(playlist_resume() < 0);
    assert(!current_playlist.started && !locks && filter == 44 && tree.sort_dir == 55);
    assert(closes == random_mode && loads == (random_mode ? 1 : 2));
}
