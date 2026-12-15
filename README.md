# Cutaway

Makes films from still pictures. An episode is one text file: which picture,
where the camera looks, and who says what. Cutaway works out the timing, moves
the camera, cuts between angles, speaks the lines in each character's own
voice, adds captions and sound, and writes an .mp4 ready to upload.

- The camera moves; the people don't have to. Pushes, pans, tilts, held-camera
  drift, and people lifted off their background so the two shift apart.
- Conversations cut themselves: to whoever speaks, away during a long line,
  never back to the angle already showing.
- Every character has one saved voice. Each new line is compared with it and
  tried again if it strays.
- Without voices it still works: captions are timed to be read.
- Only what changed is drawn again.

## Install

```sh
sudo pacman -S --needed ffmpeg python espeak-ng uv sox
scripts/install.sh            # the cutaway command
cutaway config set projects FOLDER shots FOLDER
cutaway doctor
```

Character voices need a speech model as well: [docs/voices.md](docs/voices.md).

## Projects

A project is a folder with a `series.yaml`. Everything that belongs to a film is
in it: the cast, its voices, its fonts and art, and a folder for each episode.
Nothing about a project goes in this repository.

The config file, `~/.config/cutaway/config.yaml`, says where projects,
screenshots and output are: [docs/usage.md](docs/usage.md#config).

## A first episode

```sh
cutaway new kumocrew/kc0002 'Definitely a rescue'    # in the projects folder
cd "$(cutaway config get projects)/kumocrew"
cutaway frame kc0002              # click on shots to make views
$EDITOR kc0002/episode.yaml
cutaway board kc0002              # every cut on one sheet
cutaway speak kc0002              # generate the lines
cutaway render kc0002 --draft     # half size, quickly
cutaway render kc0002             # dist/kc0002.mp4, .srt and a transcript
```

## Documentation

- [docs/episodes.md](docs/episodes.md): series.yaml and episode.yaml, in full
- [docs/voices.md](docs/voices.md): setting up and using character voices
- [docs/usage.md](docs/usage.md): the commands
- [docs/todo.md](docs/todo.md)

## Tests

```sh
python3 -m pytest
```

The speech model is stood in for by tests/stubs, so no GPU is needed.
