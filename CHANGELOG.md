# cutaway CHANGELOG

Last updated: 20261215

---

## Unreleased

### Changed: one root, one cache
- Work is in the config's `root`: `projects/PROJECT/scenes/SCENE/`, with shots, lines and the finished film in the scene's own folder.
- The config, both Python environments, the models and everything that can be made again are in `~/.local/share/cutaway`.
- series.yaml is project.yaml, episode.yaml is scene.yaml, and a scene is made of `parts`.
- A scene is found by its name from any folder.
- `clean` empties the cache.

### Added: opening and closing parts
- A project's `opening` and `closing` go round every scene; a scene can replace them or leave them out.
- The `sign` card: the project's name and subtitle in lit tube, with a `neon` sound.
- A scene can lay its own `cards`, `look`, `pace`, `sound` and `fonts` over the project's.

### Added: shared voices
- `voices/` in the root holds voices any project can use; `voice --shared` works on them.
- `voice play` plays auditions and kept clips.

### Added: films from a text file
- Views, camera moves, cut-outs, effects, title and credit cards, captions and sound, described in project.yaml and scene.yaml.
- Conversations choose their own cuts between the views they're given.
- Rooms, effects and a title fanfare, all synthesised; audio files can be used as well.
- `frame` opens a page for framing shots by eye; `plan`, `board`, `still` and `check` show a scene before it's rendered.
- `render` reuses every cut that hasn't changed, and writes subtitles and a transcript beside the film.

### Added: character voices
- A voice is designed from a description, saved as a clip for each mood, and used for every line.
- Generated lines are compared with the saved voice and tried again when they stray.
- Recordings can stand in for a voice or a single line; placeholder speech fills in for timing.
