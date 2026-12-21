'''Long work: Cutaway's own commands, one at a time, with what they print.'''

from __future__ import annotations

import os
import re
import sys
from pathlib import Path
from typing import Callable, Optional

from PySide6.QtCore import QObject, QProcess, QProcessEnvironment, Signal


def roots() -> list[str]:
    '''The folders this copy of the program and the shared kit are imported from.'''
    import indevlin.appkit
    import indevlin.conduits

    return list(dict.fromkeys(str(Path(m).resolve().parents[2]) for m in (__file__, indevlin.appkit.__file__, indevlin.conduits.__file__)))


def command() -> list[str]:
    '''How to run this same copy of the program.'''
    if getattr(sys, 'frozen', False):
        return [sys.executable]
    return [sys.executable, '-u', '-m', __package__.split('.')[0]]


class Jobs(QObject):
    line = Signal(str)
    changed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.waiting: list[tuple[str, list[str], Optional[Callable]]] = []
        self.process: Optional[QProcess] = None
        self.title = ''
        self.progress = ''

    def run(self, title: str, args: list[str], done: Optional[Callable[[bool], None]] = None) -> None:
        '''done(ok) is called when the command has finished.'''
        self.waiting.append((title, args, done))
        self.next()

    def next(self) -> None:
        if self.process is not None or not self.waiting:
            self.changed.emit()
            return
        self.title, args, done = self.waiting.pop(0)
        self.progress = ''
        p = self.process = QProcess(self)
        env = QProcessEnvironment.systemEnvironment()
        env.insert('PYTHONPATH', os.pathsep.join([*roots(), *filter(None, [env.value('PYTHONPATH')])]))
        env.insert('PYTHONIOENCODING', 'utf-8')
        p.setProcessEnvironment(env)
        p.setProcessChannelMode(QProcess.MergedChannels)
        p.readyReadStandardOutput.connect(lambda: self.read(p))
        p.finished.connect(lambda code, _status: self.finished(p, code == 0, done))
        p.errorOccurred.connect(lambda e: self.finished(p, False, done) if e == QProcess.FailedToStart else None)
        self.line.emit(f'── {self.title}')
        argv = [*command(), *args]
        p.start(argv[0], argv[1:])
        self.changed.emit()

    def read(self, p: QProcess) -> None:
        for text in bytes(p.readAllStandardOutput()).decode('utf-8', 'replace').splitlines():
            m = re.match(r'\s*(\d+)/(\d+) ', text)
            if m:
                self.progress = f'{m.group(1)} of {m.group(2)}'
                self.changed.emit()
            self.line.emit(text)

    def finished(self, p: QProcess, ok: bool, done) -> None:
        if p is not self.process:
            return
        self.read(p)
        self.process = None
        p.deleteLater()
        self.line.emit(f'── {self.title}: ' + ('done' if ok else 'stopped'))
        if done:
            done(ok)
        self.next()

    def stop(self) -> None:
        self.waiting.clear()
        if self.process is not None:
            self.process.terminate()
            if not self.process.waitForFinished(3000):
                self.process.kill()

    @property
    def busy(self) -> bool:
        return self.process is not None
