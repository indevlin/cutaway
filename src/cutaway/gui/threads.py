'''Work off the window's thread. Results and lines come back on it.'''

from __future__ import annotations

import threading
from typing import Callable, Optional

from PySide6.QtCore import QObject, Qt, Signal

from .. import debuglog


class Job(QObject):
    line = Signal(str)
    done = Signal(object)
    _asked = Signal(object)

    def __init__(self, parent: QObject, fn: Callable, on_line: Optional[Callable] = None, on_done: Optional[Callable] = None):
        super().__init__()
        self.owner, self.fn = parent, fn
        # Slots of this object, so that Qt queues them to the thread it lives in.
        self.on_line, self.on_done = on_line, on_done
        self.line.connect(self._line, Qt.QueuedConnection)
        self.done.connect(self._done, Qt.QueuedConnection)
        self._asked.connect(self._answer, Qt.QueuedConnection)
        self.alive = True
        parent.destroyed.connect(self._gone)
        RUNNING.add(self)

    def _gone(self, *_) -> None:
        self.alive = False

    def _line(self, text: str) -> None:
        if self.alive and self.on_line:
            self.on_line(text)

    def _done(self, result) -> None:
        RUNNING.discard(self)
        if self.alive and self.on_done:
            self.on_done(result)

    def _answer(self, request) -> None:
        ask, question, secret, box, ready = request
        try:
            box.append(ask(question, secret) if self.alive else None)
        finally:
            ready.set()

    def ask_with(self, ask: Callable) -> Callable:
        '''``ask(question, secret)`` for use in the job: shown on the window's thread, and waited for.'''

        def question(text: str, secret: bool):
            box, ready = [], threading.Event()
            self._asked.emit((ask, text, secret, box, ready))
            ready.wait()
            got = box[0] if box else None
            if secret:
                debuglog.secret(got)
            return got

        return question

    def run(self) -> None:
        try:
            result = self.fn(self)
        except (Exception, SystemExit) as exc:
            result = exc
        try:
            self.done.emit(result)
        except RuntimeError:  # the application has gone
            pass


RUNNING: set[Job] = set()


def start(parent: QObject, fn: Callable[[Job], object], on_line: Optional[Callable] = None, on_done: Optional[Callable] = None) -> Job:
    '''Runs ``fn(job)``; ``on_done`` gets what it returned, or the exception it raised.'''
    job = Job(parent, fn, on_line, on_done)
    threading.Thread(target=job.run, daemon=True).start()
    return job


def wait(milliseconds: int = 10000) -> bool:
    '''Runs the event loop until every job is done.'''
    from PySide6.QtCore import QDeadlineTimer
    from PySide6.QtWidgets import QApplication

    end = QDeadlineTimer(milliseconds)
    while RUNNING and not end.hasExpired():
        QApplication.processEvents()
        threading.Event().wait(0.005)
    QApplication.processEvents()
    return not RUNNING
