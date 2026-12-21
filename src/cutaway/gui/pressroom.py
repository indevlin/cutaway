'''Scene > Export to Pressroom site: which site, remembered for each project, then
`cutaway pressroom` runs as a job.'''

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Optional

from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QButtonGroup, QCheckBox, QDialog, QDialogButtonBox, QFileDialog, QLabel, QLineEdit, QPushButton, QRadioButton, QVBoxLayout

from indevlin.conduits.cutaway import commands as cutaway
from indevlin.conduits.pressroom import commands

from .. import NAME
from ..identity import ORG
from .widgets import hbox, warn


def settings() -> QSettings:
    return QSettings(ORG, NAME)


def is_site(folder: Path) -> bool:
    return (folder / 'site.toml').is_file() or (folder / 'site' / 'site.toml').is_file()


def program() -> str:
    '''The pressroom program: as chosen before, else the one on PATH, else where it installs.'''
    from indevlin.appkit import programs

    from .. import config

    return programs.find(commands.PROGRAM, config.home(), str(settings().value('pressroom_program', '') or ''))


def ask(parent, project: Path, scene: Optional[Path]) -> Optional[list[str]]:
    '''The arguments for cutaway, or None when cancelled.'''
    s = settings()
    key = f'pressroom_site/{project}'
    d = QDialog(parent)
    d.setWindowTitle('Export to Pressroom site')
    lay = QVBoxLayout(d)
    lay.addWidget(QLabel('Pressroom makes or updates a page for each scene, and for the cast.'))
    site = QLineEdit(str(s.value(key, '') or ''))
    site.setPlaceholderText("the site's folder")

    def browse_site() -> None:
        got = QFileDialog.getExistingDirectory(d, 'The Pressroom site', site.text() or str(Path.home()))
        if got:
            site.setText(got)

    lay.addLayout(hbox(QLabel('Site'), site, QPushButton('Choose…', clicked=browse_site)))
    prog = QLineEdit(program())
    prog.setPlaceholderText('pressroom was not found')

    def browse_program() -> None:
        got, _ = QFileDialog.getOpenFileName(d, 'The pressroom program')
        if got:
            prog.setText(got)

    lay.addLayout(hbox(QLabel('Program'), prog, QPushButton('Choose…', clicked=browse_program)))
    one = QRadioButton(f'This scene: {scene.name}' if scene else 'This scene')
    every = QRadioButton(f'Every scene of {project.name}')
    group = QButtonGroup(d)
    for b in (one, every):
        group.addButton(b)
    one.setEnabled(scene is not None)
    (one if scene else every).setChecked(True)
    lay.addWidget(one)
    lay.addWidget(every)
    film = QCheckBox('With no address yet, put the film itself in the page')
    refresh = QCheckBox('Take the title, description, cast and transcript again')
    lay.addWidget(film)
    lay.addWidget(refresh)
    buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
    buttons.button(QDialogButtonBox.Ok).setText('Export')
    buttons.accepted.connect(d.accept)
    buttons.rejected.connect(d.reject)
    lay.addWidget(buttons)
    while True:
        if d.exec() != QDialog.Accepted:
            return None
        folder = Path(site.text().strip()).expanduser()
        if not site.text().strip() or not is_site(folder):
            warn(d, 'Not a site', f'{folder} has no site.toml. Choose the folder Pressroom made the site in.')
            continue
        if not prog.text().strip():
            warn(d, 'Where is Pressroom?', 'Install Pressroom, or choose where its program is.')
            continue
        break
    s.setValue(key, str(folder))
    if prog.text().strip() != (shutil.which('pressroom') or ''):
        s.setValue('pressroom_program', prog.text().strip())
    what = str(scene) if one.isChecked() and scene else str(project)
    return cutaway.to_pressroom(what, folder, prog.text().strip(), film.isChecked(), refresh.isChecked())
