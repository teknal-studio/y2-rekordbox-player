"""The Y2 release identifier crosses the shell/C boundary unchanged."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

from helpers import ROOT
from firmware_version import render_header


class FirmwareVersionTest(unittest.TestCase):
    def test_header(self):
        self.assertIn('"1.2.3-rc.2+7"', render_header('1.2.3-rc.2+7'))
        self.assertIn('""', render_header(''))
        self.assertEqual(len(render_header('"\n#error injected').splitlines()), 1)

    def test_release_environment(self):
        workflow = Path(ROOT, '.github/workflows/release-kit.yml').read_text()
        step = workflow.split('      - name: Identify firmware\n')[1].split('      - name:')[0]
        script = step.split('run: |\n')[1]
        for kind, expected in [('tag', '1.2.3-rc.2+7'), ('branch', '')]:
            with tempfile.TemporaryDirectory() as tmp:
                envfile = Path(tmp, 'env')
                subprocess.run(['bash', '-ec', script], check=True, env=dict(
                    os.environ, GITHUB_ENV=str(envfile), GITHUB_REF_TYPE=kind,
                    GITHUB_REF_NAME='v1.2.3-rc.2+7'))
                self.assertIn('Y2_FIRMWARE_VERSION=' + expected, envfile.read_text().splitlines())

    def test_native_label(self):
        with tempfile.TemporaryDirectory() as tmp:
            exe = Path(tmp, 'label')
            source = render_header('1.2.3-rc.2+7') + r'''
#include <assert.h>
#include <string.h>
#include "y2_version_label.h"
int main(void) {
    assert(!strcmp(y2_version_label(""), "Version unknown"));
    assert(!strcmp(y2_version_label(Y2_FIRMWARE_VERSION), "1.2.3-rc.2+7"));
    assert(!strcmp(y2_version_label("2.0"), "2.0"));
    assert(y2_label_height(330, 24) == 24);
    assert(y2_label_height(48, 24) == 24);
    assert(y2_label_height(47, 24) == 0);
    assert(y2_label_x(480, 100) == 380);
    assert(y2_label_x(480, 510) == 0);
}
'''
            subprocess.run(['cc', '-std=c99', '-Wall', '-Werror', '-I',
                            str(Path(ROOT, 'rockbox/apps')), '-x', 'c', '-',
                            '-o', exe], input=source, text=True, check=True)
            subprocess.run([exe], check=True)

    def test_label_stays_on_right_in_rtl_menu(self):
        # Exercise the actual drawing code with a host screen, as in the
        # native volume tests. The target headers require the Android build.
        bitmap = Path(ROOT, 'rockbox/apps/gui/bitmap/list.c').read_text()
        start = bitmap.index('static struct viewport version_vp;')
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, 'version_draw.inc').write_text(
                bitmap[start:bitmap.index('\n}', start) + 2])
            exe = Path(tmp, 'version_draw')
            subprocess.run(['cc', '-std=c99', '-Wall', '-Werror', '-I', tmp,
                            '-Irockbox/apps', 'tests/c/y2_version_draw_test.c',
                            '-o', exe], cwd=ROOT, check=True)
            subprocess.run([exe], cwd=tmp, check=True)
