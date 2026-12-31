"""Compile and run the Y2's pure-Java playlist classes on this machine.

They live in the fork's Android source (rockbox/android/y1/src/org/rockbox)
but use only java.*, so the build image's JDK runs them as they are. Tests
that need this skip when Docker or the y2-rockbox-build image is missing.
"""
import os
import shutil
import subprocess
import tempfile
import unittest

from helpers import ROOT

IMAGE = 'y2-rockbox-build'
SRC = 'rockbox/android/y1/src/org/rockbox'
JAVA_FILES = ['Y2Pdb.java', 'Y2PlaylistWriter.java', 'Y2PlaylistStore.java', 'Y2Hold.java', 'Y2StartGate.java',
              'Y2BootProgress.java', 'Y2CardState.java',
              'Y2Volume.java', 'Y2VolumeController.java', 'Y2VolumeReplay.java']

_classes = None


def available():
    if not shutil.which('docker'):
        return False
    return subprocess.run(['docker', 'image', 'inspect', IMAGE],
                          capture_output=True).returncode == 0


def skip_unless_available(cls):
    return unittest.skipUnless(available(), 'needs Docker and the y2-rockbox-build image')(cls)


def _docker(args, mounts):
    # UTF-8 file names, as on Android (the image's default locale is POSIX)
    cmd = ['docker', 'run', '--rm', '--platform', 'linux/amd64',
           '-e', 'LANG=C.UTF-8', '-e', 'LC_ALL=C.UTF-8']
    for host, inside in mounts:
        cmd += ['-v', f'{host}:{inside}']
    return cmd + [IMAGE] + args


def compile_classes():
    """Compile JAVA_FILES once per test run; returns the class folder."""
    global _classes
    if _classes is None:
        _classes = tempfile.mkdtemp(prefix='y2java-')
        srcs = [f'/repo/{SRC}/{f}' for f in JAVA_FILES]
        srcs.extend(['/repo/tests/java/Y2BootReplay.java', '/repo/tests/java/Y2CardReplay.java',
                     '/repo/tests/java/Y2StoreReplay.java'])
        r = subprocess.run(_docker(['javac', '-source', '1.7', '-target', '1.7',
                                    '-encoding', 'US-ASCII', '-nowarn',
                                    '-d', '/classes'] + srcs,
                                   [(ROOT, '/repo'), (_classes, '/classes')]),
                           capture_output=True, text=True)
        if r.returncode != 0:
            raise RuntimeError('javac failed:\n' + r.stdout + r.stderr)
    return _classes


def run_java(main_class, *args, heap_mb=256, work=None):
    """Run org.rockbox.<main_class> with args. Paths in args under `work`
    are passed as /work/...; work is mounted read-write."""
    classes = compile_classes()
    mounts = [(classes, '/classes')]
    if work:
        mounts.append((work, '/work'))
        args = [a.replace(work, '/work') for a in args]
    return subprocess.run(_docker(['java', f'-Xmx{heap_mb}m', '-Dfile.encoding=UTF-8',
                                   '-cp', '/classes', 'org.rockbox.' + main_class]
                                  + list(args), mounts),
                          capture_output=True)
