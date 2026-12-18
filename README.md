# Cutaway

[![Release](https://img.shields.io/github/v/release/indevlin/cutaway?style=flat-square)](https://github.com/indevlin/cutaway/releases)
[![Platform](https://img.shields.io/badge/platform-Linux%20%7C%20Windows%20%7C%20macOS-blue?style=flat-square)](docs/start.md)
[![License](https://img.shields.io/github/license/indevlin/cutaway?style=flat-square)](LICENSE)
[![Discord](https://img.shields.io/badge/Discord-Indevlin-5865F2?style=flat-square)](https://discord.indevlin.com)

Makes films from still pictures. A scene is one text file: which picture,
where the camera looks, and who says what, filled in as a form in the window or
written by hand. Cutaway works out the timing, moves
the camera, cuts between angles, speaks the lines in each character's own
voice, adds captions and sound, and writes an .mp4 ready to upload.

![Part of a scene made from three drawings](docs/images/scene.gif)

- The camera moves; the people don't have to. Pushes, pans, tilts, held-camera
  drift, and people lifted off their background so the two shift apart.
- Conversations cut themselves: to whoever speaks, away during a long line,
  never back to the angle already showing.
- Every character has one saved voice, made on your own computer. Each new line
  is compared with it and tried again if it strays.
- Voices are invented from a description by a choice of models, or cast from recordings of
  people who agreed to it, and compared so that no two are mixed up.
- Without voices it still works: captions are timed to be read.
- One scene can be several films: a YouTube video, a Short, a Reel, a square post,
  each with its own framing where it needs one.
- A window where every setting is a field with what it can be, a terminal
  interface, and commands.
- Only what changed is drawn again.

![The window, with a scene's preview](docs/images/window.png)

| | |
|---|---|
| ![Framing a picture by eye](docs/images/framing.png) | ![Every cut on one sheet](docs/images/storyboard.png) |
| ![A neon title card](docs/images/cards.png) | ![The terminal interface](docs/images/terminal.png) |

## Install

Cutaway needs [ffmpeg](https://ffmpeg.org/download.html). Download the archive for Linux,
Windows or macOS from the [releases page](https://github.com/indevlin/cutaway/releases),
unpack it, and run `cutaway`. With nothing after it, it opens the window.
[Getting started](docs/start.md) has the details for each system.

Character voices need a speech model and an NVIDIA GPU as well:
[docs/voices.md](docs/voices.md).

## A first scene

```sh
cutaway config set root ~/cutaway
cutaway new dockside/ds0001 'The night shift'
cp PICTURES ~/cutaway/projects/dockside/scenes/ds0001/shots/
cutaway frame ds0001              # click on shots to make views
$EDITOR ~/cutaway/projects/dockside/scenes/ds0001/scene.yaml
cutaway board ds0001              # every cut on one sheet
cutaway speak ds0001              # generate the lines
cutaway render ds0001 --draft     # half size, quickly
cutaway render ds0001             # render/ds0001.mp4, with captions and a transcript
```

Or do all of it in the window. [From nothing to a finished film](docs/workflow.md) goes
through a whole one.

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

## Made with Cutaway

- **Kumo Crew**, a comic series in ongoing development. Its films are on
  [YouTube](https://www.youtube.com/@KumoCrewTales), and its episodes on
  [kumocrew.org](https://kumocrew.org).

## Documentation

Start at [docs/index.md](docs/index.md). The same pages are in the window's Help
menu, under `?` in the terminal interface, in `cutaway help`, and on the
[wiki](https://github.com/indevlin/cutaway/wiki).

## Building and testing

```sh
git clone https://github.com/indevlin/cutaway.git
cd cutaway
scripts/build.sh --deps       # one binary, in dist/
python3 -m pytest
```

On Windows, `scripts\build.ps1 -Deps`. The options, and how releases are made, are in
[docs/building.md](docs/building.md). The speech model is stood in for by tests/stubs, so
the tests need no GPU.

## Questions and bugs

Run it with `--debug` to get a log to attach: it leaves out passwords, tokens and keys.
See [docs/problems.md](docs/problems.md).


Questions, bug reports and ideas are welcome on the Indevlin Discord,
**[discord.indevlin.com](https://discord.indevlin.com)**, or by email to
support@indevlin.com.

## License

Cutaway is open source, under the [MIT License](LICENSE). What it's built on keeps its own
licenses, listed in [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md).

## Disclaimer

Cutaway is provided "as is", without warranty of any kind, express or implied, including the warranties of merchantability, fitness for a particular purpose and non-infringement. In no event shall Indevlin, LLC or the authors be liable for any claim, damages or other liability, including loss of data, work or income, arising from the use of or inability to use Cutaway, whether in an action of contract, tort or otherwise. You are responsible for having the rights to the pictures, recordings, voices and music you use, for the films you publish, and for following the terms of any service you upload them to.
