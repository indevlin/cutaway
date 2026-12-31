import pytest

from cutaway.camera import keyed, matrix, place
from cutaway.director import split, subtitles, timeline
from cutaway.model import SceneError, View

LONG = 'This one goes on for a good while, because she has a lot to say about it. And then she says some more, at length, until the glass is clean.'
TALK = '  - name: chat\n    talk: [wide, ada, bob, ada2, table]\n    lines:\n'


def views(tl):
    return [c.view.name for c in tl.cuts]


def test_lines_follow_each_other_and_set_the_length(studio):
    tl = timeline(studio('  - name: a\n    view: ada\n    lines:\n      - ada: Hello there.\n      - pause: 1\n      - bob: Hi.\n'))
    a, b = tl.spoken
    assert a.start == pytest.approx(0.4) and b.start == pytest.approx(a.end + 1)
    assert tl.end == pytest.approx(b.end + 0.5, abs=0.06)


def test_a_voice_sets_a_lines_length_and_stretches_a_fixed_part(studio):
    ep = studio('  - name: a\n    view: ada\n    for: 3\n    lines:\n      - ada: Hello.\n        at: 1\n        for: 1\n')
    assert timeline(ep).end == 3
    tl = timeline(ep, lambda line: ('x.wav', 4.0))
    assert tl.spoken[0].end == 5 and 5 < tl.end < 5.3


def test_talk_cuts_to_the_speaker_and_never_to_the_same_view(studio):
    tl = timeline(studio(TALK + '      - bob: One two three.\n      - ada: Four five six.\n      - bob: Seven eight nine.\n      - ada: Ten.\n'))
    v = views(tl)
    assert v[0] == 'wide' and all(a != b for a, b in zip(v, v[1:]))
    for s in tl.spoken[1:]:
        cut = next(c for c in tl.cuts if c.start <= s.start + 0.15 < c.end)
        assert s.line.who in cut.view.who
    assert tl.cuts[0].start == 0 and tl.cuts[-1].end == tl.end
    assert all(a.end == b.start for a, b in zip(tl.cuts, tl.cuts[1:]))


def test_a_talking_face_is_not_held_for_long(studio):
    ep = studio(TALK + f'      - ada: "{LONG}"\n      - bob: "{LONG}"\n')
    tl = timeline(ep)
    for s, most in ((tl.spoken[0], 2.8 + 1.1), (tl.spoken[1], 5.5 + 1.1)):
        alone = [c for c in tl.cuts if c.view.who == (s.line.who,) and c.start < s.end and c.end > s.start]
        assert alone and all(min(c.end, s.end) - max(c.start, s.start) <= most + 0.2 for c in alone)
    assert timeline(ep).cuts == tl.cuts


def test_cuts_asked_for_are_made(studio):
    tl = timeline(studio(TALK + '      - ada: Look at this.\n        view: table\n      - cut: bob\n        for: 2\n      - ada: See?\n'))
    assert views(tl)[:2] == ['table', 'bob'] and tl.cuts[1].length == pytest.approx(1.9, abs=0.15)


def test_one_view_is_enough(studio):
    tl = timeline(studio(f'  - name: chat\n    talk: [ada]\n    lines:\n      - ada: "{LONG}"\n'))
    assert views(tl) == ['ada']


def test_captions_break_at_sentences():
    assert split('Short.') == ['Short.']
    parts = split(LONG)
    assert len(parts) > 1 and ' '.join(parts) == LONG and max(map(len, parts)) <= 80
    assert max(map(len, split('word ' * 60))) <= 80


def test_subtitles(studio):
    ep = studio(f'  - name: a\n    view: ada\n    lines:\n      - ada: "{LONG}"\n      - "*": Doors closing.\n')
    text = subtitles(ep, timeline(ep))
    assert text.startswith('1\n00:00:00,400 --> ') and 'Ada: This one' in text and '\nDoors closing.\n' in text


def test_keys():
    assert keyed([[1, 0], [3, 10]], 0) == 0 and keyed([[1, 0], [3, 10]], 2) == 5 and keyed([[1, 0], [3, 10]], 9) == 10
    assert keyed([['end-1', 1], ['end', 0]], 9, 10) == 1 and keyed([['end-1', 1], ['end', 0]], 10, 10) == 0


def test_the_camera_stays_inside_the_picture():
    for focus in ((0, 0), (100, 100), (50, 0)):
        for roll in (0, 8):
            m = matrix((1080, 1920), (1920, 1080), *focus, 1.6, roll)
            import cv2
            import numpy as np

            back = cv2.invertAffineTransform(m)
            corners = np.array([[0, 0, 1], [1920, 0, 1], [0, 1080, 1], [1920, 1080, 1]]) @ back.T
            assert corners.min() > -1 and corners[:, 0].max() < 1921 and corners[:, 1].max() < 1081


def test_moves_change_the_framing():
    for move in ('push', 'pull', 'pan-left', 'tilt-up', 'drift', 'snap', [[0, {'zoom': 1}], [2, {'focus': [20, 30], 'zoom': 2}]]):
        v = View(shot='x', zoom=2, move=move)
        assert place(v, 0, 4) != place(v, 4, 4)
    assert place(View(shot='x', move='hold'), 0, 4) == place(View(shot='x', move='hold'), 4, 4)


@pytest.mark.parametrize('parts, says', [
    ('  - name: a\n    view: nope\n    for: 1\n', 'no view named'),
    ('  - name: a\n    view: ada\n    lines:\n      - zed: Hi\n', 'nobody in the cast'),
    ('  - name: a\n    view: ada\n    colour: red\n', 'unknown colour'),
    ('  - name: a\n    for: 1\n', 'one of view, talk or card'),
    ('  - {name: a, card: black, for: 1}\n  - {name: a, card: black, for: 1}\n', 'two parts'),
    ('  - name: a\n    view: ada\n    lines:\n      - {ada: …Where?, at: 1}\n', 'line 13.*Dialogue'),
    ('  - {name: a, card: black}\n', 'no length'),
])
def test_mistakes_are_explained(studio, parts, says):
    with pytest.raises(SceneError, match=says):
        timeline(studio(parts))


def test_times_can_count_from_the_end(studio):
    ep = studio(
        '  - name: a\n    view: ada\n    lines:\n      - ada: Hello there.\n      - sound: thump\n        at: end-0.5\n'
        '    sounds:\n      - {name: whoosh, at: end}\n'
        '  - name: b\n    view: bob\n    for: 4\n    lines:\n      - bob: Last word.\n        at: end-1.5\n'
    )
    tl = timeline(ep)
    (a, a0, a1), (b, b0, b1) = tl.parts
    thump, whoosh = sorted(tl.heard, key=lambda h: h.sound.name)
    assert thump.start == pytest.approx(a1 - 0.5) and whoosh.start == pytest.approx(a1)
    assert tl.spoken[1].start == pytest.approx(b0 + 2.5)


@pytest.mark.parametrize('parts, says', [
    ('  - name: a\n    view: ada\n    lines:\n      - ada: Hi.\n        at: end-1\n', 'needs the part to have for'),
    ('  - name: a\n    view: ada\n    for: 2\n    sounds:\n      - {name: thump, at: soon}\n', 'is not a time'),
])
def test_times_from_the_end_are_explained(studio, parts, says):
    with pytest.raises(SceneError, match=says):
        timeline(studio(parts))
