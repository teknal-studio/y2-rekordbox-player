/* Read each fixture into the same buffer, including after a custom title. */
#include <assert.h>
#include <stdio.h>
#include "y2_menu_title.h"

int main(int argc, char **argv)
{
    unsigned char title[80];
    for (int i = 1; i < argc; ++i)
    {
        y2_load_menu_title(argv[i], title);
        assert(memchr(title, 0, sizeof(title)));
        puts((const char *)title);
    }
    return 0;
}
