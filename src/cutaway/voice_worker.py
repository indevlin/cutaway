'''Runs the speech model. Started by the voices module with the voice environment's Python.

    voice_worker.py JOBS.json RESULTS.json          one order, then exit
    voice_worker.py --serve STATE.json --idle S     keeps models loaded between orders

Serving, it listens on 127.0.0.1 with the key in $CUTAWAY_VOICE_KEY, writes its port to
STATE.json, and exits after S seconds without an order. Each order is a dict with task, size
and jobs; the answers are ('say', text), ('result', dict), then ('end', text) or ('error', text).

Standard library, torch, soundfile and the models' own packages only: the rest of the
package is not installed there.
'''

import gc
import importlib.util
import json
import os
import sys
import threading
import time

#: sends a progress message to whoever gave the order
TELL = [None]
#: models kept loaded, by what they are
KEPT = {}
TORCH = [None]


def say(message):
    print(message, file=sys.stderr, flush=True)
    if TELL[0]:
        TELL[0](message)


def free():
    KEPT.clear()
    gc.collect()
    torch = TORCH[0]
    if torch is not None and torch.cuda.is_available():
        torch.cuda.empty_cache()


def kept(key, make):
    '''The model for key, loaded once. A GPU under 12 GB holds one model at a time.'''
    torch = TORCH[0]
    if key not in KEPT:
        if KEPT and torch.cuda.is_available() and torch.cuda.get_device_properties(0).total_memory < 12e9:
            free()
        KEPT[key] = make()
    return KEPT[key]


def load(kind, size, torch):
    def make():
        from qwen_tts import Qwen3TTSModel

        gpu = torch.cuda.is_available()
        if not gpu:
            say('no CUDA device: running on the CPU, which is slow')
        name = f'Qwen/Qwen3-TTS-12Hz-{size}-{kind}'
        say(f'loading {name}')
        fast = gpu and importlib.util.find_spec('flash_attn') is not None
        return Qwen3TTSModel.from_pretrained(
            name,
            device_map='cuda:0' if gpu else 'cpu',
            dtype=torch.bfloat16 if gpu else torch.float32,
            attn_implementation='flash_attention_2' if fast else 'sdpa',
        )

    return kept(('qwen', kind, size), make)


def seeded(torch, seed):
    torch.manual_seed(seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(seed)


def design(jobs, size, torch, sf):
    model = load('VoiceDesign', '1.7B', torch)
    for job in jobs:
        seeded(torch, job['seed'])
        wavs, rate = model.generate_voice_design(text=job['text'], language=job['language'], instruct=job['instruct'])
        sf.write(job['out'], wavs[0], rate)
        say(f'wrote {job["out"]}')
        yield {'out': job['out'], 'seconds': len(wavs[0]) / rate}


def design_voxcpm(jobs, size, torch, sf):
    '''The same as design, with VoxCPM2. What doesn't fit on the GPU is made on the CPU.'''
    from voxcpm import VoxCPM

    name, device = 'openbmb/VoxCPM2', 'cuda' if torch.cuda.is_available() else 'cpu'
    if ('voxcpm', 'cpu') in KEPT:
        device = 'cpu'

    def make():
        say(f'loading {name}' + ('' if device == 'cuda' else ' on the CPU, which is slow'))
        return VoxCPM.from_pretrained(name, load_denoiser=False, optimize=False, device=device)

    for job in jobs:
        about = job['instruct'].replace('(', ', ').replace(')', ', ')
        while True:
            try:
                model = kept(('voxcpm', device), make)
                seeded(torch, job['seed'])
                wav = model.generate(text=f'({about}){job["text"]}', cfg_value=2.0, inference_timesteps=10)
                break
            except torch.cuda.OutOfMemoryError:
                if device == 'cpu':
                    raise
                say('not enough GPU memory')
                model, device = None, 'cpu'
                free()
        rate = model.tts_model.sample_rate
        sf.write(job['out'], wav, rate)
        say(f'wrote {job["out"]}')
        yield {'out': job['out'], 'seconds': len(wav) / rate}


def transcribe(jobs, size, torch, sf):
    '''The words of each recording, in the language they are said in.'''
    import librosa
    from transformers import pipeline

    name, gpu = 'openai/whisper-large-v3-turbo', torch.cuda.is_available()

    def make():
        say(f'loading {name}')
        return pipeline('automatic-speech-recognition', model=name, device='cuda:0' if gpu else 'cpu', dtype=torch.float16 if gpu else torch.float32)

    listen = kept(('whisper',), make)
    for job in jobs:
        x, rate = librosa.load(job['audio'], sr=16000, mono=True)
        text = listen({'raw': x, 'sampling_rate': rate})['text'].strip()
        say(text[:90])
        yield {'out': job['audio'], 'text': text}


def fingerprint(model, audio, torch):
    '''The speaker embedding, as a unit vector: the dot product of two says how alike they are.'''
    item = model.create_voice_clone_prompt(ref_audio=audio, x_vector_only_mode=True)[0]
    return torch.nn.functional.normalize(item.ref_spk_embedding.float().flatten(), dim=0)


def alike(mine, others, print_of, torch):
    return {who: round(float(torch.dot(mine, print_of(clip))), 3) for who, clip in others.items()}


def compare(jobs, size, torch, sf):
    '''How alike each recording is to its voice's home clip, and to other people's clips.'''
    model = load('Base', size, torch)
    prints = {}

    def print_of(audio):
        if audio not in prints:
            prints[audio] = fingerprint(model, audio, torch)
        return prints[audio]

    for job in jobs:
        mine = fingerprint(model, job['audio'], torch)
        result = {'out': job['audio'], 'seconds': sf.info(job['audio']).duration, 'alike': alike(mine, job.get('others') or {}, print_of, torch)}
        if job.get('home'):
            result['match'] = round(float(torch.dot(mine, print_of(job['home']))), 3)
        yield result


def clone(jobs, size, torch, sf):
    '''Speaks each job in its reference clip's voice, trying other seeds when the result strays from it.'''
    model = load('Base', size, torch)
    prints, prompts = {}, {}

    def print_of(audio):
        if not isinstance(audio, str):
            return fingerprint(model, audio, torch)
        if audio not in prints:
            prints[audio] = fingerprint(model, audio, torch)
        return prints[audio]

    for job in jobs:
        key = (job['ref'], job['ref_text'])
        if key not in prompts:
            prompts[key] = model.create_voice_clone_prompt(ref_audio=job['ref'], ref_text=job['ref_text'] or None, x_vector_only_mode=not job['ref_text'])
        best = None
        for n in range(job['tries']):
            seeded(torch, job['seed'] + n * 1000)
            wavs, rate = model.generate_voice_clone(text=job['text'], language=job['language'], voice_clone_prompt=prompts[key], non_streaming_mode=True)
            seconds = len(wavs[0]) / rate
            mine = print_of((wavs[0], rate))
            match = float(torch.dot(mine, print_of(job['home'])))
            runaway = seconds > 4 + len(job['text']) / 5
            score = match - (1 if runaway else 0)
            if best is None or score > best[0]:
                best = (score, wavs[0], rate, match, seconds, mine)
            if score >= job['match']:
                break
        _, wav, rate, match, seconds, mine = best
        sf.write(job['out'], wav, rate)
        say(f'{match:.2f}  {seconds:5.1f} s  {job["text"][:60]}')
        yield {'out': job['out'], 'match': round(match, 3), 'seconds': seconds, 'alike': alike(mine, job.get('others') or {}, print_of, torch)}


#: Chatterbox's languages, by the names voice.yaml uses
CHATTERBOX_LANGUAGES = {
    'arabic': 'ar', 'danish': 'da', 'german': 'de', 'greek': 'el', 'english': 'en', 'spanish': 'es', 'finnish': 'fi',
    'french': 'fr', 'hebrew': 'he', 'hindi': 'hi', 'italian': 'it', 'japanese': 'ja', 'korean': 'ko', 'malay': 'ms',
    'dutch': 'nl', 'norwegian': 'no', 'polish': 'pl', 'portuguese': 'pt', 'russian': 'ru', 'swedish': 'sv',
    'swahili': 'sw', 'turkish': 'tr', 'chinese': 'zh',
}


def resources():
    '''Stands in for pkg_resources, gone from setuptools 81: the watermarker finds its model with it.'''
    try:
        import pkg_resources  # noqa: F401
    except ImportError:
        import types

        def resource_filename(package, name):
            return os.path.join(os.path.dirname(importlib.import_module(package).__file__), name)

        sys.modules['pkg_resources'] = types.SimpleNamespace(resource_filename=resource_filename)


def clone_chatterbox(jobs, size, torch, sf):
    '''The same as clone, with Chatterbox. A job's act (0.25 to 2, else 0.5) is how much it acts;
    English uses the English model, other languages the multilingual one.'''
    resources()
    device = 'cuda' if torch.cuda.is_available() else 'cpu'
    if device == 'cpu':
        say('no CUDA device: running on the CPU, which is slow')

    def model_for(language):
        code = CHATTERBOX_LANGUAGES.get(language.lower(), language.lower()[:2])
        if code == 'en':
            from chatterbox.tts import ChatterboxTTS

            return kept(('chatterbox', 'en'), lambda: say('loading ResembleAI/chatterbox') or ChatterboxTTS.from_pretrained(device=device)), None
        if code not in CHATTERBOX_LANGUAGES.values():
            raise ValueError(f'Chatterbox does not speak {language}')
        from chatterbox.mtl_tts import ChatterboxMultilingualTTS

        return kept(('chatterbox', 'multi'), lambda: say('loading ResembleAI/chatterbox multilingual') or ChatterboxMultilingualTTS.from_pretrained(device=torch.device(device))), code

    prints = {}

    def print_of(model, audio):
        if isinstance(audio, str):
            if audio not in prints:
                x, rate = sf.read(audio, dtype='float32', always_2d=True)
                prints[audio] = print_of(model, (x.mean(axis=1), rate))
            return prints[audio]
        e = torch.from_numpy(model.ve.embeds_from_wavs([audio[0]], sample_rate=audio[1])[0]).float()
        return torch.nn.functional.normalize(e, dim=0)

    for job in jobs:
        model, code = model_for(job.get('language') or 'English')
        act = min(2.0, max(0.25, float(job.get('act') or 0.5)))
        extra = {'language_id': code} if code else {}
        best = None
        for n in range(job['tries']):
            seeded(torch, job['seed'] + n * 1000)
            wav = model.generate(job['text'], audio_prompt_path=job['ref'], exaggeration=act, cfg_weight=0.3 if act > 0.6 else 0.5, **extra)
            wav, rate = wav.squeeze(0).numpy(), model.sr
            seconds = len(wav) / rate
            mine = print_of(model, (wav, rate))
            match = float(torch.dot(mine, print_of(model, job['home'])))
            runaway = seconds > 4 + len(job['text']) / 5
            score = match - (1 if runaway else 0)
            if best is None or score > best[0]:
                best = (score, wav, rate, match, seconds, mine)
            if score >= job['match']:
                break
        _, wav, rate, match, seconds, mine = best
        sf.write(job['out'], wav, rate)
        say(f'{match:.2f}  {seconds:5.1f} s  {job["text"][:60]}')
        yield {'out': job['out'], 'match': round(match, 3), 'seconds': seconds, 'alike': {who: round(float(torch.dot(mine, print_of(model, clip))), 3) for who, clip in (job.get('others') or {}).items()}}


WORK = {'design': design, 'design_voxcpm': design_voxcpm, 'clone': clone, 'clone_chatterbox': clone_chatterbox, 'compare': compare, 'transcribe': transcribe}


def peak(torch):
    return f'peak GPU memory {torch.cuda.max_memory_allocated() / 1e9:.1f} GB' if torch.cuda.is_available() else ''


def once():
    import soundfile as sf
    import torch

    TORCH[0] = torch
    with open(sys.argv[1], encoding='utf-8') as f:
        order = json.load(f)
    results = []
    for done in WORK[order['task']](order['jobs'], order['size'], torch, sf):
        results.append(done)
        with open(sys.argv[2], 'w', encoding='utf-8') as f:
            json.dump(results, f)
    if peak(torch):
        say(peak(torch))


def serve(state, idle):
    '''Answers orders until none has come for idle seconds, or one says quit.'''
    import traceback
    from multiprocessing.connection import Listener

    import soundfile as sf
    import torch

    TORCH[0] = torch
    listener = Listener(('127.0.0.1', 0), authkey=bytes.fromhex(os.environ.pop('CUTAWAY_VOICE_KEY')))
    last = [time.monotonic()]
    busy = threading.Lock()

    def watch():
        while True:
            time.sleep(5)
            with busy:
                if time.monotonic() - last[0] > idle:
                    say(f'no orders for {idle} s: stopping')
                    try:
                        os.remove(state)
                    except OSError:
                        pass
                    os._exit(0)

    threading.Thread(target=watch, daemon=True).start()
    tmp = f'{state}.{os.getpid()}'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump({'port': listener.address[1], 'pid': os.getpid()}, f)
    os.replace(tmp, state)
    say(f'listening on port {listener.address[1]}')
    while True:
        try:
            conn = listener.accept()
        except Exception:
            continue
        with busy, conn:
            try:
                order = conn.recv()
                if order.get('task') == 'quit':
                    conn.send(('end', 'stopping'))
                    os.remove(state)
                    os._exit(0)
                if order.get('task') == 'free':
                    free()
                    conn.send(('end', 'freed'))
                    continue
                TELL[0] = lambda text: conn.send(('say', text))
                if torch.cuda.is_available():
                    torch.cuda.reset_peak_memory_stats()
                for done in WORK[order['task']](order['jobs'], order['size'], torch, sf):
                    conn.send(('result', done))
                TELL[0] = None
                conn.send(('end', peak(torch)))
            except (BrokenPipeError, ConnectionError, EOFError):
                say('the order was cancelled')
            except Exception as exc:
                traceback.print_exc()
                if isinstance(exc, torch.cuda.OutOfMemoryError):
                    free()
                try:
                    conn.send(('error', f'{type(exc).__name__}: {exc}'))
                except OSError:
                    pass
            finally:
                TELL[0] = None
                last[0] = time.monotonic()


def main():
    if sys.argv[1] == '--serve':
        serve(sys.argv[2], int(sys.argv[4]) if len(sys.argv) > 4 else 600)
    else:
        once()


if __name__ == '__main__':
    main()
