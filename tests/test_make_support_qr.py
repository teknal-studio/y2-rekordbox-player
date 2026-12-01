"""tools/make_support_qr.py: the Help / Support screen's QR code, written as
a module table into the fork (apps/menus/y2_support_qr.h)."""
import os
import shutil
import tempfile
import unittest

from helpers import ROOT
import make_support_qr as msq

HEADER = os.path.join(ROOT, 'rockbox', 'apps', 'menus', 'y2_support_qr.h')
URL = 'https://teknal.studio/software/y2/support'


def committed_rows():
    with open(HEADER) as f:
        return msq.rows_of(f.read())


class SupportQrTest(unittest.TestCase):
    def test_points_at_the_support_page(self):
        self.assertEqual(msq.URL, URL)
        with open(HEADER) as f:
            self.assertIn(f'#define Y2_SUPPORT_URL "{URL}"', f.read())

    def test_is_a_square_qr_code(self):
        rows = committed_rows()
        n = len(rows)
        self.assertEqual((n - 21) % 4, 0, 'not a QR code size')
        self.assertTrue(all(len(r) == n for r in rows))
        self.assertTrue(set(''.join(rows)) <= {'#', '.'})

    def test_has_the_three_finder_patterns(self):
        rows = committed_rows()
        n = len(rows)
        finder = ['#######', '#.....#', '#.###.#', '#.###.#', '#.###.#', '#.....#',
                  '#######']
        for top, left in ((0, 0), (0, n - 7), (n - 7, 0)):
            self.assertEqual([r[left:left + 7] for r in rows[top:top + 7]], finder,
                             (top, left))

    @unittest.skipIf(shutil.which('qrencode') is None, 'needs qrencode')
    def test_committed_table_is_the_generated_one(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = os.path.join(tmp, 'qr.h')
            msq.make(out)
            with open(out) as a, open(HEADER) as b:
                self.assertEqual(a.read(), b.read())


class HelpSupportMenuTest(unittest.TestCase):
    def test_last_item_in_settings_on_the_y2(self):
        with open(os.path.join(ROOT, 'rockbox', 'apps', 'menus', 'main_menu.c')) as f:
            text = f.read()
        self.assertIn('"Help / Support"', text)
        menu = text[text.index('MAKE_MENU(main_menu_'):]
        menu = menu[:menu.index(');')]
        self.assertTrue(menu.rstrip().endswith(
            '&manage_settings,\n#ifdef INNIOASIS_Y2\n        &help_support_item,\n#endif'),
            menu)
        self.assertIn('#include "y2_support_qr.h"', text)

    def test_viewport_starts_zeroed(self):
        # viewport_set_fullscreen leaves vp->buffer as it is, and
        # lcd_init_viewport takes a non-NULL one as the framebuffer: an
        # uninitialized stack viewport crashed Rockbox on the device
        # (SIGSEGV in lcd_clear_viewport). viewport_set_defaults NULLs it;
        # set_fullscreen needs a zeroed viewport.
        with open(os.path.join(ROOT, 'rockbox', 'apps', 'menus', 'main_menu.c')) as f:
            text = f.read()
        draw = text[text.index('static void draw_help_support('):]
        draw = draw[:draw.index('viewport_set_fullscreen(')]
        self.assertIn('struct viewport vp = { 0 };', draw)


if __name__ == '__main__':
    unittest.main()
