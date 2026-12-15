# Commands

EPISODE is an episode's folder: a path, or its name from anywhere in the series.

| Command | What it does |
|---|---|
| `new FOLDER TITLE [--number N]` | starts an episode, and a series.yaml if there's none above it |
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
| `list` | the moves, effects, rooms and sounds there are |
| `doctor` | checks ffmpeg, the GPU and the voice environment |

`plan`, `check`, `board`, `still`, `speak` and `render` also take `--shots DIR`
to read pictures from elsewhere, and `--scratch` to fill in missing voices with
placeholder speech, for judging timing.

`render` writes, beside the .mp4, an .srt for upload and a transcript in
Markdown.

## Where things go

```
video/
  series.yaml            cast, fonts, title card, credit
  voices/nyah/           voice.yaml and a clip for each mood: keep in git
  kc0002/
    episode.yaml
    lines/               generated speech: keep in git, so a film can be made again exactly
  build/  dist/          drawn cuts and finished films: leave out of git
```

Environment variables: `CUTAWAY_SHOTS` (a folder of pictures, over the one in
the files) and `CUTAWAY_VOICE_PYTHON` (the voice environment's Python).
