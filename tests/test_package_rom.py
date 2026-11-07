"""build/package_rom.py: the zip holds the scatter and only the files it marks
for download, on synthetic inputs."""
import os
import tempfile
import unittest
import zipfile

import helpers  # noqa: F401  (import path)
import package_rom

SCATTER = """############
- partition_index: SYS0
  partition_name: PRELOADER
  file_name: preloader.bin
  is_download: true

- partition_index: SYS1
  partition_name: NVRAM
  file_name: NONE
  is_download: false

- partition_index: SYS2
  partition_name: EXPDB
  file_name: expdb.img
  is_download: false

- partition_index: SYS3
  partition_name: ANDROID
  file_name: system.img
  is_download: true
"""


class PackageRomTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.src = os.path.join(self.tmp.name, 'src')
        os.mkdir(self.src)
        self.write(package_rom.SCATTER, SCATTER)
        self.write('preloader.bin', 'p')
        self.write('system.img', 's' * 5000)
        self.write('expdb.img', 'not for download')
        self.write('flash_tool.exe', 'stray')
        self.out = os.path.join(self.tmp.name, 'rom_y2.zip')

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, name, text):
        with open(os.path.join(self.src, name), 'w') as f:
            f.write(text)

    def test_download_files(self):
        self.assertEqual(package_rom.download_files(SCATTER), ['preloader.bin', 'system.img'])

    def test_zip_has_only_scatter_and_download_files(self):
        package_rom.main(self.src, self.out)
        with zipfile.ZipFile(self.out) as z:
            self.assertEqual(z.namelist(), [package_rom.SCATTER, 'preloader.bin', 'system.img'])
            self.assertEqual(z.read('system.img'), b's' * 5000)
            self.assertIsNone(z.testzip())

    def test_missing_file_fails_without_output(self):
        os.remove(os.path.join(self.src, 'system.img'))
        with self.assertRaises(SystemExit):
            package_rom.main(self.src, self.out)
        self.assertFalse(os.path.exists(self.out))


if __name__ == '__main__':
    unittest.main()
