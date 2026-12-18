'''--debug: everything the application does, written to a file the user can send, with credentials taken out.

Taken out before anything is written: passwords typed or given, values of environment variables whose
names mean a credential, passwords in addresses, tokens and keys in addresses, Authorization and Cookie
headers, Discord webhooks, private keys, and known token shapes. A taken-out value reads [hidden].
'''

from __future__ import annotations

import atexit
import datetime as dt
import logging
import os
import platform
import re
import subprocess
import sys
import threading
from pathlib import Path
from typing import Optional

log = logging.getLogger('debug')

HIDDEN = '[hidden]'
#: environment variable names that hold a credential
SECRET_NAME = re.compile(r'(PASS(WORD|WD|PHRASE)?|TOKEN|SECRET|API_?KEY|PRIVATE|CREDENTIAL|AUTH|WEBHOOK|SESSION|COOKIE)', re.I)
PATTERNS = [
    (re.compile(r'(?<=://)[^/\s:@]+:[^/\s@]+(?=@)'), HIDDEN),  # user:password@ in an address
    (re.compile(r'(?i)(?<=[?&;])((?:access_|refresh_|id_)?token|key|api_?key|secret|client_secret|password|passwd|pass|auth|sig|signature|code)=[^&\s"\'#]+'), r'\1=' + HIDDEN),
    (re.compile(r'(?i)\b(authorization|proxy-authorization|cookie|set-cookie|x-api-key)(\s*[:=]\s*)[^\r\n]+'), r'\1\2' + HIDDEN),
    (re.compile(r'(?i)\bbearer\s+[\w\-.~+/=]+'), 'Bearer ' + HIDDEN),
    (re.compile(r'(?i)(discord(?:app)?\.com/api/webhooks/\d+/)[\w\-]+'), r'\1' + HIDDEN),
    (re.compile(r'-----BEGIN [A-Z ]*PRIVATE KEY-----.*?-----END [A-Z ]*PRIVATE KEY-----', re.S), HIDDEN),
    (re.compile(r'\b(gh[pousr]_[A-Za-z0-9]{20,}|github_pat_\w{20,}|hf_[A-Za-z0-9]{20,}|xox[abpr]-[\w-]{10,}|AKIA[0-9A-Z]{16}|sk-[A-Za-z0-9_\-]{20,})\b'), HIDDEN),
    (re.compile(r'(?i)\b((?:[\w.-]*_)?(?:password|passwd|passphrase|secret|token|api_?key|webhook_url))(\s*[:=]\s*)(["\']?)(?!\[hidden\])[^\s"\'&,;]+\3'), r'\1\2\3' + HIDDEN + r'\3'),
]

_secrets: set[str] = set()
_lock = threading.Lock()
path: Optional[Path] = None


def secret(value) -> None:
    '''Never write ``value``: a password typed in, a token read from a file. Short values are left alone, since they would hide ordinary words.'''
    text = str(value or '')
    if len(text) >= 4:
        with _lock:
            _secrets.add(text)


def clean(text: str) -> str:
    '''``text`` with every credential replaced by [hidden].'''
    if not text:
        return text
    with _lock:
        known = sorted(_secrets, key=len, reverse=True)
    for value in known:
        text = text.replace(value, HIDDEN)
    for pattern, repl in PATTERNS:
        text = pattern.sub(repl, text)
    return text


def active() -> bool:
    return path is not None


def take(argv: list[str], env_prefix: str) -> tuple[list[str], Optional[str]]:
    '''Takes --debug or --debug=FILE out of ``argv``, wherever it is. ``$<APP>_DEBUG`` set to 1 or a file name does the same.'''
    rest, wanted = [], None
    for n, word in enumerate(argv):
        if word == '--':
            rest += argv[n:]
            break
        if word == '--debug':
            wanted = ''
        elif word.startswith('--debug='):
            wanted = word.split('=', 1)[1]
        else:
            rest.append(word)
    if wanted is None:
        given = os.environ.get(f'{env_prefix}_DEBUG', '').strip()
        if given and given.lower() not in ('0', 'no', 'false', 'off'):
            wanted = '' if given.lower() in ('1', 'yes', 'true', 'on') else given
    return rest, wanted


class _Cleaner(logging.Formatter):
    def format(self, record) -> str:
        return clean(super().format(record))


class _Tee:
    '''Copies what is printed into the log, as well as to the screen.'''

    def __init__(self, stream, name: str):
        self.stream, self.name, self.buf = stream, name, ''

    def write(self, text):
        n = self.stream.write(text) if self.stream else len(text)
        self.buf += text
        while '\n' in self.buf:
            line, self.buf = self.buf.split('\n', 1)
            log.debug('%s: %s', self.name, line)
        return n

    def flush(self):
        if self.stream:
            self.stream.flush()

    def __getattr__(self, name):
        return getattr(self.stream, name)


def default_file(folder: Path, slug: str) -> Path:
    return folder / 'logs' / f'{slug}-{dt.datetime.now():%Y%m%d-%H%M%S}.log'


def start(wanted: str, name: str, version: str, folder: Path, argv: list[str]) -> Path:
    '''Logs everything from now on to ``wanted``, or to a new file in ``folder``/logs. Says where on the error output, now and at the end.

    Commands it starts of its own log to the same file.
    '''
    global path
    prefix = name.upper()
    child = os.environ.get(f'{prefix}_DEBUG_CHILD') == '1'
    target = Path(wanted).expanduser() if wanted else default_file(folder, name.lower())
    target.parent.mkdir(parents=True, exist_ok=True)
    path = target.resolve()
    for key, value in os.environ.items():
        if SECRET_NAME.search(key):
            secret(value)
    handler = logging.FileHandler(path, encoding='utf-8')
    handler.setFormatter(_Cleaner('%(asctime)s.%(msecs)03d %(levelname)-7s %(threadName)s %(name)s: %(message)s', '%H:%M:%S'))
    root = logging.getLogger()
    root.addHandler(handler)
    root.setLevel(logging.DEBUG)
    logging.captureWarnings(True)
    for noisy in ('PIL', 'matplotlib', 'urllib3.connectionpool', 'asyncio', 'markdown_it'):
        logging.getLogger(noisy).setLevel(logging.INFO)
    log.info('%s %s, debug log %s', name, version, path)
    log.info('python %s on %s (%s), frozen: %s', sys.version.split()[0], platform.platform(), platform.machine(), getattr(sys, 'frozen', False))
    log.info('command: %s', ' '.join([name.lower(), *argv]))
    log.info('folder: %s', os.getcwd())
    log.info('environment: %s', ', '.join(f'{k}={HIDDEN if SECRET_NAME.search(k) else v}' for k, v in sorted(os.environ.items())
                                           if k.startswith((name.upper(), 'QT_', 'XDG_', 'LANG', 'LC_', 'PATH', 'HOME', 'DISPLAY', 'WAYLAND', 'PYTHON', 'CUDA', 'HF_'))))
    sys.stdout = _Tee(sys.stdout, 'out')
    sys.stderr = _Tee(sys.stderr, 'err')
    _hooks()
    _subprocesses()
    _web()
    os.environ[f'{prefix}_DEBUG'] = str(path)
    os.environ[f'{prefix}_DEBUG_CHILD'] = '1'
    if child:
        atexit.register(lambda: log.info('finished'))
        return path
    print(f'{name}: writing a debug log to {path}', file=sys.__stderr__)
    atexit.register(lambda: (log.info('finished'), print(f'{name}: debug log written to {path}', file=sys.__stderr__)))
    return path


def _hooks() -> None:
    before = sys.excepthook

    def unhandled(kind, value, tb):
        log.critical('unhandled error', exc_info=(kind, value, tb))
        before(kind, value, tb)

    sys.excepthook = unhandled
    threading.excepthook = lambda a: log.critical('unhandled error in %s', a.thread and a.thread.name, exc_info=(a.exc_type, a.exc_value, a.exc_traceback))


def _subprocesses() -> None:
    init, wait = subprocess.Popen.__init__, subprocess.Popen.wait

    def started(self, args, *a, **k):
        init(self, args, *a, **k)
        shown = args if isinstance(args, str) else ' '.join(str(x) for x in args)
        log.debug('run [%s] %s (in %s)', self.pid, shown, k.get('cwd') or '.')

    def waited(self, *a, **k):
        code = wait(self, *a, **k)
        log.debug('run [%s] ended with %s', self.pid, code)
        return code

    subprocess.Popen.__init__ = started
    subprocess.Popen.wait = waited


def _web() -> None:
    import urllib.request

    opener = urllib.request.OpenerDirector.open

    def opened(self, fullurl, *a, **k):
        url = fullurl if isinstance(fullurl, str) else fullurl.full_url
        method = 'GET' if isinstance(fullurl, str) else fullurl.get_method()
        log.debug('web %s %s', method, url)
        try:
            reply = opener(self, fullurl, *a, **k)
        except Exception as exc:
            log.debug('web %s %s failed: %s', method, url, exc)
            raise
        log.debug('web %s %s -> %s', method, url, getattr(reply, 'status', '?'))
        return reply

    urllib.request.OpenerDirector.open = opened


def watch_window(app) -> None:
    '''Logs Qt's own messages, buttons pressed, menu choices and windows shown. Never what is typed.'''
    if not active() or getattr(app, '_debug_watcher', None) is not None:
        return
    from PySide6.QtCore import QEvent, QObject, QtMsgType, qInstallMessageHandler
    from PySide6.QtWidgets import QAbstractButton, QDialog, QMainWindow, QMenu, QTabBar

    levels = {QtMsgType.QtDebugMsg: logging.DEBUG, QtMsgType.QtInfoMsg: logging.INFO, QtMsgType.QtWarningMsg: logging.WARNING,
              QtMsgType.QtCriticalMsg: logging.ERROR, QtMsgType.QtFatalMsg: logging.CRITICAL}
    qt = logging.getLogger('qt')
    qInstallMessageHandler(lambda kind, _ctx, text: qt.log(levels.get(kind, logging.INFO), text))
    ui = logging.getLogger('window')

    def named(w) -> str:
        text = getattr(w, 'text', lambda: '')() or w.toolTip() or w.objectName() or type(w).__name__
        return text.replace('&', '')

    class Watcher(QObject):
        def eventFilter(self, obj, event):  # noqa: N802
            kind = event.type()
            if kind == QEvent.MouseButtonRelease and isinstance(obj, QAbstractButton) and obj.isEnabled():
                ui.debug('pressed %r', named(obj))
            elif kind == QEvent.MouseButtonRelease and isinstance(obj, QMenu):
                action = obj.actionAt(event.position().toPoint())
                if action is not None and action.isEnabled() and not action.menu():
                    ui.debug('menu %r', action.text().replace('&', ''))
            elif kind == QEvent.MouseButtonRelease and isinstance(obj, QTabBar):
                ui.debug('tab %r', obj.tabText(obj.tabAt(event.position().toPoint())))
            elif kind == QEvent.Show and isinstance(obj, (QDialog, QMainWindow)):
                ui.debug('shown %s %r', type(obj).__name__, obj.windowTitle())
            elif kind == QEvent.Hide and isinstance(obj, QDialog):
                ui.debug('closed %r', obj.windowTitle())
            return False

    app._debug_watcher = Watcher(app)
    app.installEventFilter(app._debug_watcher)
    app.aboutToQuit.connect(lambda: ui.debug('quit'))
