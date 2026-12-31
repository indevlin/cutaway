# Character voices

![The Voices tab, with two characters cast](images/voices.png)

Each character gets one voice, invented from a written description and saved as
a short clip. Every line they ever say is spoken from that clip, on your own
machine, with nothing to pay and nobody to schedule.

A voice can be invented from a description by either of two models, or cast from a
recording of someone who agreed to it. Whichever it was, Qwen3-TTS (Apache 2.0) speaks
the lines, or Chatterbox (MIT) for a voice that should act more; see
[Acting](#acting). The models run in environments of their own, so they can't disturb the rest of
your system.

## What you need

| | |
|---|---|
| GPU | NVIDIA with 8 GB. 6 GB is tight; see [Memory](#memory) |
| Driver | 580 or later |
| Disk | about 15 GB: 5 for the environment, the rest for two speech models. `--voxcpm` adds roughly 10, `--chatterbox` 8, `--library` 2 |
| Time | the download, then roughly an hour of listening to cast four voices |

```sh
nvidia-smi --query-gpu=name,memory.total,memory.used,driver_version --format=csv
```

An RTX 3050 was sold with 8 GB and with 6 GB, so check which one this prints.

## 1. Install

```sh
sudo pacman -S --needed uv sox ffmpeg espeak-ng    # or your system's own names for them
git clone --recurse-submodules https://github.com/indevlin/cutaway.git
cd cutaway
scripts/install-voices.sh
cutaway doctor
```

That's enough to cast and speak. For more voices to choose from:

```sh
scripts/install-voices.sh --voxcpm      # a second model that invents voices
scripts/install-voices.sh --chatterbox  # a model that speaks lines with more acting
scripts/install-voices.sh --library     # recordings to cast from
cutaway voice sources                   # what there is, and what's set up
```

`install-voices.sh` makes a Python 3.12 environment in
`~/.local/share/cutaway/voice`, separate from the system's own Python. The package versions are pinned in
`scripts/voice-requirements.txt`; the newest ones don't all load together. It
then downloads the models to `~/.local/share/cutaway/models`.

`doctor` should name your GPU on its `voices` line. If it says there's no CUDA
device, see [Troubleshooting](#troubleshooting).

## 2. Cast a voice

A voice is a folder: in its project, or in the shared voices that any project
can use. With your root at `~/cutaway`:

```
~/cutaway/
  voices/
    announcer/voice.yaml    shared
  projects/PROJECT/
    global/voices/
      hana/voice.yaml       the description, written by you
      hana/calm.wav         the voice, once it's cast
```

The folder is named for the character in `project.yaml`; `announcer` is the
station speaker, `*` in a scene. When both places have one, the project's is
used. Move the folder to share a voice, or to stop sharing it.

A description:

```yaml
description: >-
  Woman of 55, low alto with some grain in it, Northern English accent. Dry and
  unhurried: a bartender who has heard every excuse, talking to a regular.
moods:
  calm:
    text: Evening. Papers on the desk, please, and mind the cat.
```

Make some candidates and listen:

```sh
cd ~/cutaway/projects/dockside            # or add --project dockside, or --shared
cutaway voice audition hana --count 6
cutaway voice play hana
cutaway voice keep hana calm 3
```

None of them right? `--seed 100` gives six different ones. If they're all wrong
in the same way, change the description, or [cast from somewhere else](#when-they-all-sound-the-same).

`keep` writes `hana/calm.wav` beside the description. **That file is the voice.**
Back it up; replacing it changes how she sounds from then on. The auditions
are in the cache, and go when it's emptied.

### When they all sound the same

Qwen3-TTS invents a narrow range of women, narrowest when they're young: other models do better,
and real people better still. In order of effort:

**Change the description.** 15 to 40 words that settle several things at once:

| Say | Such as | Rather than |
|---|---|---|
| an age in years, 50 or over for weight | woman of 62 | mature |
| pitch and texture | low contralto, a little grain | warm, smoky, sultry |
| where she's from | Black American woman from Memphis; Glaswegian; Lagos-born | exotic |
| who she's talking to, and why | a mother who has caught her grown son lying | stern |
| pace | slow, exact, long pauses | confident |

**Use the other model.** The same description, put beside the first ones:

```sh
cutaway voice audition odile --count 6
cutaway voice audition odile --count 6 --from voxcpm --add
```

**Cast a person.** The candidates are people from a library, each saying her text:

```sh
cutaway voice audition odile --from donated --pitch low --count 8
cutaway voice audition odile --from donated --pitch low --count 8 --seed 2    # the next eight
cutaway voice audition odile --from accents --accent Indian --sex woman
cutaway voice audition odile --from ~/aunt.wav                                # your own recording
```

| `--from` | Who | Known about them | Credit |
|---|---|---|---|
| `qwen`, `voxcpm` | invented | your description | none |
| `donated` | 228 people who gave their voices for this, CC0 | pitch | none |
| `accents` | 108 speakers from the VCTK Corpus, CC BY 4.0, most in their twenties | age, sex, accent, place, pitch | needed |
| a recording, or a folder of them | people who agreed to it | pitch | up to them |

`--pitch` is `deep`, `low`, `middle`, `high`, or a range in Hz such as `150-190`. Women mostly
speak between 165 and 255, men between 85 and 155; a low woman is `low`. Nobody wrote
down the ethnicity of anyone in either library, so casting for that is done by ear.
`cutaway voice people accents` lists everyone.

The description isn't used for a recorded person. Nor is `--act` for their other moods: write
text that's hard to say calmly. `voice keep` says when a credit is owed, and `voice list` after
that. `from: voxcpm` in a voice.yaml is the same as typing it.

### Telling them apart

Each candidate is compared with everyone already cast: `most like hana, 0.82`. At 0.75 or more
the two are easily mixed up. For the whole cast:

```sh
cutaway voice compare
```

## 3. Add moods

A line copies the delivery of its clip, so a character needs a clip for each
mood you use. Make `calm` first.

```sh
cutaway voice audition hana annoyed --count 6
cutaway voice audition hana annoyed --count 6 --act
```

- Without `--act`, her calm voice speaks the mood's text. It's always her, but
  the acting is mild. Write text that's hard to say calmly.
- With `--act`, the voice is designed again from the description plus the
  mood's `style`. The acting is stronger, and it may be a slightly different
  person.

Each candidate prints a **match** with the calm clip: 1.00 is the same voice.
Take the best acted one that still sounds like her, then
`cutaway voice keep hana annoyed 2`.

## 4. Speak a scene

```yaml
lines:
  - hana: Harbour office. We open at nine.
  - hana (annoyed): Feet off the desk.
```

```sh
cutaway speak ds0001 --dry-run    # what it would generate
cutaway speak ds0001
cutaway render ds0001 --draft --open
```

Each line is scored against the character's calm clip. One below 0.75 is tried
again, up to four times, and the best is kept. Anything still low is listed, so
you know what to listen to. 0.75 is a starting point: once you've heard a few
dozen lines, raise or lower it with `--match`.

Parts stretch to fit the speech, so nothing needs retiming.

Lines are saved in the scene's `lines/` folder and only made again when their
words, mood or voice change. Back that folder up too.

### Fixing a line

| Problem | Fix |
|---|---|
| Wrong emphasis or an odd noise | add `take: 1` (then 2, 3…) to the line |
| A name said wrong | `say: "Ott-oh"`, or add it to `pronounce` in project.yaml |
| Too flat | give it a mood |
| Rushed | split it into two lines, or put a comma or … where the breath goes |
| You'd rather do it yourself | record it into `lines/`, then `say: mine.wav` |

To use a recording itself as the clip, with the person's permission:
`cutaway voice keep bob calm bob.wav --text "Exactly what the recording says."`

## Acting

Chatterbox, by Resemble AI, is released under the MIT licence and runs in 8 GB. It
speaks from the same clips as Qwen3-TTS but acts more, and a mood can say by how much.
It speaks English and 22 other languages (Arabic, Chinese, Danish, Dutch, Finnish,
French, German, Greek, Hebrew, Hindi, Italian, Japanese, Korean, Malay, Norwegian,
Polish, Portuguese, Russian, Spanish, Swahili, Swedish and Turkish). Its output
carries an inaudible watermark that marks it as generated.

```sh
scripts/install-voices.sh --chatterbox
```

Then, in the voice.yaml:

```yaml
speaker: chatterbox
moods:
  calm: {text: "The harbour office opens at nine."}
  annoyed: {text: "Feet. Off. The desk.", act: 0.9}
```

`act` runs from 0.25 to 2; 0.5 is plain, and above 0.6 the pace is slowed to
match. Auditions for moods other than calm use it too. Changing `speaker` or `act`
generates that character's lines again. Casting (designing the calm clip, and
comparing voices) still uses Qwen3-TTS or VoxCPM2.

Other open models were weighed for this: IndexTTS2 acts well but its licence needs
the makers' agreement for commercial use, and Higgs Audio v2 needs more than 8 GB.

## Memory

The models stay loaded between jobs, so the second and later lines in a session start
at once. They're unloaded 10 minutes after the last job; set how long with
`cutaway config set voice_idle MINUTES` (0 loads them for every job, as a separate
program each time), or unload them now with `cutaway voice stop`. Their messages are
in `~/.local/share/cutaway/run/`.

On a GPU under 12 GB, only one model is loaded at a time, and a model in one
environment is unloaded before another environment's is used. The 1.7B models are reported to use between
4 and 6 GB, which fits in 8 GB if games and other GPU programs are closed;
`speak` prints the most it used.

With a 6 GB card, or an out of memory error, add `size: 0.6B` to a voice.yaml.
Lines then use the smaller model. Auditions without `--act` do too; designing a
voice always needs the 1.7B one, so close everything else for that. Changing
the size generates that character's lines again.

VoxCPM2's makers give it as about 8 GB. With less free than it needs, Cutaway makes its
candidates on the CPU, slowly. It is only used for casting.

## Uploading

YouTube asks for a label when realistic synthetic content could be taken for a
real person or event. Invented voices for invented characters generally aren't
that, but the rules change, so read the question when you upload.

## Troubleshooting

- **`no CUDA device`**: `nvidia-smi` must work first. After a kernel or driver
  update, reboot. Then check the environment by itself:
  `~/.local/share/cutaway/voice/bin/python -c 'import torch; print(torch.cuda.is_available())'`
- **`CUDA out of memory`**: see [Memory](#memory).
- **A download stops**: run `scripts/install-voices.sh` again; it carries on.
- **A line runs on, or ends in noise**: the tool retries lines that are far too
  long. If one gets through, use `take: 1`.
- **`the voice model stopped`**: the model's own message is printed above it.
- **`the voice server ...`**: its messages are in `~/.local/share/cutaway/run/voice-NAME.log`.
  `cutaway voice stop` and try again.
- **A warning about flash-attn**: ignore it. It's an optional speed-up.
- **Start again**: delete `~/.local/share/cutaway/voice` and rerun the script.
  After an update to `scripts/*-requirements.txt`, delete `voice-voxcpm` and `voice-chatterbox` beside it too,
  and rerun with `--all --no-models`: the models stay where they are.
