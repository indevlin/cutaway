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

    from cutaway.cli import main

    sys.exit(main())
