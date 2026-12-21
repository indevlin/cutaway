'''The application's name and every string derived from it. Nothing else spells it out.'''

NAME = 'Cutaway'
SLUG = 'cutaway'
ENV_PREFIX = SLUG.upper()
ORG = 'Indevlin'


def app():
    '''Who Cutaway is, to the window and the debug log.'''
    from indevlin.appkit import App

    from . import __version__
    from .legal import DISCLAIMER

    return App(NAME, __version__, org=ORG, env=ENV_PREFIX, app_id=f'com.indevlin.{SLUG}', about='Films made from still pictures.', disclaimer=DISCLAIMER)
