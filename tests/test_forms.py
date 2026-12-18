"""What the window's forms write, without the window."""

import re
from pathlib import Path

import yaml

from cutaway import forms

DOCS = Path(__file__).resolve().parent.parent / 'docs'


def test_every_example_in_the_docs_is_written_back_the_same():
    n = 0
    for md in sorted(DOCS.glob('*.md')):
        for block in re.findall(r'```yaml\n(.*?)```', md.read_text(encoding='utf-8'), re.S):
            data = yaml.safe_load(block)
            if isinstance(data, dict):
                assert yaml.safe_load(forms.dump(data)) == data, md.name
                n += 1
    assert n > 10


def test_it_reads_like_a_person_wrote_it():
    data = {
        'title': 'Low tide',
        'views': {'hana': {'shot': 'hana_front', 'who': 'hana', 'focus': [45, 50], 'zoom': 1.7}},
        'parts': [
            {
                'name': 'first',
                'view': 'hana',
                'lines': [{'hana (annoyed)': 'Feet: off the desk.', 'say': 'Feet off.'}, {'pause': 1.5}],
                'sounds': [{'name': 'thump', 'at': 2.7}],
            }
        ],
    }
    assert forms.dump(data) == (
        'title: Low tide\n\nviews:\n  hana: {shot: hana_front, who: hana, focus: [45, 50], zoom: 1.7}\n\nparts:\n'
        "  - name: first\n    view: hana\n    lines:\n      - hana (annoyed): 'Feet: off the desk.'\n        say: Feet off.\n"
        '      - pause: 1.5\n    sounds: [{name: thump, at: 2.7}]\n'
    )


def test_words_that_mean_something_to_yaml_are_quoted():
    for text in ('yes', 'Whose cat is this?', 'a, b', '{x}', '#1', 'two\nlines', "it's", '10:30', ''):
        data = {'cards': {'thumb': {'text': text}}, 'tags': [text]}
        assert yaml.safe_load(forms.dump(data)) == data


def test_comments_are_counted_and_words_with_a_hash_are_not():
    assert forms.comments('a: 1 # one\nb: \'x # y\'\n# two\nc: "#z"\nd: a#b\n') == 2
    assert forms.comments('a: [') == 0


def test_new_settings_go_where_the_form_has_them():
    keys = forms.SCENE.keys()
    got = forms.ordered(['title', 'parts'], keys, {'title': 'T', 'parts': [], 'views': {}, 'number': 2, 'odd': 1})
    assert list(got) == ['title', 'number', 'views', 'parts', 'odd']


def test_lines_pauses_cuts_and_sounds_are_told_apart():
    kinds = {forms.LINE.kind_of(v).name for v in ({'hana': 'Hi'}, {'pause': 1}, {'cut': 'cat', 'for': 2}, {'sound': 'glass'})}
    assert kinds == {'Line', 'Pause', 'Cut', 'Sound'}
    line = forms.LINE.kinds[0].node
    form = line.to_form({'hana (annoyed)': 'Feet off.', 'take': 1})
    assert form == {'who': 'hana', 'mood': 'annoyed', 'text': 'Feet off.', 'take': 1}
    assert line.from_form(form) == {'hana (annoyed)': 'Feet off.', 'take': 1}
    assert forms.line_summary({'hana (annoyed)': 'Feet off.'}, 0) == 'hana (annoyed): Feet off.'
    assert forms.part_summary('series', 0) == '1. series card'


def test_the_dropdowns_list_what_the_project_has(studio):
    ep = studio('  - {name: one, view: ada, lines: [{ada: Hello}]}\n')
    data = yaml.safe_load(ep.path.read_text())
    known = forms.Known(ep.project_dir, ep.path.parent, lambda: data)
    assert {'ada', 'bob'} <= set(known.options('cast')) and '*' in known.options('speakers')
    assert {'wide', 'ada', 'table'} <= set(known.options('views'))
    assert known.options('cards')[0] == 'black' and 'title' in known.options('cards')
    assert {'ada_shot', 'bob_shot', 'wide_shot'} <= set(known.options('shots'))
    assert 'thump' in known.options('sounds') and 'none' in known.options('rooms') and 'push' in known.options('moves')
    assert 'youtube' in known.options('targets') and 'neon' in known.options('styles') and 'wake' in known.options('effects')
    assert 'text' in known.style_vars('plain') and known.style_vars('nothing') == {}
