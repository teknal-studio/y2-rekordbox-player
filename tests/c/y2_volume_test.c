#include <assert.h>
#include "y2_volume.h"

int main(int argc, char **argv)
{
    assert(argc == 2);
    if (argv[1][0] == 't')
    {
        int v = -99, last = 9;
        assert(!y2_apply(-1099, &v, &last, 10) && v == -99 && last == 0);
        assert(y2_apply(-94, &v, &last, 20) && last == 20);
        assert(!y2_apply(-94, &v, &last, 30) && last == 20);
        assert(y2_apply(-99, &v, &last, 40) && last == 40);
        assert(!y2_apply(-100, &v, &last, 50) && last == 40 && v == -99);
        assert(!y2_apply(-1000, &v, &last, 60) && v == 0 && last == 0);
    }
    else
    {
        for (int n = 0; n <= 20; ++n)
        {
            int v = -99 + (99*n + 10)/20;
            assert(y2_position(v) == n);
            assert(y2_adjust(v, 1) == (n == 20 ? 0 : -99 + (99*(n+1)+10)/20));
            assert(y2_adjust(v, -1) == (n == 0 ? -99 : -99 + (99*(n-1)+10)/20));
            assert(y2_empty(v) == (n == 0));
            assert(y2_fill(v, 173) == (int)(n * 8.65 + .5));
        }
        for (int cap = -99; cap <= 0; ++cap)
        {
            int n = y2_limit_position(cap);
            assert(y2_adjust(-99, n) <= cap);
            assert(n == 20 || y2_adjust(-99, n + 1) > cap);
        }
        assert(y2_fill(-49, 173) == 87);
    }
    return 0;
}
