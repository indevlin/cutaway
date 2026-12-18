'''Where voices are cast from, and telling them apart.'''

import json

import numpy as np
import pytest
import yaml

from cutaway import casting, config, sound, voices
from cutaway.casting import CastingError
from cutaway.cli import main
from cutaway.voices import Voice, VoiceError

TEXT = 'Evening, Commander. Mind the stool, it leans a bit.'


@pytest.fixture
def show(studio, tmp_path):
    '''show(who, **voice.yaml) -> Voice, in the project.'''
    ep = studio('  - {name: one, view: ada, for: 1}\n')
    config.store('root', str(tmp_path / 'work'))

    def voice(who='ada', **data):
        folder = ep.project_dir / 'voices' / who
        folder.mkdir(parents=True, exist_ok=True)
        (folder / 'voice.yaml').write_text(yaml.safe_dump({'description': f'{who}, about fifty.', 'moods': {'calm': {'text': TEXT}, 'cross': {'text': 'Get off my lawn, I said.'}}, **data}))
        return Voice(folder)

    return voice


def test_pitch_is_measured():
    t = np.arange(48000 * 2) / 48000
    for hz in (90, 140, 185, 240):
        speech = sum(np.sin(2 * np.pi * hz * k * t) / k for k in range(1, 9)) * (0.6 + 0.4 * np.sin(2 * np.pi * 3 * t))
        noise = np.random.default_rng(1).normal(0, 0.05, len(t))
        assert casting.pitch(speech + noise, 48000) == pytest.approx(hz, rel=0.03)
    assert casting.pitch(np.random.default_rng(1).normal(0, 0.1, 48000), 48000) == 0 and casting.pitch(np.zeros(100), 48000) == 0


def test_the_other_model_designs_and_the_first_still_speaks(show, speech_model):
    v = show()
    done = voices.audition(v, 'calm', TEXT, 2, 1, source='voxcpm')
    assert [d['made'] for d in done] == ['voxcpm', 'voxcpm'] and json.loads(speech_model.read_text()) == 'openbmb/VoxCPM2 cpu'
    voices.keep(v, 'calm', '2')
    assert Voice(v.folder).moods['calm']['made'] == 'voxcpm'
    voices.audition(v, 'cross', 'Off my lawn, please.', 1, 1)
    assert 'Base' in speech_model.read_text().splitlines()[-1]
    voices.audition(v, 'cross', 'Off my lawn, please.', 1, 1, style='Cross.')
    assert 'openbmb/VoxCPM2 cpu' in speech_model.read_text().splitlines()[-2], 'acting uses the model that made the voice'


def test_voice_yaml_can_say_where_from(show, speech_model, library):
    assert voices.audition(show('ada', **{'from': 'voxcpm'}), 'calm', TEXT, 1, 1)[0]['made'] == 'voxcpm'
    assert voices.audition(show('bob', **{'from': 'donated:1dd0'}), 'calm', TEXT, 1, 1)[0]['made'] == 'donated:1dd0'
    assert voices.audition(show('cat', description='A (retired) judge.'), 'calm', TEXT, 1, 1, source='voxcpm')


def test_too_little_gpu_memory_falls_back(show, speech_model, monkeypatch):
    monkeypatch.setenv('STUB_SMALL_GPU', '1')
    assert len(voices.run_worker('design_voxcpm', [{'text': TEXT, 'instruct': 'Anyone.', 'language': 'English', 'seed': n, 'out': str(speech_model.parent / f'{n}.wav')} for n in (1, 2)], designer='voxcpm')) == 2
    assert [json.loads(x).split()[-1] for x in speech_model.read_text().splitlines()] == ['cuda', 'cpu']


def test_casting_from_recordings(show, speech_model, library):
    v = show()
    first, second = (voices.audition(v, 'calm', TEXT, 3, n, source='donated') for n in (1, 2))
    assert len({d['made'] for d in first + second}) == 6, 'nobody is heard twice'
    with pytest.raises(CastingError, match='that is everyone: 6'):
        voices.audition(v, 'calm', TEXT, 3, 3, source='donated')
    assert len(voices.candidates(v, 'calm')) == 3, 'a failed try loses nothing'
    low = voices.audition(v, 'calm', TEXT, 6 - 4, 1, source='donated', pitch='low')
    assert {d['made'] for d in low} == {'donated:1410', 'donated:1dd0'} and all(d['match'] > 0.99 for d in low)
    words = json.loads((library / 'words.json').read_text())
    assert len(words) == 6 and set(words.values()) == {'4 seconds of words.'}
    voices.keep(v, 'calm', '1')
    v = Voice(v.folder)
    assert v.moods['calm'] == {'text': TEXT, 'made': low[0]['made']}
    with pytest.raises(VoiceError, match='no description to act from'):
        voices.audition(v, 'cross', 'x', 1, 1, style='Cross.')
    assert voices.audition(v, 'cross', 'Off my lawn, please.', 1, 1)
    with pytest.raises(VoiceError, match='only calm'):
        voices.audition(v, 'cross', 'x', 1, 1, source='donated')


def test_accents(show, speech_model, library, capsys):
    found = casting.people('accents', accent='american', sex='woman')
    assert [(p.id, p.place, p.age) for p in found] == [('p308', 'Alabama', 18)] and found[0].path.name == 'p308_023_enhanced.wav'
    assert found[0].pitch == pytest.approx(210, abs=3) and found[0].about.startswith('American (Alabama), woman, 18, 2')
    with pytest.raises(CastingError, match='no accent'):
        casting.people('accents', accent='Martian')
    with pytest.raises(CastingError, match='nobody wrote them down'):
        casting.people('donated', accent='Indian')
    show()
    assert main(['voice', 'audition', 'ada', '--project', 'show', '--from', 'accents', '--accent', 'Indian', '--count', '2']) == 0
    assert 'accents:p248 (Indian, woman, 23, ' in capsys.readouterr().out
    assert main(['voice', 'keep', 'ada', 'calm', '1', '--project', 'show']) == 0 and 'needs a credit' in capsys.readouterr().err
    assert main(['voice', 'list', '--project', 'show']) == 0 and 'credit: CSTR VCTK' in capsys.readouterr().out
    assert main(['voice', 'people', 'accents', '--pitch', '180-215']) == 0
    assert [x.split()[0] for x in capsys.readouterr().out.splitlines()] == ['accents:p248', 'accents:p308']
    assert main(['voice', 'sources']) == 0 and 'donate' in capsys.readouterr().out


def test_a_recording_needs_no_text(show, speech_model, tmp_path):
    sound.save(tmp_path / 'aunt.wav', 0.3 * sound.sine(170, 4))
    done = voices.audition(show(), 'calm', TEXT, 1, 1, source=str(tmp_path / 'aunt.wav'))
    assert done[0]['made'] == 'file:aunt' and done[0]['match'] > 0.99


def test_people_who_sound_alike_are_pointed_out(show, speech_model, library, capsys):
    for who, one in (('ada', '0a67'), ('bob', '1410'), ('cat', '29da')):
        v = show(who)
        voices.audition(v, 'calm', TEXT, 1, 1, source=f'donated:{one}')
        voices.keep(v, 'calm', '1')
    done = voices.audition(show('dee'), 'calm', TEXT, 1, 1, source='donated:1410')
    assert voices.nearest(done[0])[0] == 'bob' and voices.nearest(done[0])[1] > 0.99
    designed = voices.audition(show('dee'), 'calm', TEXT, 1, 1, source='voxcpm')
    assert set(designed[0]['alike']) == {'ada', 'bob', 'cat'}
    assert main(['voice', 'compare', '--project', 'show']) == 0
    out = capsys.readouterr().out.splitlines()
    assert len(out) == 3 and 'ada and bob' in out[0] and 'easily mixed up' in out[0] and 'ada and cat' in out[-1]


def test_adding_keeps_what_is_there(show, speech_model, library):
    v = show()
    voices.audition(v, 'calm', TEXT, 2, 1)
    voices.audition(v, 'calm', 'Something else to say, at some length.', 2, 1, source='voxcpm', add=True)
    assert [x['made'] for x in voices.candidates(v, 'calm').values()] == ['qwen', 'qwen', 'voxcpm', 'voxcpm']
    voices.keep(v, 'calm', '1')
    assert v.moods['calm']['text'] == TEXT
    voices.audition(v, 'calm', TEXT, 1, 1)
    assert list(voices.candidates(v, 'calm')) == ['1']


def test_what_is_missing_is_said(show, speech_model):
    v = show()
    with pytest.raises(CastingError, match='--library'):
        voices.audition(v, 'calm', TEXT, 1, 1, source='donated')
    with pytest.raises(CastingError, match='no source called'):
        voices.audition(v, 'calm', TEXT, 1, 1, source='siri')
    with pytest.raises(CastingError, match='150-190'):
        casting.band('squeaky')
    with pytest.raises(VoiceError, match='put them in the description'):
        voices.audition(v, 'calm', TEXT, 1, 1, pitch='low')
    voices.voice_python('voxcpm').unlink()
    with pytest.raises(VoiceError, match='voice-voxcpm'):
        voices.audition(v, 'calm', TEXT, 1, 1, source='voxcpm')


def test_candidates_from_before(show, speech_model):
    v = show()
    folder = voices.auditions(v, 'calm')
    folder.mkdir(parents=True)
    sound.save(folder / '1.wav', 0.3 * sound.sine(170, 4))
    (folder / 'text.txt').write_text('What was said then.')
    voices.keep(v, 'calm', '1')
    assert v.moods['calm'] == {'text': 'What was said then.'}
