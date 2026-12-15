# Commands

A project is a folder with a `series.yaml`. EPISODE is an episode's name from
anywhere in its project, `PROJECT/EPISODE` from anywhere else, or a path. A path
that isn't a name starts with `/`, `~`, `./` or `../`.

| Command | What it does |
|---|---|
| `new EPISODE TITLE [--number N]` | starts an episode, and its project if that's new |
| `frame EPISODE\|PICTURES` | opens a page for framing shots: click to aim, scroll to zoom, Shift-drag a cut-out box, copy the view |
| `plan EPISODE` | the timeline as text: every cut, line and time |
| `board EPISODE` | every cut on one sheet |
| `check EPISODE` | missing pictures, sounds and voices |
| `still EPISODE SECONDS [FILE] [--clean]` | one frame, for a poster or a comic panel; `--clean` leaves out the caption |
| `speak EPISODE [--dry-run] [--tries N] [--match M] [--prune]` | generates lines that have no recording yet |
| `render EPISODE [--draft] [--captions burn\|file\|none] [--out FILE]` | makes the film |
| `voice list` | the characters that have voices |
| `voice audition WHO [MOOD] [--count N] [--act]` | makes candidates for a voice clip |
| `voice keep WHO MOOD NUMBER\|FILE` | makes one of them the clip |
| `projects` | the projects there are, and their episodes |
| `config [set KEY VALUE ...\|get KEY\|path\|init]` | shows or changes the config |
| `list` | the moves, effects, rooms and sounds there are |
| `doctor` | checks the config, ffmpeg, the GPU and the voice environment |

The `voice` commands use the project you're in, or `--project NAME`.

`plan`, `check`, `board`, `still`, `speak` and `render` also take `--shots DIR`
to read pictures from elsewhere, and `--scratch` to fill in missing voices with
placeholder speech, for judging timing.

`render` writes, beside the .mp4, an .srt for upload and a transcript in
Markdown.

## Config

`~/.config/cutaway/config.yaml`, or the file in `$CUTAWAY_CONFIG`. Edit it, or:

```sh
cutaway config set projects ~/films shots ~/pictures/films
cutaway config
```

| Key | Holds | Not set |
|---|---|---|
| `projects` | the video projects | episodes are only found from inside their project |
| `shots` | screenshots | each series or episode gives a full path, or a `./` one |
| `build` | drawn cuts | `build` in each project |
| `dist` | finished films | `dist` in each project |
| `voice_env` | the speech model's Python environment | no generated voices |
| `models` | the speech models | Hugging Face's own cache |

`build` and `dist` can be a full path too; each project then gets a folder there.

`$CUTAWAY_PROJECTS`, `$CUTAWAY_SHOTS` and so on win over the file.

## A project

```
PROJECT/
  series.yaml            cast, fonts, title card, credit
  voices/nyah/           her description (voice.yaml) and a clip for each mood: keep in git
  kc0002/
    episode.yaml
    lines/               generated speech: keep in git, so a film can be made again exactly
  build/  dist/          drawn cuts and finished films: leave out of git
```
