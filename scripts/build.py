"""What build.sh and build.ps1 run. packaging/about.py says what is built.

PyInstaller works in build/. A binary that says the right version, runs a few
commands and opens its window is moved to dist/, as NAME-VERSION-PLATFORM:

    (nothing), .exe or .app   the binary, for Linux and macOS, Windows, or a Mac application
    .tar.gz or .zip           the same, with its documents and on Linux an installer
    .sha256                   checksums of both
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import os
import re
import shutil
import subprocess
import sys
import tarfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BUILD, DIST = ROOT / 'build', ROOT / 'dist'
PLATFORM = {'win32': 'windows', 'darwin': 'macos'}.get(sys.platform, 'linux')


def about():
    """packaging/about.py, as a module."""
    spec = importlib.util.spec_from_file_location('about', ROOT / 'packaging' / 'about.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def fail(text: str) -> None:
    print(f'error: {text}', file=sys.stderr)
    raise SystemExit(1)


def run(*words, **more) -> None:
    code = subprocess.run([str(w) for w in words], cwd=ROOT, **more).returncode
    if code:
        fail(
            f'{Path(str(words[0])).name} {" ".join(str(w) for w in words[1:4])} stopped with {code}'
        )


def drop(path: Path) -> None:
    if path.is_dir() and not path.is_symlink():
        shutil.rmtree(path)
    else:
        path.unlink(missing_ok=True)


def built(app) -> Path:
    """What PyInstaller left, in build/out."""
    out = BUILD / 'out'
    for name in (f'{app.NAME}.app', f'{app.NAME}.exe', app.NAME):
        if (out / name).exists():
            return out / name
    fail(f'PyInstaller made nothing called {app.NAME}')


def starts(app, made: Path, version: str) -> None:
    """Runs it, and compares the version it gives."""
    binary = made / 'Contents' / 'MacOS' / app.NAME if made.suffix == '.app' else made
    said = BUILD / 'version.txt'
    with said.open('w') as f:
        code = subprocess.run(
            [str(binary), *app.VERSION_ARGS], stdout=f, stderr=subprocess.STDOUT, timeout=300
        ).returncode
    text = said.read_text(errors='replace').strip()
    if code or version not in text:
        fail(f'it was built, but says {text[-2000:]!r} and not {version}')


def works(app, made: Path) -> None:
    """Runs app.TRIES in an empty folder, then opens the window and closes it again."""
    binary = made / 'Contents' / 'MacOS' / app.NAME if made.suffix == '.app' else made
    tmp = BUILD / 'try'
    if tmp.exists():
        drop(tmp)
    tmp.mkdir()
    env = {**os.environ, app.HOME: str(tmp / 'home'), 'QT_QPA_PLATFORM': 'offscreen'}
    said = BUILD / 'tries.txt'
    for words in app.TRIES:
        words = [w.replace('{tmp}', str(tmp)) for w in words]
        with said.open('w') as f:
            code = subprocess.run(
                [str(binary), *words], stdout=f, stderr=subprocess.STDOUT, env=env, timeout=300
            ).returncode
        if code:
            fail(f'{" ".join(words)} stopped with {code}:\n{said.read_text(errors="replace")[-3000:]}')
    with said.open('w') as f:
        window = subprocess.Popen([str(binary)], stdout=f, stderr=subprocess.STDOUT, env=env)
        try:
            code = window.wait(25)
        except subprocess.TimeoutExpired:
            code = None
            if PLATFORM == 'windows':  # the process that unpacked it, and the one it started
                subprocess.run(['taskkill', '/F', '/T', '/PID', str(window.pid)], capture_output=True)
            else:
                window.terminate()
            window.wait(30)
    if code is not None:
        fail(f'the window closed with {code}:\n{said.read_text(errors="replace")[-3000:]}')


def clear_earlier(app) -> None:
    """Takes this platform's earlier files of this application out of dist/."""
    names = f'(?:{re.escape(app.NAME)}|{re.escape(app.COMMAND)})'
    ends = r'(?:\.app|\.exe|\.zip|\.tar\.gz|\.sha256)?'
    mine = re.compile(rf'{names}(?:-\d{{8}}-{PLATFORM}[\w-]*)?{ends}', re.I)
    for path in DIST.iterdir():
        if mine.fullmatch(path.name):
            drop(path)


def stage(app, made: Path, stem: str) -> Path:
    """The folder to archive: the binary under its own name, with what goes beside it."""
    folder = BUILD / 'package' / stem
    drop(folder.parent)
    folder.mkdir(parents=True)
    if made.suffix == '.app':
        shutil.copytree(made, folder / f'{app.NAME}.app', symlinks=True)
    else:
        shutil.copy2(made, folder / f'{app.COMMAND}{made.suffix}')
    for name in app.INCLUDE:
        src = ROOT / name
        if src.is_dir():
            shutil.copytree(src, folder / src.name)
        elif src.is_file():
            shutil.copy2(src, folder / src.name)
    if PLATFORM == 'linux':
        entry = [
            '[Desktop Entry]',
            'Type=Application',
            f'Name={app.NAME}',
            f'Comment={app.SUMMARY}',
            f'Exec=@COMMAND@ {app.OPENS}'.rstrip(),
            'Terminal=false',
            f'Categories={app.CATEGORIES}',
        ]
        if app.ICON and (ROOT / app.ICON).is_file():
            shutil.copy2(ROOT / app.ICON, folder / f'{app.ID}.png')
            entry.append(f'Icon={app.ID}')
        (folder / f'{app.ID}.desktop').write_text('\n'.join(entry) + '\n', encoding='utf-8')
        shutil.copy2(ROOT / 'packaging' / 'install.sh', folder / 'install.sh')
        (folder / 'install.sh').chmod(0o755)
    return folder


def nobody(info: tarfile.TarInfo) -> tarfile.TarInfo:
    """Leaves out who built it."""
    info.uid = info.gid = 0
    info.uname = info.gname = ''
    return info


def archive(folder: Path, stem: str) -> Path:
    if PLATFORM == 'linux' or (PLATFORM == 'macos' and not list(folder.glob('*.app'))):
        out = DIST / f'{stem}.tar.gz'
        with tarfile.open(out, 'w:gz') as t:
            t.add(folder, folder.name, filter=nobody)
        return out
    out = DIST / f'{stem}.zip'
    if PLATFORM == 'macos':
        run('ditto', '-c', '-k', '--keepParent', folder, out)
        return out
    with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as z:
        for path in sorted(folder.rglob('*')):
            z.write(path, path.relative_to(folder.parent))
    return out


def install(app, folder: Path, prefix: str) -> None:
    if PLATFORM == 'linux':
        run(
            'sh', folder / 'install.sh', *([Path(prefix).expanduser().absolute()] if prefix else [])
        )
        return
    if PLATFORM == 'windows':
        usual = Path(os.environ.get('LOCALAPPDATA', '~')) / 'Programs' / app.NAME
    else:
        usual = Path('~/Applications' if list(folder.glob('*.app')) else '~/.local/bin')
    where = Path(prefix or usual).expanduser().absolute()
    where.mkdir(parents=True, exist_ok=True)
    for path in (*folder.glob('*.app'), *folder.glob('*.exe'), folder / app.COMMAND):
        if path.exists():
            drop(where / path.name)
            shutil.copytree(
                path, where / path.name, symlinks=True
            ) if path.is_dir() else shutil.copy2(path, where / path.name)
            print(f'installed {where / path.name}')


def main() -> int:
    ap = argparse.ArgumentParser(description='Builds the application into dist/.')
    ap.add_argument('--deps', action='store_true', help='install what building needs first')
    ap.add_argument('--check', action='store_true', help='run the tests first')
    ap.add_argument('--clean', action='store_true', help='remove build/ and dist/ first')
    ap.add_argument(
        '--no-archive', action='store_true', help='leave out the archive and its checksum'
    )
    ap.add_argument('--install', action='store_true', help='and install it')
    ap.add_argument('--prefix', default='', help='the folder it is installed in')
    a = ap.parse_args()
    if sys.version_info < (3, 11):
        fail(f'Python 3.11 or later is needed; {sys.executable} is {sys.version.split()[0]}')
    if a.clean:
        drop(BUILD)
        drop(DIST)
    app = about()
    version = (ROOT / 'version').read_text().strip()
    if not re.fullmatch(r'\d{8}', version):
        fail(f'the version file says {version!r}, not YYYYMMDD')
    if a.deps:
        run(sys.executable, '-m', 'pip', 'install', *app.REQUIRES)
    missing = [
        m
        for m in ('PyInstaller', *app.MODULES, *(('pytest',) if a.check else ()))
        if importlib.util.find_spec(m) is None
    ]
    if missing:
        fail(f'{sys.executable} is missing {", ".join(missing)}. --deps installs them')
    if wrong := app.check():
        fail(wrong)
    if a.check:
        run(
            sys.executable, '-m', 'pytest', '-q', env={**os.environ, 'QT_QPA_PLATFORM': 'offscreen'}
        )

    stem = f'{app.NAME}-{version}-{PLATFORM}'
    print(f'building {stem} with {sys.executable}', flush=True)
    drop(BUILD / 'out')
    run(
        sys.executable,
        '-m',
        'PyInstaller',
        app.SPEC,
        '--noconfirm',
        '--clean',
        '--workpath',
        BUILD / 'work',
        '--distpath',
        BUILD / 'out',
        env={**os.environ, 'PYI_LOG_LEVEL': 'ERROR'},
    )
    made = built(app)
    starts(app, made, version)
    works(app, made)
    DIST.mkdir(exist_ok=True)
    clear_earlier(app)
    binary = DIST / f'{stem}{made.suffix}'
    shutil.move(made, binary)
    files = [binary]
    if not a.no_archive or a.install:
        folder = stage(app, binary, stem)
    if not a.no_archive:
        files.append(archive(folder, stem))
        sums = [
            f'{hashlib.sha256(f.read_bytes()).hexdigest()}  {f.name}' for f in files if f.is_file()
        ]
        (DIST / f'{stem}.sha256').write_text('\n'.join(sums) + '\n', encoding='utf-8')
        files.append(DIST / f'{stem}.sha256')
    for f in files:
        print(
            f'dist/{f.name}'
            + (
                f'  {f.stat().st_size / 1e6:.0f} MB'
                if f.is_file() and f.stat().st_size > 1e6
                else ''
            )
        )
    if a.install:
        install(app, folder, a.prefix)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
