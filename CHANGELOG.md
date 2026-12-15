# cutaway CHANGELOG

Last updated: 20261215

---

## Unreleased

### Added: films from an episode file
- Views, camera moves, cut-outs, effects, title and credit cards, captions and sound, described in series.yaml and episode.yaml.
- Conversations choose their own cuts between the views they're given.
- Rooms, effects and a title fanfare, all synthesised; audio files can be used as well.
- `frame` opens a page for framing shots by eye; `plan`, `board`, `still` and `check` show an episode before it's rendered.
- `render` reuses every cut that hasn't changed, and writes subtitles and a transcript beside the film.

### Added: character voices
- A voice is designed from a description, saved as a clip for each mood, and used for every line.
- Generated lines are compared with the saved voice and tried again when they stray.
- Recordings can stand in for a voice or a single line; placeholder speech fills in for timing.
