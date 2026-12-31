# cutaway CHANGELOG

Last updated: 20261231

---

## Released in 20261231

### Added: over
- A part's `over` lays video clips, pictures and effects on top of its picture: sparks, a flare, a warning sign, smoke. Each has `at`, `for`, `blend` (`normal`, `screen`, `add`, `multiply`), `opacity`, `box`, `fade`, `loop`, `skip` and `speed`. A WebM, MOV, GIF or PNG keeps its see-through parts.
- Effects drawn by Cutaway, with no file: `flash`, `grain`, `glitch`, `scanlines` and `tint`, with `amount` and `color`.
- Clips are found beside the scene, in its `clips/`, or in the project's `global/clips/`. The window has a list of layers for each part.

### Added: times from the end
- `at: end-0.5` works for sounds, and for lines in a part with `for`; so do `start` and `end` on a card's layers. Before, a sound at `end-0.5` stopped `cutaway plan` with a Python error.

### Added: sound files
- Sound files and music are found in the scene's `sounds/` and the project's `global/sounds/`, in folders too: `global/sounds/impacts/hit.wav` is `impacts/hit.wav`. Before, the window listed files in a project's `sounds/` that a film then couldn't find.
- `cutaway list` shows the project's sound files and clips, and a scene's own with `cutaway list SCENE`. The window offers them in its dropdowns.
- `cutaway check` says when music is missing.

### Fixed
- Chatterbox stopped with "'NoneType' object is not callable" as it loaded: its watermarker needs `pkg_resources`, which setuptools no longer has. The voice worker now stands in for it.

### Security
- The voice environments move to torch 2.15, Pillow 13 and setuptools 84; Chatterbox's to transformers 5.27 and diffusers 0.44, and VoxCPM's to datasets 5.2. Lines marked `# override` in `scripts/*-requirements.txt` are newer than the model packages ask for, and `install-voices.sh` installs them anyway.
- gradio, and the web server it brings, is left out of the voice environments (`scripts/voice-excludes.txt`): only the models' demos use it.
- Pillow 13 or later is required.

## Released in 20261221

### Changed: the Sponsor button
- It comes from the indevlin organisation's defaults; this repository's `.github/FUNDING.yml` is gone.

### Removed: macOS
- No macOS build any more: releases are for Linux and Windows. Cutaway may still run on macOS from the source, but nothing is done for it there.
- The macOS application bundle, its settings folder under `~/Library/Application Support` and its documentation are gone. Settings are where Linux keeps them.
- Cutaway no longer adds Homebrew's folders to PATH, or offers `afplay` as the audio player.

### Fixed
- A scene can be named by a Windows path, such as `C:\films\show\scenes\ep1` or `.\ep1`.
- The tests run on Windows.

### Changed: workflows
- Tests run on Linux and Windows on every push to dev, and no longer on macOS or again on main, which only ever gets what dev has. Nothing is built for them.
- Release builds only from a tag on a commit main has. A run on a branch, or on a tag main doesn't have, stops before building.

### Changed: built on
- indevlin-appkit 20261221
- indevlin-conduits 20261221

### Changed: the window is built on indevlin-appkit
- The window's frame, its look, Help, the `help` command and the debug log come from [indevlin-appkit](https://github.com/indevlin/indevlin-appkit), a submodule in `vendor/indevlin-appkit`, shared with Pressroom, Proprietor and Indevlin Game Studio. Clone with `--recurse-submodules`, or run `git submodule update --init` in a copy that has none.
- Cutaway keeps its colours. In light colours the buttons' and the tree's icons are drawn dark; they were drawn in the dark colours' ink. The drop-down arrow and the tree's arrows follow the colours too, and the Help window shows typographic quotes.

### Added
- **Scene > Export to Pressroom site…** asks which site (remembered for each project), writes the website files and runs Pressroom on them. `cutaway pressroom SCENE --site FOLDER` does the same from a terminal.
- Chatterbox (Resemble AI, MIT) can speak a voice's lines: `speaker: chatterbox` in voice.yaml, with `act` on a mood for how much it acts. English and 22 other languages, in 8 GB. `scripts/install-voices.sh --chatterbox` sets it up.
- The first sound played asks which program plays it, and keeps the choice; **View → Audio player…** changes it.
- Comic pages: made from a scene's views and lines, or from pictures such as screenshots (`cutaway comic new`), arranged in the window by dragging panels, bubbles, captions and sound effects, and kept in a file beside the panels to reopen. `cutaway comic draw` draws them for the scene's website, where Pressroom makes them an episode.
- `music` in scene.yaml lays tracks under parts, fading in and out, looping, and dropping while anyone speaks.
- Tests run on Linux, Windows and macOS on every push to dev and main.

### Changed
- The speech models stay loaded between jobs, for 10 minutes after the last one (`voice_idle` in the config; 0 for the old way). `cutaway voice stop` unloads them now.

### Fixed
- `cutaway export SCENE` works before the config's root is set.

## Released in 20261218

**20261218: Initial Public Release.** Everything below is part of it.

### Added: the script as a form
- In the window, **Script** and **Project file** are forms: a field for every setting, with views, parts, lines, sounds, cards, cast and targets folding away under their own headings. Add, remove and move up or down anywhere in a list.
- Dropdowns start on none and list everything there is: views, cast, cards, card styles, sounds, pictures, effects, rooms and moves. A field on none isn't written.
- A part can be one view, a conversation or a card; a line a line, pause, cut or sound. A card shows its style's settings with their defaults.
- **Edit as text** shows the YAML as before, comments and all. Saving from the form leaves comments out, and asks first.
- Double-clicking a cut in **Preview** opens its part in the form.

### Added: light and dark
- **View → Colours** chooses Light, Dark or the system's setting. `CUTAWAY_THEME` does the same for one run.
- The tree on the left is shared with Pressroom.

### Added: a log to send with a problem
- `--debug` (or `CUTAWAY_DEBUG=1`) writes everything Cutaway does to a log file, and says where, leaving out passwords, keys, tokens and other secrets. See docs/problems.md.

### Added: disclaimer
- **Help → About** and the new DISCLAIMER file say Cutaway comes with no warranty and no liability.

### Changed: documentation
- Every command and option is documented, and a test keeps it so.

### Fixed
- Opening a project with no shared folder set no longer fails on the **Voices** tab.

### Added: casting
- `voice audition --from` picks what makes the candidates: `qwen` as before, `voxcpm`, a second model that works from the description, `donated` or `accents`, which are recordings of people, or a recording of your own.
- `--pitch`, `--accent` and `--sex` pick among recorded people, and `voice people` lists them. What a recording says is written down by itself.
- Each candidate says who in the cast it sounds most like. `voice compare` does it for everyone.
- `--add` keeps the candidates that are there, to hear two sources side by side.
- `from:` in voice.yaml sets a voice's source. A kept clip records where it was `made`, and `voice list` gives the credit it needs.
- The window's Voices page has all of this, and makes other candidates with **set 2**, where it made the same ones again.
- `scripts/install-voices.sh --voxcpm`, `--library` and `--all`.

### Changed
- A smaller set of candidates no longer leaves old ones from a bigger set behind it.

### Changed: the window is the default
- `cutaway` with nothing after it opens the window, from the source and as a binary. With no desktop, as over SSH, it lists the commands.

### Changed: open source
- Cutaway is under the MIT License.
- Releases for Linux, Windows and macOS are built on GitHub, with checksums.
- The documentation has pictures, in the Help window too, and is copied to the wiki.

### Changed: builds
- A build is kept only after it has run a few commands and opened its window.
- The macOS build is an application. On Windows a double-click shows no console, and commands in a terminal print as before.
- On Linux the binary uses the system's own font libraries, so a newer system's font settings work.
- Files and output are UTF-8 on every system.
- On macOS, ffmpeg from Homebrew is found when the application is opened from the Finder.

### Added: characters
- A character any scene can use has a folder in the project's `characters/`, with its pictures, masks and views. `character new WHO --from SCENE` makes one from a scene, and leaves the scene as it was.
- A look is a character in another outfit, from the scene numbered in its `from`, or where a scene asks for it.
- A picture in a scene's `shots/` with the same name as a character's is used instead, in that scene.
- `listed: false` keeps someone off the project's cast list. Scenes still credit them.
- `check` says when a picture is see-through in places, which are black in a film.

### Added: global and resources
- A project is sorted into `scenes/`, `global/` for what any scene can use, and `resources/` for fonts, art, notes and reference material.
- `cutaway sort PROJECT --go`, or a right-click on the project, moves an older project's folders. None of its files change, and it works the same unsorted.
- The window lists files under those three headings, and says what each folder is for.

### Fixed
- The window hung for good on a scene with speech when Cutaway was started in the background of a terminal. ffmpeg asked that terminal for its keyboard and was stopped.
- Speech is measured once, not at every refresh.
- The window froze after making a scene, and each time it got the focus, for as long as it took to read every picture again. Pictures are read once, in the background, and nothing is read again unless a file changed.

### Changed
- A scene's `cast` entry is laid over the project's, where it used to replace it.

## Released in 20261216

### Added: every file in the window
- The left of the window is a tree of each project's scenes, folders and files. Pictures, films and text are shown, and text can be edited.
- Files can be dropped on a scene or a folder to add them. Files, folders, scenes and projects can be renamed, copied, moved by dragging, and deleted to the wastebasket.
- Renaming or moving a picture changes every `shot:` and path that names it. Renaming a scene renames its films, poster and transcript, and keeps its cache.
- **Frame it** starts a view from a picture.
- `rename` does the same as a command.
- The tree follows changes made outside the window.

### Changed: one binary
- `scripts/build.sh`, and `build.ps1` on Windows, build one binary with the commands, the terminal interface and the window. It's put in `dist/` with an archive and checksums. `--install` puts it in `~/.local/bin`.
- This replaces `scripts/install.sh`. The Python environment it made, `~/.local/share/cutaway/app`, is no longer used by Cutaway.

### Added: targets
- `targets:` in project.yaml or scene.yaml says what a film is for: `youtube`, `shorts`, `reels`, `tiktok`, `feed`, `square`, `twitch`, `web`, or a shape of your own. `render --all` makes one film for each.
- A view can be framed again for upright and square films with `tall:` and `square:`, and a part kept to some targets with `only:` and `except:`.
- `check` says when a film is too long for where it's going, and when people side by side have no framing for an upright film.
- Projects without `targets` render as before.

### Added: files for other programs
- A finished render also writes a poster, WebVTT subtitles, `SCENE.cutaway.json` and the project's `cutaway.json`: docs/format.md. `export` writes them again without rendering.
- `link` keeps the address a film was uploaded to.

### Added: a window
- `cutaway gui`: any frame of a scene, its script, framing by eye, storyboard, films and addresses, cards and voices.

### Added: a terminal interface
- `cutaway tui`: the plan of each scene, and every job on a key.

### Added: documentation in the program
- docs/index.md, in the window's Help menu, under `?` in the terminal interface, and as `cutaway help`.

### Changed
- `look.caption_bottom` sets how far up the captions sit.
- `install.sh` installs the window and the terminal interface; `--commands-only` leaves them out.
- On macOS and Windows the application's own files go where those systems keep them.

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
