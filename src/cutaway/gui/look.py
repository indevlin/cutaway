'''Cutaway's look: the shared stylesheet in Cutaway's colours, dark first, so that pictures are judged against something neutral.'''

from __future__ import annotations

from indevlin.appkit.gui import style

from ..identity import app

DARK = dict(
    INK='#e9eeec', MUTED='#a9b8b4', ACCENT='#f5a43a', ON_ACCENT='#17201f', ACCENT_HOVER='#ffb65a', ACCENT_SOFT='#54431f',
    PAGE='#1d2423', SIDEBAR='#161c1b', SURFACE='#283331', FIELD='#161c1b', CARD='#161c1b', LINE='#3a4947',
    HOVER='#283331', NAV_HOVER='#283331', BAR='#161c1b', BAR_HOVER='#283331', HEADER='#161c1b', HEADER_INK='#a9b8b4',
    SELECT='#f5a43a', SELECT_INK='#17201f', DANGER='#ff8f80', GOOD='#8fd6a2', DISABLED='#6b7a76', PLACEHOLDER='#7d8d89',
    SCROLL='#4b5c59', SCROLL_HOVER='#62756f', TIP_INK='#1d2423',
)
LIGHT = dict(
    INK='#1b2423', MUTED='#4f5e5a', ACCENT='#9a5600', ON_ACCENT='#ffffff', ACCENT_HOVER='#b26500', ACCENT_SOFT='#f6dfb8',
    PAGE='#f3f5f4', SIDEBAR='#e7ecea', SURFACE='#ffffff', FIELD='#e7ecea', CARD='#e7ecea', LINE='#c4cfcc',
    HOVER='#ffffff', NAV_HOVER='#ffffff', BAR='#e7ecea', BAR_HOVER='#ffffff', HEADER='#e7ecea', HEADER_INK='#4f5e5a',
    SELECT='#9a5600', SELECT_INK='#ffffff', DANGER='#b3261e', GOOD='#1e6b3a', DISABLED='#8c9a96', PLACEHOLDER='#7a8884',
    SCROLL='#b3bfbc', SCROLL_HOVER='#94a3a0', TIP_INK='#f3f5f4',
)

style.use(light=LIGHT, dark=DARK, default='dark', icon_size=18)


def start(argv: list[str]):
    '''The application object, with this look. Call it before importing the window, which reads the colours as it loads.'''
    return style.start(argv, app())
