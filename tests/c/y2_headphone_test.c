#include <assert.h>
#include <stdbool.h>
#include <stddef.h>

#define HAVE_HEADPHONE_DETECTION
#define INNIOASIS_Y2
#define JNIEXPORT
#define JNICALL
typedef void JNIEnv;
typedef void *jobject;
typedef int jint;
typedef unsigned char jboolean;
#define Java_org_rockbox_monitors_HeadphoneMonitor_postHpStateChanged bluetooth
#define Java_org_rockbox_monitors_HeadphoneMonitor_postWiredStateChanged jack
#include "target.inc"

struct timeout { int data; };
static int events;
static bool last;
#define timeout_register(timer, callback, delay, value) \
    do { (void)(timer); events++; last = (value); } while (0)
#include "poll.inc"

int main(void)
{
    jack(NULL, NULL, true);
    assert(headphones_inserted());
    check_audio_peripheral_state();
    jack(NULL, NULL, false);
    assert(!headphones_inserted());
    check_audio_peripheral_state();
    assert(events == 0);
    bluetooth(NULL, NULL, 1);
    check_audio_peripheral_state();
    assert(headphones_inserted() && events == 1 && last);
    jack(NULL, NULL, true);
    bluetooth(NULL, NULL, 0);
    check_audio_peripheral_state();
    assert(headphones_inserted() && events == 2 && !last);
    return 0;
}
