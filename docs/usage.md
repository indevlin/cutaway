# Commands, folders and the config

In the order they're used: [From nothing to a finished film](workflow.md).

SCENE is a scene's name; `PROJECT/SCENE` when two projects have one called that;
or a path, which starts with `/`, `~`, `./` or `../`. They all work from any
folder.

| Command | What it does |
|---|---|
| `new [PROJECT/]SCENE TITLE [--number N]` | starts a scene from the project's template, and the project if that's new |
| `new … --template NAME`, `new … --like SCENE` | starts it from another template, or from a scene |
| `template save SCENE [NAME]` | makes a scene the template, or one called NAME |
| `template list` | the project's templates |
| `card [list\|styles\|sheet\|show\|play\|add\|copy\|freeze\|thaw] [--no-open]` | title cards and thumbnails: [cards.md](cards.md) |
| `character [list]`, `character new WHO [--from SCENE]` | the people any scene can use: [characters.md](characters.md) |
| `character look WHO NAME [--start N] [--from SCENE]` | another outfit, from scene N onwards |
| `sort [PROJECT] [--go]` | moves an older project's folders into `global/` and `resources/` |
| `rename SCENE\|PATH NAME` | renames a scene with its films, or a picture, folder or project, and changes the files that name it |
| `projects` | the projects there are, and their scenes |
| `frame SCENE\|PICTURES [--target NAME] [--out FILE] [--no-open]` | opens a page for framing shots, in a target's shape with `--target`: click to aim, scroll to zoom, Shift-drag a cut-out box, copy the view |
| `plan SCENE` | the timeline as text: every cut, line and time |
| `board SCENE [--target NAME] [--columns N] [--out FILE] [--no-open]` | every cut on one sheet, N to a row |
| `check SCENE` | missing pictures, sounds and voices, and frozen cards that are out of date |
| `still SCENE SECONDS [FILE] [--clean]` | one frame, for a poster or a comic panel; `--clean` leaves out the caption |
| `speak SCENE [--dry-run] [--tries N] [--match M] [--prune]` | generates lines that have no recording yet |
| `targets [SCENE]` | what films can be made for, or what a scene is made for: [targets.md](targets.md) |
| `render SCENE [--target NAME\|--all] [--draft] [--open] [--captions burn\|file\|none] [--jobs N] [--out FILE]` | makes the film; `--jobs` is how many cuts are drawn at once, one per core unless you say |
| `link SCENE [URL] [--target NAME] [--forget]` | where a film was uploaded |
| `comic new SCENE [PICTURE…]` | makes [comic pages](comics.md) from the scene's views and lines, or from pictures |
| `comic draw SCENE` | draws its pages for its website, and writes the website files again |
| `comic list SCENE` | its pages, with how many panels and bubbles |
| `export [SCENE\|PROJECT]` | writes the [files for other programs](format.md) again |
| `pressroom [SCENE\|PROJECT] --site FOLDER [--program P] [--film] [--refresh] [--offline]` | writes those files, then has Pressroom make or update the pages in that site |
| `voice list` | the characters that have voices, where from, and any credit they need |
| `voice sources` | what voices can be cast from: [voices.md](voices.md#when-they-all-sound-the-same) |
| `voice people [donated\|accents\|FOLDER] [--pitch P] [--accent A] [--sex S]` | who is in a library |
| `voice compare` | how alike the cast's voices are |
| `voice audition WHO [MOOD] [--count N] [--seed N] [--text WORDS] [--act] [--style NOTE]` | makes candidates for a voice clip |
| `voice audition WHO --from SOURCE [--pitch P] [--accent A] [--sex S] [--add]` | the same, by another model or from recorded people; `--add` keeps the ones there are |
| `voice play WHO [MOOD] [NUMBER\|kept]` | plays them |
| `voice keep WHO MOOD NUMBER\|FILE` | makes one of them the clip |
| `voice stop` | unloads the speech models now, instead of 10 minutes after the last job |
| `config [set KEY VALUE ...\|get KEY\|path\|init]` | shows or changes the config |
| `clean [PROJECT[/SCENE]]` | empties the cache |
| nothing, or `gui [SCENE]` | [the window](window.md) |
| `tui` | [the terminal interface](terminal.md) |
| `help [PAGE or WORDS]` | this documentation |
| `list [SCENE] [--project NAME]` | the moves, effects, layers, rooms and sounds there are, and the project's sound files and clips: the scene's own too, with SCENE |
| `doctor` | checks the config, ffmpeg, the GPU and the voice environment |

`voice`, `card`, `character` and `template` commands use the project you're in, or
`--project NAME`. `--shared` is for voices, and copies of styles, that every
project can use. `card show` and `card play` take `--scene SCENE` for that
scene's title, number and cards.

`--no-open` writes the page or picture without opening it.

`plan`, `check`, `board`, `still` and `render` also take `--scratch`, which
fills in missing voices with placeholder speech, for judging timing, and
`--target`, for one of the scene's other shapes.

## Where things are

The application's own files. On Windows they're in `%LOCALAPPDATA%\Cutaway`:

```
~/.local/share/cutaway/
  config.yaml
  voice/  voice-voxcpm/    the speech models' environments
  models/                  the speech models; library/ has recorded voices
  cache/PROJECT/SCENE/     drawn cuts, drafts, storyboards, auditions
```

Your work, in the `root` you choose:

```
ROOT/
  voices/NAME/             voices any project can use
  styles/                  card styles any project can use
  projects/PROJECT/
    cutaway.json           what other programs read about it
    project.yaml           cast, fonts, cards, opening and closing
    scenes/SCENE/
      scene.yaml
      shots/               its pictures
      masks/  art/         its own, if it has any
      lines/               its generated speech
      links.yaml           where its films were uploaded
      render/              SCENE.mp4, SCENE-TARGET.mp4, SCENE.transcript.md, SCENE-poster.jpg,
                           SCENE.cutaway.json, captions/, stills
    global/                what any scene can use
      characters/NAME/     character.yaml, shots/, looks/
      voices/NAME/         this project's voices; they come before shared ones
      shots/               pictures
      sounds/              sound effects and music, in folders if you like
      clips/               video clips and pictures to lay over shots
      styles/              card styles of its own
      templates/default/   what a new scene starts from
      cards/               frozen cards
    resources/
      fonts/  art/         what project.yaml and the scenes name
      docs/                notes and plans
      ...                  anything else; Cutaway leaves it alone
```

A path in YAML can leave out `global/` and `resources/`: `fonts/titles.ttf` is found in
`resources/fonts/`.

A project from before has these folders beside `project.yaml`, and works the same. To sort it:

```sh
cutaway sort dockside          # says what would move
cutaway sort dockside --go
```

Only folders move. No file is changed, and nothing is written over.

## Templates

`templates/default/` is a scene like any other: a `scene.yaml`, and `art/` or
`masks/` if it needs them. `new` copies it and fills in the title and number.
Edit it, or make it from a scene that came out well:

```sh
cutaway template save ds0002             # what every new scene starts from
cutaway template save ds0002 shootout    # cutaway new ds0009 'TITLE' --template shootout
```

Pictures, speech and films are never copied.

## Files that are made

Only finished files go in `render/`. The .srt is in a folder of its own when the
captions are drawn in the picture, because players load one they find beside a
film and show the words twice. With `captions: file` it's beside the film.

Everything in the cache can be made again, so `cutaway clean` is always safe.
Keep `voices/` and `lines/`: generating them again gives a different reading.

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
| `voice_idle` | minutes the speech models stay loaded after the last job; 0 loads them for every job | `10` |

`$CUTAWAY_ROOT`, `$CUTAWAY_CACHE` and `$CUTAWAY_MODELS` win over the file.
`$CUTAWAY_HOME` moves the application's own folder.
