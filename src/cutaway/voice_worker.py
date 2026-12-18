'''Runs the speech model. Started by the voices module with the voice environment's Python.

    voice_worker.py JOBS.json RESULTS.json

Standard library, torch, soundfile and the models' own packages only: the rest of the
package is not installed there.
'''

import importlib.util
import json
import sys


def say(message):
    print(message, file=sys.stderr, flush=True)


def load(kind, size, torch):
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

    name, model, device = 'openbmb/VoxCPM2', None, 'cuda' if torch.cuda.is_available() else 'cpu'
    for job in jobs:
        about = job['instruct'].replace('(', ', ').replace(')', ', ')
        while True:
            try:
                if model is None:
                    say(f'loading {name}' + ('' if device == 'cuda' else ' on the CPU, which is slow'))
                    model = VoxCPM.from_pretrained(name, load_denoiser=False, optimize=False, device=device)
                seeded(torch, job['seed'])
                wav = model.generate(text=f'({about}){job["text"]}', cfg_value=2.0, inference_timesteps=10)
                break
            except torch.cuda.OutOfMemoryError:
                if device == 'cpu':
                    raise
                say('not enough GPU memory')
                model, device = None, 'cpu'
            torch.cuda.empty_cache()
        rate = model.tts_model.sample_rate
        sf.write(job['out'], wav, rate)
        say(f'wrote {job["out"]}')
        yield {'out': job['out'], 'seconds': len(wav) / rate}


def transcribe(jobs, size, torch, sf):
    '''The words of each recording, in the language they are said in.'''
    import librosa
    from transformers import pipeline

    name, gpu = 'openai/whisper-large-v3-turbo', torch.cuda.is_available()
    say(f'loading {name}')
    listen = pipeline('automatic-speech-recognition', model=name, device='cuda:0' if gpu else 'cpu', dtype=torch.float16 if gpu else torch.float32)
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


def main():
    import soundfile as sf
    import torch

    with open(sys.argv[1], encoding='utf-8') as f:
        order = json.load(f)
    work = {'design': design, 'design_voxcpm': design_voxcpm, 'clone': clone, 'compare': compare, 'transcribe': transcribe}[order['task']]
    results = []
    for done in work(order['jobs'], order['size'], torch, sf):
        results.append(done)
        with open(sys.argv[2], 'w', encoding='utf-8') as f:
            json.dump(results, f)
    if torch.cuda.is_available():
        say(f'peak GPU memory {torch.cuda.max_memory_allocated() / 1e9:.1f} GB')


if __name__ == '__main__':
    main()
