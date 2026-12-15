'''Runs the speech model. Started by the voices module with the voice environment's Python.

    voice_worker.py JOBS.json RESULTS.json

Standard library, torch, soundfile and qwen_tts only: the rest of the package is not
installed there.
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


def fingerprint(model, audio, torch):
    '''The speaker embedding, as a unit vector: the dot product of two says how alike they are.'''
    item = model.create_voice_clone_prompt(ref_audio=audio, x_vector_only_mode=True)[0]
    return torch.nn.functional.normalize(item.ref_spk_embedding.float().flatten(), dim=0)


def compare(jobs, size, torch, sf):
    model = load('Base', size, torch)
    for job in jobs:
        a, b = (fingerprint(model, job[k], torch) for k in ('home', 'audio'))
        yield {'out': job['audio'], 'match': round(float(torch.dot(a, b)), 3), 'seconds': sf.info(job['audio']).duration}


def clone(jobs, size, torch, sf):
    '''Speaks each job in its reference clip's voice, trying other seeds when the result strays from it.'''
    model = load('Base', size, torch)
    prints, prompts = {}, {}

    def print_of(audio):
        return fingerprint(model, audio, torch)

    for job in jobs:
        key = (job['ref'], job['ref_text'])
        if key not in prompts:
            prompts[key] = model.create_voice_clone_prompt(ref_audio=job['ref'], ref_text=job['ref_text'])
        if job['home'] not in prints:
            prints[job['home']] = print_of(job['home'])
        best = None
        for n in range(job['tries']):
            seeded(torch, job['seed'] + n * 1000)
            wavs, rate = model.generate_voice_clone(text=job['text'], language=job['language'], voice_clone_prompt=prompts[key], non_streaming_mode=True)
            seconds = len(wavs[0]) / rate
            match = float(torch.dot(print_of((wavs[0], rate)), prints[job['home']]))
            runaway = seconds > 4 + len(job['text']) / 5
            score = match - (1 if runaway else 0)
            if best is None or score > best[0]:
                best = (score, wavs[0], rate, match, seconds)
            if score >= job['match']:
                break
        _, wav, rate, match, seconds = best
        sf.write(job['out'], wav, rate)
        say(f'{match:.2f}  {seconds:5.1f} s  {job["text"][:60]}')
        yield {'out': job['out'], 'match': round(match, 3), 'seconds': seconds}


def main():
    import soundfile as sf
    import torch

    with open(sys.argv[1], encoding='utf-8') as f:
        order = json.load(f)
    work = {'design': design, 'clone': clone, 'compare': compare}[order['task']]
    results = []
    for done in work(order['jobs'], order['size'], torch, sf):
        results.append(done)
        with open(sys.argv[2], 'w', encoding='utf-8') as f:
            json.dump(results, f)
    if torch.cuda.is_available():
        say(f'peak GPU memory {torch.cuda.max_memory_allocated() / 1e9:.1f} GB')


if __name__ == '__main__':
    main()
