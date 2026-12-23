"""The Now Playing hold padlock (tools/make_hold_icon.py): the theme's
hold.bmp is the drawn one, and has no pixel blended with the transparent
magenta (which shows as a purple fringe on the dark theme)."""
import os
import tempfile
import unittest

from helpers import ROOT

try:
    from PIL import Image
except ImportError:
    Image = None
else:
    import make_hold_icon


@unittest.skipIf(Image is None, 'needs Pillow')
class HoldIconTest(unittest.TestCase):
    def test_theme_icon_is_the_drawn_one(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = os.path.join(tmp, 'hold.bmp')
            make_hold_icon.make(out)
            with open(out, 'rb') as a, open(make_hold_icon.OUT, 'rb') as b:
                self.assertEqual(a.read(), b.read(), 'run tools/make_hold_icon.py')

    def test_only_red_and_transparent(self):
        im = Image.open(make_hold_icon.OUT).convert('RGB')
        self.assertEqual(im.size, (54, 27))
        self.assertEqual({c for _, c in im.getcolors()},
                         {make_hold_icon.RED, make_hold_icon.CLEAR})

    def test_padlock_is_symmetric(self):
        im = Image.open(make_hold_icon.OUT).convert('RGB')
        self.assertEqual(im.tobytes(), im.transpose(Image.FLIP_LEFT_RIGHT).tobytes())


if __name__ == '__main__':
    unittest.main()
