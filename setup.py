'''Puts the documentation and the version file inside the installed package.'''

import shutil
from pathlib import Path

from setuptools import setup
from setuptools.command.build_py import build_py

HERE = Path(__file__).resolve().parent


class WithDocs(build_py):
    def run(self):
        super().run()
        if not self.editable_mode:
            target = Path(self.build_lib) / 'cutaway'
            shutil.copytree(HERE / 'docs', target / 'docs', dirs_exist_ok=True)
            shutil.copy2(HERE / 'version', target / 'version')


setup(cmdclass={'build_py': WithDocs})
