# cutaway CHANGELOG

Last updated: 20261215

---

## Released in 20261215

### Added: a walkthrough
- docs/workflow.md makes a film from start to finish. Tests run its files and check every command in the documentation.

### Changed: one root, one cache
- Work is in the config's `root`: `projects/PROJECT/scenes/SCENE/`, with shots, lines and the finished film in the scene's own folder.
- The config, both Python environments, the models and everything that can be made again are in `~/.local/share/cutaway`.
- series.yaml is project.yaml, episode.yaml is scene.yaml, and a scene is made of `parts`.
- A scene is found by its name from any folder.
- `clean` empties the cache.

### Added: cards and styles
- Cards are named in project.yaml, each with a style, its settings, its length and its sounds. `opening: [series, scene]` puts them round every scene.
- Nine styles: neon, stencil, banner, plain, strip, terminal, credits, picture and thumb, with colours from the project's palette.
- Styles of your own, as layers, in a project's `styles/` or the root's. `card` lists, draws, plays, adds and copies them.
- `card freeze` keeps a card as a clip, so every scene has the same one.
- A neon word can go out for good, with a `fizzle`.
- Four fonts are included, so a new project renders as it is.

### Added: scene templates
- `new` starts from the project's `templates/default`; `--template` and `--like` start from another template or a scene.
- `template save` makes a template from a scene.

### Fixed: captions shown twice
- The .srt is no longer beside a film that has its captions in the picture, where players load it by themselves.

### Fixed: silent films
- `render` says when lines have no speech yet, and the command that makes it.

### Changed: scenes can differ from their project
- A scene can lay its own `cards`, `palette`, `look`, `pace`, `sound` and `fonts` over the project's.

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
