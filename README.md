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
- Without voices it still works: captions are timed to be read.
- Only what changed is drawn again.

## Install

```sh
sudo pacman -S --needed ffmpeg python espeak-ng uv sox
scripts/install.sh            # the cutaway command
cutaway config set root ~/cutaway
cutaway doctor
```

Character voices need a speech model as well: [docs/voices.md](docs/voices.md).

## Where things are

```
~/cutaway/                        the root: your work
  voices/                         voices any project can use
  projects/PROJECT/
    project.yaml  voices/  shots/  art/  fonts/  styles/  templates/
    scenes/SCENE/
      scene.yaml  shots/  lines/
      render/                     the finished film

~/.local/share/cutaway/           the application's own files
  config.yaml  app/  voice/  models/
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

- [docs/workflow.md](docs/workflow.md): a film from start to finish
- [docs/scenes.md](docs/scenes.md): project.yaml and scene.yaml, in full
- [docs/cards.md](docs/cards.md): title cards, their styles, and making your own
- [docs/voices.md](docs/voices.md): setting up and using character voices
- [docs/usage.md](docs/usage.md): the commands, the folders and the config
- [docs/todo.md](docs/todo.md)

## Tests

```sh
python3 -m pytest
```

The speech model is stood in for by tests/stubs, so no GPU is needed.
