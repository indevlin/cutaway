'''Where the built binary starts.'''

import multiprocessing
import os
import sys

if __name__ == '__main__':
    multiprocessing.freeze_support()
    if getattr(sys, 'frozen', False):
        # ffmpeg, the voice environment and the desktop's programs get the caller's library path, not the bundle's.
        original = os.environ.pop('LD_LIBRARY_PATH_ORIG', None)
        if original is None:
            os.environ.pop('LD_LIBRARY_PATH', None)
        else:
            os.environ['LD_LIBRARY_PATH'] = original

    if sys.platform == 'darwin':
        # An application opened from the Finder isn't given the shell's folders, and ffmpeg is in one of these.
        os.environ['PATH'] = os.pathsep.join([os.environ.get('PATH', ''), '/opt/homebrew/bin', '/usr/local/bin'])

    from cutaway.cli import main

    sys.exit(main())
