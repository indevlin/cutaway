# Cutaway

Makes films from still pictures. A scene is one text file: which picture,
where the camera looks, and who says what. Cutaway works out the timing, moves
the camera, cuts between angles, speaks the lines in each character's own
voice, adds captions and sound, and writes an .mp4 ready to upload.

- The camera moves; the people don't have to. Pushes, pans, tilts, held-camera
  drift, and people lifted off their background so the two shift apart.
- Conversations cut themselves: to whoever speaks, away during a long line,
  never back to the angle already showing.
- Every character has one saved voice. Each new line is compared with it and
  tried again if it strays.
- Voices are invented from a description by a choice of models, or cast from recordings of
  people who agreed to it, and compared so that no two are mixed up.
- Without voices it still works: captions are timed to be read.
- One scene can be several films: a YouTube video, a Short, a Reel, a square post,
  each with its own framing where it needs one.
- A window, a terminal interface, and commands.
- Only what changed is drawn again.

## Install

```sh
sudo pacman -S --needed ffmpeg python espeak-ng uv sox
scripts/build.sh --deps --install   # one binary: in dist/, and as ~/.local/bin/cutaway
cutaway config set root ~/cutaway
cutaway doctor
```

Character voices need a speech model as well: [docs/voices.md](docs/voices.md).

## Where things are

```
~/cutaway/                        the root: your work
  voices/                         voices any project can use
  projects/PROJECT/
    project.yaml
    global/                       characters/  voices/  shots/  styles/  templates/
    resources/                    fonts/  art/  docs/
    scenes/SCENE/
      scene.yaml  shots/  lines/
      render/                     the finished film

~/.local/share/cutaway/           the application's own files
  config.yaml  voice/  voice-voxcpm/  models/
  cache/                          everything that can be made again
```

Nothing about a project goes in this repository.

## A first scene

```sh
cutaway new kumocrew/kc0002 'Definitely a rescue'
cp PICTURES ~/cutaway/projects/kumocrew/scenes/kc0002/shots/
cutaway frame kc0002              # click on shots to make views
$EDITOR ~/cutaway/projects/kumocrew/scenes/kc0002/scene.yaml
cutaway board kc0002              # every cut on one sheet
cutaway speak kc0002              # generate the lines
cutaway render kc0002 --draft     # half size, quickly
cutaway render kc0002             # render/kc0002.mp4, with captions and a transcript
```

## Documentation

Start at [docs/index.md](docs/index.md). The same pages are in the window's Help
menu, under `?` in the terminal interface, and in `cutaway help`.

## Building

```sh
scripts/build.sh              # dist/Cutaway-VERSION-linux or -macos, an archive of it, and checksums
scripts/build.sh --install    # and puts the command in ~/.local/bin
```

`--deps` installs the Python packages it needs, `--check` runs the tests first, and
`--clean` empties `build/` and `dist/`. On Windows, `scripts\build.ps1` takes `-Deps`,
`-Check`, `-Clean` and `-Install`. Commands start quicker from a checkout, with the
packages in pyproject.toml installed: `python3 run.py COMMAND`.

## Tests

```sh
python3 -m pytest
```

The speech model is stood in for by tests/stubs, so no GPU is needed.
