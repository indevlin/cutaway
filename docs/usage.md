# Commands

SCENE is a scene's name; `PROJECT/SCENE` when two projects have one called that;
or a path, which starts with `/`, `~`, `./` or `../`. They all work from any
folder.

| Command | What it does |
|---|---|
| `new [PROJECT/]SCENE TITLE [--number N]` | starts a scene, and its project if that's new |
| `projects` | the projects there are, and their scenes |
| `frame SCENE\|PICTURES` | opens a page for framing shots: click to aim, scroll to zoom, Shift-drag a cut-out box, copy the view |
| `plan SCENE` | the timeline as text: every cut, line and time |
| `board SCENE` | every cut on one sheet |
| `check SCENE` | missing pictures, sounds and voices |
| `still SCENE SECONDS [FILE] [--clean]` | one frame, for a poster or a comic panel; `--clean` leaves out the caption |
| `speak SCENE [--dry-run] [--tries N] [--match M] [--prune]` | generates lines that have no recording yet |
| `render SCENE [--draft] [--open] [--captions burn\|file\|none] [--out FILE]` | makes the film |
| `voice list` | the characters that have voices |
| `voice audition WHO [MOOD] [--count N] [--act]` | makes candidates for a voice clip |
| `voice play WHO [MOOD] [NUMBER\|kept]` | plays them |
| `voice keep WHO MOOD NUMBER\|FILE` | makes one of them the clip |
| `config [set KEY VALUE ...\|get KEY\|path\|init]` | shows or changes the config |
| `clean [PROJECT[/SCENE]]` | empties the cache |
| `list` | the moves, effects, rooms and sounds there are |
| `doctor` | checks the config, ffmpeg, the GPU and the voice environment |

`voice` commands use the project you're in, or `--project NAME`; `--shared` is
for voices every project can use.

`plan`, `check`, `board`, `still` and `render` also take `--scratch`, which
fills in missing voices with placeholder speech, for judging timing.

## Where things are

The application's own files:

```
~/.local/share/cutaway/
  config.yaml
  app/                     the command's Python environment
  voice/                   the speech model's
  models/                  the speech models
  cache/PROJECT/SCENE/     drawn cuts, drafts, storyboards, auditions
```

Your work, in the `root` you choose:

```
ROOT/
  voices/NAME/             voices any project can use
  projects/PROJECT/
    project.yaml           cast, fonts, cards, opening and closing
    voices/NAME/           this project's voices; they come before shared ones
    shots/  art/  fonts/   what its scenes share
    scenes/SCENE/
      scene.yaml
      shots/               its pictures
      masks/  art/         its own, if it has any
      lines/               its generated speech
      render/              SCENE.mp4, SCENE.srt, SCENE.transcript.md, stills
```

Only finished files go in `render/`. Everything in the cache can be made again,
so `cutaway clean` is always safe. Keep `voices/` and `lines/`: generating them
again gives a different reading.

## Config

```sh
cutaway config set root ~/cutaway
cutaway config
```

| Key | Holds | Not set |
|---|---|---|
| `root` | projects and shared voices | nothing works until it is |
| `cache` | everything that can be made again | `cache`, beside the config |
| `models` | the speech models | `models`, beside the config |

`$CUTAWAY_ROOT`, `$CUTAWAY_CACHE` and `$CUTAWAY_MODELS` win over the file.
`$CUTAWAY_HOME` moves the application's own folder.
