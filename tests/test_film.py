import json
import os
import shutil
import subprocess
import sys
import wave
from pathlib import Path

import cv2
import numpy as np
import pytest

from cutaway import sound, voices
from cutaway.cli import main
from cutaway.director import timeline
from cutaway.model import SceneError, find_shot
from cutaway.picture import EFFECTS
from cutaway.render import render, still
from cutaway.voices import Voice, VoiceError

FILM = '''  - {name: black, card: black, for: 0.5, sounds: [chime]}
  - name: wake
    view: ada
    effect: wake
    for: 1
    lines:
      - ada: Hey.
  - name: chat
    talk: [wide, ada, bob]
    into: whip
    out: fade
    lines:
      - bob: Hello.
      - ada: Goodbye then.
  - {name: title, card: title, for: 1, room: none, sounds: [sting]}
  - {name: credit, card: credit, for: 1}
'''.replace('into:', 'in:')


def probe(path):
    p = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'stream=codec_type,width,height,nb_frames,duration', '-of', 'json', str(path)], capture_output=True, text=True)
    return {s['codec_type']: s for s in json.loads(p.stdout)['streams']}


def test_a_whole_film(studio, tmp_path):
    ep = studio(FILM)
    tl = timeline(ep)
    out = render(ep, tl, tmp_path / 'out' / 'ep1.mp4', log=lambda s: None, workers=2)
    info = probe(out)
    assert (info['video']['width'], info['video']['height']) == (320, 180)
    assert int(info['video']['nb_frames']) == round(tl.end * 10)
    assert abs(float(info['audio']['duration']) - tl.end) < 0.1
    assert 'Goodbye then.' in (out.parent / 'captions' / 'ep1.srt').read_text() and '**Bob:** Hello.' in out.with_suffix('.transcript.md').read_text()

    said = []
    render(ep, tl, out, log=said.append, workers=1)
    assert ', 0 to draw' in said[0]
    ep2 = studio(FILM.replace('ada: Goodbye then.', 'ada: Goodbye now..'))
    said.clear()
    render(ep2, timeline(ep2), out, log=said.append, workers=1)
    assert ', 1 to draw' in said[0] or ', 2 to draw' in said[0]
    assert len(list((ep.build / 'cuts').glob('*.mp4'))) == len(tl.cuts)


def test_every_effect_draws(studio):
    for name in EFFECTS:
        ep = studio(f'  - {{name: a, view: ada, effect: {name}, for: 4}}\n')
        tl = timeline(ep)
        shades = [still(ep, tl, t).mean() for t in (0.0, 2.0, 3.9)]
        assert max(shades) > 5
    ep = studio('  - {name: a, view: ada, effect: wobble, for: 1}\n')
    with pytest.raises(SceneError, match='no effect called'):
        still(ep, timeline(ep), 0.5)


def test_a_cutout_moves_against_its_background(studio):
    views = '  lifted: {shot: ada, shake: 0, move: hold, cutout: {box: [30, 20, 70, 100], move: [3, 0, 0], bokeh: 2}}\n'
    ep = studio('  - {name: a, view: lifted, for: 4}\n', views)
    tl = timeline(ep)
    a, b = (still(ep, tl, t) for t in (0.1, 3.8))
    assert np.abs(a.astype(int) - b)[60:100, 110:210].mean() > 2
    assert np.abs(a.astype(int) - b)[:30, :60].mean() < 1
    mask = cv2.imread(str(next(ep.cutouts.glob('*-mask.png'))), 0)
    assert mask[170, 320] == 255 and mask[300, 320] == 255 and mask[20, 20] == 0


def test_shots_are_found_by_part_of_their_name(studio, tmp_path):
    folder = tmp_path / 'more'
    folder.mkdir()
    for name in ('bar_1.png', 'bar_2.png', 'bar.png'):
        cv2.imwrite(str(folder / name), np.zeros((4, 4, 3), np.uint8))
    assert find_shot([tmp_path / 'none', folder], 'bar').name == 'bar.png' and find_shot([tmp_path / 'none', folder], '_2').name == 'bar_2.png'
    with pytest.raises(SceneError, match='2 pictures'):
        find_shot([tmp_path / 'none', folder], 'bar_')
    with pytest.raises(SceneError, match='no picture'):
        find_shot([tmp_path / 'none', folder], 'ship')


def test_every_sound_and_room_is_usable():
    for name, make in sound.SOUNDS.items():
        x = make()
        assert np.isfinite(x).all() and 0.001 < np.abs(x).max() < 1.5 and len(x) < 10 * sound.SR, name
    for name, make in sound.ROOMS.items():
        x = make(3.0)
        assert x.shape == (3 * sound.SR, 2) and 0.001 < np.abs(x).max() < 1.5, name


def test_loudness_and_peaks(studio, tmp_path):
    ep = studio('  - {name: a, card: black, for: 5, room: bar, sounds: [boom]}\n', project='sound: {loudness: -18}\n')
    tl = timeline(ep)
    x = sound.load(sound.write(ep, tl, tmp_path / 's.wav'))
    assert abs(sound.loudness(x) + 18) < 1.5 and np.abs(x).max() <= 0.9


# ── voices ──────────────────────────────────────────────────────────────────────────────

LINES = '  - name: a\n    view: ada\n    lines:\n      - ada: CMDR Hello.\n      - ada: This will stray once.\n      - ada (cross): Stop that.\n      - bob: Nobody gave me a voice.\n'


def describe(ep, moods="{calm: {text: 'The quick brown fox.'}, cross: {text: 'Get off my lawn, I said.', style: Cross.}}"):
    folder = ep.project_dir / 'voices' / 'ada'
    folder.mkdir(parents=True)
    (folder / 'voice.yaml').write_text(f'description: A voice.\nmoods: {moods}\n')
    return Voice(folder)


def test_voices_from_description_to_film(studio, speech_model, capfd):
    ep = studio(LINES, project='pronounce: {CMDR: Commander}\n')
    v = describe(ep)
    with pytest.raises(VoiceError, match='calm clip first'):
        voices.audition(v, 'cross', 'x', 1, 1)
    assert len(voices.audition(v, 'calm', v.moods['calm']['text'], 3, 1)) == 3
    voices.keep(v, 'calm', '2')
    done = voices.audition(v, 'cross', v.moods['cross']['text'], 2, 1)
    assert all(d['match'] > 0.99 for d in done)
    acted = voices.audition(v, 'cross', v.moods['cross']['text'], 2, 1, style='Cross.')
    assert all('match' in d for d in acted)
    voices.keep(v, 'cross', '1')

    todo, silent = voices.missing(ep)
    assert len(todo) == 3 and [s.who for s in silent] == ['bob']
    done = voices.speak(ep)
    assert [d['text'] for d in done] == ['Commander Hello.', 'This will stray once.', 'Stop that.']
    assert all(d['match'] > 0.99 for d in done), 'the strayed line was not tried again'
    assert voices.speak(ep) == []
    tl = timeline(ep, voices.lookup(ep))
    assert [bool(s.voice) for s in tl.spoken] == [True, True, True, False]
    assert np.abs(sound.mix(ep, tl)).max() > 0.05

    ep2 = studio(LINES.replace('Stop that.', 'Stop it now.'), project='pronounce: {CMDR: Commander}\n')
    assert len(voices.missing(ep2)[0]) == 1
    assert [p.suffix for p in voices.prune(ep2)] == ['.wav'] and len(list(ep2.takes.glob('*.wav'))) == 2


def test_chatterbox_speaks_a_voices_lines(studio, speech_model):
    ep = studio('  - name: a\n    view: ada\n    lines:\n      - ada: Hello there.\n      - ada (cross): Stop that.\n')
    v = describe(ep, "{calm: {text: 'The quick brown fox.'}, cross: {text: 'Get off my lawn.', act: 0.9}}")
    voices.audition(v, 'calm', 'The quick brown fox.', 1, 1)
    voices.keep(v, 'calm', '1')
    voices.keep(v, 'cross', str(v.clip('calm')), 'Get off my lawn.')
    before = {line.text: voices.line_path(ep, line) for line in voices.all_lines(ep)}
    v.data['speaker'] = 'chatterbox'
    v.save()
    after = {line.text: voices.line_path(ep, line) for line in voices.all_lines(ep)}
    assert all(before[k] != after[k] for k in before), 'another speaker makes the lines again'
    done = voices.speak(ep)
    assert len(done) == 2 and all(d['match'] > 0.99 for d in done)
    assert speech_model.read_text().splitlines()[-1] == '"chatterbox cpu"'
    v.data['language'] = 'Klingon'
    v.data['speaker'] = 'nobody'
    v.save()
    with pytest.raises(VoiceError, match='speaker is'):
        voices.missing(ep)


def test_the_voice_server_keeps_its_model(studio, speech_model, monkeypatch):
    monkeypatch.setenv('CUTAWAY_VOICE_IDLE', '1')
    ep = studio('  - name: a\n    view: ada\n    lines:\n      - ada: One.\n      - ada: Two.\n        take: 1\n')
    v = describe(ep)
    try:
        voices.audition(v, 'calm', 'The quick brown fox.', 2, 1)
        assert voices.state_file('qwen').is_file()
        voices.keep(v, 'calm', '1')
        voices.speak(ep)
        ep2 = studio('  - name: a\n    view: ada\n    lines:\n      - ada: Three.\n')
        voices.speak(ep2)
        loads = [x for x in speech_model.read_text().splitlines() if 'Base' in x]
        assert len(loads) == 1, 'the model is loaded once for both scenes'
    finally:
        assert voices.stop_servers() == ['qwen']
    assert not voices.state_file('qwen').exists() and voices.stop_servers() == []


def test_a_take_is_another_reading(studio, speech_model):
    ep = studio('  - name: a\n    view: ada\n    lines:\n      - ada: Hello.\n      - ada: Hello.\n        take: 1\n')
    v = describe(ep)
    voices.audition(v, 'calm', 'The quick brown fox.', 1, 1)
    voices.keep(v, 'calm', '1')
    assert len(voices.missing(ep)[0]) == 2


def test_a_recording_can_be_a_voice_or_a_line(studio, tmp_path):
    ep = studio('  - name: a\n    view: ada\n    lines:\n      - ada: Hello.\n        say: mine.wav\n')
    v = describe(ep)
    wav = tmp_path / 'me.wav'
    sound.save(wav, 0.3 * sound.sine(180, 4))
    with pytest.raises(VoiceError, match='--text'):
        voices.keep(v, 'calm', str(wav))
    assert voices.keep(v, 'calm', str(wav), 'What I said.').is_file() and v.ready()
    ep.takes.mkdir()
    shutil.copy(wav, ep.takes / 'mine.wav')
    assert voices.missing(ep) == ([], []) and timeline(ep, voices.lookup(ep)).spoken[0].end == pytest.approx(4.4, abs=0.1)
    sound.save(wav, 0.3 * sound.sine(180, 1))
    with pytest.raises(VoiceError, match='at least 3'):
        voices.keep(v, 'calm', str(wav), 'Short.')


@pytest.mark.skipif(sys.platform == 'win32', reason='stands a program in for python')
def test_a_failed_model_says_so(studio, speech_model):
    ep = studio(LINES)
    v = describe(ep)
    py = voices.voice_python()
    py.unlink()
    with pytest.raises(VoiceError, match='docs/voices.md'):
        voices.audition(v, 'calm', 'x', 1, 1)
    py.symlink_to(shutil.which('false'))
    with pytest.raises(VoiceError, match='stopped after 0 of 1'):
        voices.audition(v, 'calm', 'x', 1, 1)


def test_voice_filters(tmp_path):
    wav = tmp_path / 'v.wav'
    sound.save(wav, 0.1 * sound.sine(300, 2) + 0.1 * sound.sine(6000, 2))
    plain = sound.speech(wav)
    for how in ('helmet', 'radio', 'tannoy'):
        x = sound.speech(wav, how)
        assert np.isfinite(x).all() and np.abs(x).max() < 1.2 and not np.allclose(x[: len(plain)][:1000], plain[:1000])
    with pytest.raises(SceneError, match='no voice filter'):
        sound.speech(wav, 'underwater')


def lit(im, left, right):
    return im[100:130, left:right, 1].max() > 200


def test_the_neon_lights_up_and_a_word_can_go_out(studio):
    neon = '''cards: {sign: {style: neon, small: "good sign", accent: green, small_lit: 1, WORDS}}\npalette: {green: "#00ff00"}\n'''
    one = '  - {name: a, card: sign, for: 6}\n'
    ep = studio(one, project=neon.replace('WORDS', 'faulty: GOOD'))
    off, name, both, sagging = (still(ep, timeline(ep), t).astype(int) for t in (0.35, 0.95, 2.2, 3.1))
    assert off.mean() < name.mean() < both.mean()
    assert lit(both, 60, 150) and lit(both, 170, 260)
    assert not lit(sagging, 60, 150) and lit(sagging, 170, 260)
    ep = studio(one, project=neon.replace('WORDS', 'fails: Good, fails_at: 3'))
    assert lit(still(ep, timeline(ep), 2.9), 60, 150)
    for t in (3.8, 4.5, 5.3):
        assert not lit(still(ep, timeline(ep), t), 60, 150) and lit(still(ep, timeline(ep), t), 170, 260)


def test_a_silent_render_says_so(studio, speech_model, monkeypatch, capsys):
    ep = studio('  - {name: a, view: ada, lines: [{ada: Hello.}]}\n')
    monkeypatch.chdir(ep.project_dir)
    draft = ['render', 'ep1', '--draft', '--jobs', '1']
    assert main(draft) == 0 and '1 of 1 lines have no speech, and no voice' in ''.join(capsys.readouterr())
    folder = ep.project_dir / 'voices' / 'ada'
    folder.mkdir(parents=True)
    (folder / 'voice.yaml').write_text('description: Low.\nmoods: {calm: {text: Hello there.}}\n')
    assert main(['voice', 'audition', 'ada', '--count', '1']) == 0 and main(['voice', 'keep', 'ada', 'calm', '1']) == 0
    capsys.readouterr()
    assert main(draft) == 0 and 'cutaway speak ep1 makes 1 of them' in ''.join(capsys.readouterr())
    assert main(['speak', 'ep1']) == 0
    capsys.readouterr()
    assert main(draft) == 0 and 'no speech' not in ''.join(capsys.readouterr())


def test_captions_are_shown_once(studio):
    ep = studio('  - {name: a, view: ada, lines: [{ada: Hello.}]}\n')
    out = ep.finished / 'ep1.mp4'
    render(ep, timeline(ep), out, workers=1)
    assert (ep.finished / 'captions' / 'ep1.srt').is_file() and not out.with_suffix('.srt').exists()
    ep.captions = 'file'
    render(ep, timeline(ep), out, workers=1)
    assert out.with_suffix('.srt').is_file() and not (ep.finished / 'captions' / 'ep1.srt').exists()


# ── commands ────────────────────────────────────────────────────────────────────────────


def test_commands(studio, tmp_path, capsys, monkeypatch):
    ep = studio(FILM)
    monkeypatch.chdir(ep.project_dir)
    assert main(['plan', 'ep1']) == 0 and 'Goodbye then.' in capsys.readouterr().out
    assert main(['check', 'ep1']) == 1 and 'no voice yet for Ada (calm), Bob (calm)' in capsys.readouterr().err
    assert main(['board', 'ep1', '--no-open']) == 0 and (ep.build / 'storyboard.jpg').is_file()
    assert main(['still', 'ep1', '2', str(tmp_path / 'x.png')]) == 0 and cv2.imread(str(tmp_path / 'x.png')).shape == (180, 320, 3)
    assert main(['frame', 'ep1', '--no-open']) == 0 and 'ada_shot.png' in (ep.build / 'framing.html').read_text()
    assert main(['new', 'ep2', 'The next one']) == 0 and 'number: 4' in (ep.project_dir / 'scenes/ep2/scene.yaml').read_text()
    assert main(['new', 'ep2', 'Again']) == 1
    assert main(['plan', 'ep2']) == 0
    assert main(['render', 'ep1', '--draft', '--jobs', '1']) == 0 and (ep.build / 'draft.mp4').is_file() and not ep.finished.exists()
    assert main(['render', 'nothing']) == 1
    assert main(['voice', 'list']) == 0


def test_scratch_voices(studio):
    if not shutil.which('espeak-ng'):
        pytest.skip('espeak-ng is not installed')
    ep = studio(LINES)
    assert voices.make_scratch(ep) == 4 and voices.make_scratch(ep) == 0
    assert all(s.voice for s in timeline(ep, voices.lookup(ep, scratch=True)).spoken)
    assert not any(s.voice for s in timeline(ep, voices.lookup(ep)).spoken)


@pytest.mark.skipif(sys.platform == 'win32', reason='no terminals to own')
def test_sound_is_read_in_the_background_of_a_terminal(tmp_path):
    '''As in `cutaway gui &`: a program that asks the terminal for its keyboard there is stopped for good.'''
    import pty

    wav = tmp_path / 'a.wav'
    with wave.open(str(wav), 'wb') as w:
        w.setparams((1, 2, 24000, 0, 'NONE', ''))
        w.writeframes(b'\1\2' * 24000)
    src = Path(sound.__file__).resolve().parent.parent
    inner = f'import sys; sys.path.insert(0, {str(src)!r}); from pathlib import Path; from cutaway import sound; sound.load(Path({str(wav)!r}))'
    outer = (
        'import os, signal, subprocess, sys\n'
        f'p = subprocess.Popen([sys.executable, "-c", {inner!r}], process_group=0)\n'
        'try:\n    code = p.wait(20)\n'
        'except subprocess.TimeoutExpired:\n    os.killpg(p.pid, signal.SIGKILL); code = 99\n'
        'sys.exit(code)\n'
    )
    script = tmp_path / 'outer.py'
    script.write_text(outer)
    assert os.waitstatus_to_exitcode(pty.spawn([sys.executable, str(script)], lambda fd: os.read(fd, 1024), lambda fd: b'')) == 0


def test_music_lies_under_its_parts_and_sinks_under_a_voice(studio, tmp_path):
    ep = studio('  - name: a\n    view: ada\n    room: none\n    for: 6\n    lines:\n      - ada: Hello.\n        say: mine.wav\n'
                '  - {name: b, card: black, for: 3, room: none}\n')
    v = describe(ep)
    wav = tmp_path / 'me.wav'
    sound.save(wav, 0.3 * sound.sine(180, 4))
    voices.keep(v, 'calm', str(wav), 'What I said.')
    ep.takes.mkdir()
    sound.save(ep.takes / 'mine.wav', 0.3 * sound.sine(180, 1.0))
    sound.save(ep.path.parent / 'theme.wav', 0.3 * sound.sine(440, 1.5))
    text = ep.path.read_text()
    ep.path.write_text(text + 'music:\n  - {file: theme.wav, end: a, fade: 0.2}\n')
    from cutaway.model import load

    ep = load(ep.path)
    tl = timeline(ep, voices.lookup(ep))
    x = sound.mix(ep, tl)[:, 0]
    a_end = next(b for p, _, b in tl.parts if p.name == 'a')
    line = tl.spoken[0]

    def rms(t0, t1):
        return float(np.sqrt(np.mean(x[int(t0 * sound.SR):int(t1 * sound.SR)] ** 2)))

    assert rms(a_end - 1.5, a_end - 0.5) > 0.03, 'it loops past its 1.5 s'
    assert rms(a_end + 0.5, tl.end - 0.5) < 0.002, 'it stops at the end of part a'
    during = slice(int((line.start + 0.3) * sound.SR), int((line.start + 0.6) * sound.SR))
    ducked = x
    ep.music[0].duck = 0
    plain = sound.mix(ep, tl)[:, 0]
    assert np.sqrt(np.mean((plain[during] - ducked[during]) ** 2)) > 0.02, 'the music drops while she speaks'
    ep.path.write_text(text + 'music:\n  - {file: theme.wav, start: nowhere}\n')
    with pytest.raises(SceneError, match='no part has that name'):
        load(ep.path)


def _clip(path, colour, alpha=False):
    '''A one-second clip of a square, see-through around it when alpha.'''
    import subprocess

    if alpha:
        src = f"color={colour}:s=64x64:d=1:r=10,format=rgba,geq=r='r(X,Y)':g='g(X,Y)':b='b(X,Y)':a='if(between(X,16,48)*between(Y,16,48),255,0)'"
        codec = ['-c:v', 'libvpx-vp9', '-pix_fmt', 'yuva420p']
    else:
        src = f'color={colour}:s=64x64:d=1:r=10'
        codec = ['-pix_fmt', 'yuv420p']
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'lavfi', '-i', src, *codec, str(path)], check=True)


def test_over_lays_clips_pictures_and_effects(studio, tmp_path):
    from cutaway import overlays

    ep = studio('  - {name: a, view: ada, for: 2, room: none}\n')
    clips = ep.project_dir / 'global' / 'clips'
    clips.mkdir(parents=True)
    _clip(clips / 'red.mp4', 'red')
    _clip(ep.path.parent / 'green.webm', 'lime', alpha=True)
    pic = np.zeros((40, 40, 4), np.uint8)
    pic[10:30, 10:30] = (255, 0, 0, 255)
    cv2.imwrite(str(clips / 'blue.png'), pic)
    plain = still(ep, timeline(ep), 0.5)

    def drawn(over):
        ep2 = studio(f'  - name: a\n    view: ada\n    for: 2\n    room: none\n    over:\n{over}')
        return ep2, timeline(ep2)

    ep2, tl = drawn('      - {file: red.mp4, at: 0.2, box: [0, 0, 50, 100]}\n')
    im = still(ep2, tl, 0.5)
    assert im[90, 40, 2] > 200 and im[90, 40, 1] < 60 and np.allclose(im[:, 200:], plain[:, 200:], atol=2)
    assert np.allclose(still(ep2, tl, 0.1), still(ep, timeline(ep), 0.1), atol=2), 'it starts at 0.2'
    assert np.allclose(still(ep2, tl, 1.5), still(ep, timeline(ep), 1.5), atol=2), 'a clip ends when it runs out'
    ep2, tl = drawn('      - {file: red.mp4, loop: true}\n')
    assert still(ep2, tl, 1.5)[90, 160, 2] > 200, 'or loops to the part\'s end'

    ep2, tl = drawn('      - {file: green.webm, box: [0, 0, 100, 100]}\n')
    im = still(ep2, tl, 0.5)
    assert im[90, 160, 1] > 180 and np.allclose(im[5, 5], plain[5, 5], atol=12), 'a WebM keeps its see-through parts'
    ep2, tl = drawn('      - {file: blue.png, at: end-0.5, box: [0, 0, 100, 100]}\n')
    assert still(ep2, tl, 1.0)[60, 100, 0] < 200 and still(ep2, tl, 1.7)[60, 100, 0] > 200

    for name in overlays.KINDS:
        ep2, tl = drawn(f'      - {{effect: {name}, amount: 1, for: 2}}\n')
        assert not np.allclose(still(ep2, tl, 0.3).astype(int), plain.astype(int), atol=1), name
    ep2, tl = drawn('      - {effect: flash, at: 1}\n')
    assert still(ep2, tl, 1.03).mean() > plain.mean() + 40 and abs(still(ep2, tl, 1.6).mean() - plain.mean()) < 2

    out = render(ep2, tl, tmp_path / 'out' / 'over.mp4', draft=True, log=lambda s: None, workers=1)
    assert out.is_file()

    for over, says in (('      - {file: none.mp4}\n', 'is not beside the scene'), ('      - {effect: sparkle}\n', 'no effect called'),
                       ('      - {file: red.mp4, blend: lighten}\n', 'blend is'), ('      - {file: red.mp4, effect: grain}\n', 'not both'),
                       ('      - {file: red.mp4, size: 3}\n', 'unknown size')):
        with pytest.raises(SceneError, match=says):
            ep3, tl3 = drawn(over)
            still(ep3, tl3, 0.5)


def test_sound_files_are_found_and_listed(studio):
    from cutaway import layout

    ep = studio('  - name: a\n    view: ada\n    for: 2\n    sounds:\n      - {name: impacts/hit.wav, at: end-0.5}\n      - {name: door.wav, at: 0.1}\n')
    sounds = ep.project_dir / 'global' / 'sounds'
    (sounds / 'impacts').mkdir(parents=True)
    sound.save(sounds / 'impacts' / 'hit.wav', 0.3 * sound.sine(90, 0.3))
    (ep.path.parent / 'sounds').mkdir()
    sound.save(ep.path.parent / 'sounds' / 'door.wav', 0.3 * sound.sine(300, 0.2))
    tl = timeline(ep)
    x = sound.mix(ep, tl)[:, 0]
    assert abs(x[int(1.6 * sound.SR):int(1.7 * sound.SR)]).max() > 0.01
    assert layout.listed(ep.project_dir, ep.path.parent, 'sounds') == ['door.wav', 'impacts/hit.wav']
    assert layout.listed(ep.project_dir, None, 'sounds') == ['impacts/hit.wav']
    from cutaway.forms import Known

    assert 'impacts/hit.wav' in Known(ep.project_dir, ep.path.parent).options('sounds')
