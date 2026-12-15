# Character voices

Each character gets one voice, invented from a written description and saved as
a short clip. Every line they ever say is spoken from that clip, on your own
machine, with nothing to pay and nobody to schedule.

The model is Qwen3-TTS (Apache 2.0). It runs here in its own environment, so it
can't disturb the rest of your system.

## What you need

| | |
|---|---|
| GPU | NVIDIA with 8 GB. 6 GB is tight; see [Memory](#memory) |
| Driver | 580 or later |
| Disk | about 15 GB: 5 for the environment, the rest for two speech models |
| Time | the download, then roughly an hour of listening to cast four voices |

```sh
nvidia-smi --query-gpu=name,memory.total,memory.used,driver_version --format=csv
```

An RTX 3050 was sold with 8 GB and with 6 GB, so check which one this prints.

## 1. Install

```sh
sudo pacman -S --needed uv sox ffmpeg espeak-ng
cd ~/projects/indevlin/cutaway            # this checkout
scripts/install.sh
cutaway config set voice_env FOLDER       # 5 GB
cutaway config set models FOLDER          # 10 GB; leave out for Hugging Face's own cache
scripts/install-voices.sh
cutaway doctor
```

`install-voices.sh` makes a Python 3.12 environment in `voice_env`, separate
from Arch's own Python. The package versions are pinned in
`scripts/voice-requirements.txt`; the newest ones don't all load together. It
then downloads the models.

`doctor` should name your GPU on its `voices` line. If it says there's no CUDA
device, see [Troubleshooting](#troubleshooting).

## 2. Cast a voice

Voices belong to a project, never to Cutaway's own checkout. Each is a folder in
the project's root, beside `series.yaml`:

```
PROJECT/
  series.yaml
  voices/
    nyah/voice.yaml         the description, written by you
    nyah/calm.wav           the voice, once it's cast
    announcer/voice.yaml    the station speaker, * in an episode
```

A folder's name is the character's name in `series.yaml`. A description:

```yaml
description: >-
  Female, about 40, low alto. A bartender who has worked every late shift for
  twenty years: dry, unhurried, slightly smoky, with a light Northern English accent.
moods:
  calm:
    text: Evening, Commander. Take a seat, mind the stool, it leans a bit.
```

Make some candidates and listen:

```sh
cd PROJECT                                # or add --project NAME to each command
cutaway voice audition nyah --count 6
mpv voices/nyah/auditions/calm/*.wav
cutaway voice keep nyah calm 3
```

None of them right? `--seed 100` gives six different ones. If they're all wrong
in the same way, change the description. Age, pitch, pace, accent and attitude
all count.

`keep` writes `voices/nyah/calm.wav` in the project. **That file is the voice.** Commit it.
Replacing it later changes how she sounds from then on.

## 3. Add moods

A line copies the delivery of its clip, so a character needs a clip for each
mood you use. Make `calm` first.

```sh
cutaway voice audition nyah annoyed --count 6
cutaway voice audition nyah annoyed --count 6 --act
```

- Without `--act`, her calm voice speaks the mood's text. It's always her, but
  the acting is mild. Write text that's hard to say calmly.
- With `--act`, the voice is designed again from the description plus the
  mood's `style`. The acting is stronger, and it may be a slightly different
  person.

Each candidate prints a **match** with the calm clip: 1.00 is the same voice.
Take the best acted one that still sounds like her, then
`cutaway voice keep nyah annoyed 2`.

## 4. Speak an episode

```yaml
lines:
  - nyah: Gabriel Enterprise. Best bar in Harma.
  - nyah (annoyed): Feet off the bar.
```

```sh
cutaway speak kc0001 --dry-run    # what it would generate
cutaway speak kc0001
cutaway render kc0001 --draft --open
```

Each line is scored against the character's calm clip. One below 0.75 is tried
again, up to four times, and the best is kept. Anything still low is listed, so
you know what to listen to. 0.75 is a starting point: once you've heard a few
dozen lines, raise or lower it with `--match`.

Scenes stretch to fit the speech, so nothing needs retiming.

Lines are saved in the episode's `lines/` folder and only made again when their
words, mood or voice change. Commit that folder too.

### Fixing a line

| Problem | Fix |
|---|---|
| Wrong emphasis or an odd noise | add `take: 1` (then 2, 3…) to the line |
| A name said wrong | `say: "Har-ma"`, or add it to `pronounce` in series.yaml |
| Too flat | give it a mood |
| Rushed | split it into two lines, or put a comma or … where the breath goes |
| You'd rather do it yourself | record it into `lines/`, then `say: mine.wav` |

To use a recorded person as a voice, with their permission:
`cutaway voice keep bob calm bob.wav --text "Exactly what the recording says."`

## Memory

Only one model is loaded at a time. The 1.7B models are reported to use between
4 and 6 GB, which fits in 8 GB if the game and other GPU programs are closed;
`speak` prints the most it used.

With a 6 GB card, or an out of memory error, add `size: 0.6B` to a voice.yaml.
Lines then use the smaller model. Auditions without `--act` do too; designing a
voice always needs the 1.7B one, so close everything else for that. Changing
the size generates that character's lines again.

## Uploading

YouTube asks for a label when realistic synthetic content could be taken for a
real person or event. Invented voices for game characters generally aren't
that, but the rules change, so read the question when you upload.

## Troubleshooting

- **`no CUDA device`**: `nvidia-smi` must work first. After a kernel or driver
  update, reboot. Then check the environment by itself:
  `"$(cutaway config get voice_env)/bin/python" -c 'import torch; print(torch.cuda.is_available())'`
- **`CUDA out of memory`**: see [Memory](#memory).
- **A download stops**: run `scripts/install-voices.sh` again; it carries on.
- **A line runs on, or ends in noise**: the tool retries lines that are far too
  long. If one gets through, use `take: 1`.
- **`the voice model stopped`**: the model's own message is printed above it.
- **A warning about flash-attn**: ignore it. It's an optional speed-up.
- **Start again**: delete the `voice_env` folder and rerun the script.
