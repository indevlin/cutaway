# Cards

A card is a picture made of words: the series title, a scene's title, the
credit. Nothing on disk holds one. It's described in `project.yaml` and drawn
each time a scene is rendered.

![The Cards tab, with a neon title](images/cards.png)

```yaml
palette:                         # names for colours, to use in any card
  red: '#ff4a38'
  cyan: '#49d6ff'

cards:
  series:
    style: neon                  # the look
    for: 6                       # seconds; 4 when left out
    sounds: [{name: neon, at: 0.4}]
    behind: {shot: wall, zoom: 1.5}
    color: red                   # this and the rest are the style's settings
    accent: cyan

opening: [series, scene]         # cards before every scene's own parts
closing: [credit]                # and after
```

In a scene, `card: series` is a part like any other, and a card's name alone is
short for it. `card: black` is always there.

A scene can have cards of its own, for a moment only it needs, such as a "Five hours
later":

```yaml
# scene.yaml
cards:
  later: {style: strip, for: 2.4, text: Five hours later, small: '', sounds: [whoosh]}
parts:
  - later
```

Words can hold `{name}`, `{subtitle}`, `{title}` and `{number}`.

## Styles

| Style | Look |
|---|---|
| `neon` | lit tube on a wall, switched on a line at a time. `faulty` words flicker; `fails` words go out for good at `fails_at` |
| `stencil` | sprayed on a wall, and worn |
| `banner` | your artwork drops in over a blurred picture |
| `plain` | a title over a blurred picture or a colour |
| `strip` | a bar wipes in low across a sharp picture |
| `terminal` | lines typed on an old screen |
| `credits` | small lines on black, with a logo |
| `picture` | a finished card of your own, as a picture file |
| `thumb` | a video thumbnail: one sharp picture, a few big words, the project's subtitle and the scene's number |

```sh
cutaway card styles              # all of them, yours included
cutaway card styles neon         # one, with every setting
cutaway card sheet               # each drawn with your project's name
cutaway card add intro terminal  # puts a card in project.yaml, with every setting to change
cutaway card show scene          # a still; --at SECONDS, --scene SCENE for its title, --out FILE to keep it
cutaway card play series         # half size, with sound
```

## Thumbnails

A card doesn't have to be in the film. Put a `thumb` card in project.yaml, so
every thumbnail matches:

```yaml
cards:
  thumb: {style: thumb, accent: cyan}
```

and its picture and words in each scene.yaml, with the face right of centre:

```yaml
cards:
  thumb:
    behind: {shot: otto_front, focus: [38, 45], zoom: 2}
    text: Whose cat is this?
```

```sh
cutaway card show thumb --scene ds0001 --out ~/ds0001-thumb.jpg
```

## Keeping cards the same

A card in `project.yaml` is the same in every scene. Only a scene that has its
own `cards` differs, and `cutaway card` lists those:

```yaml
# scene.yaml
cards:
  scene: {size: 110}             # changes one setting
  credit:
    style: plain                 # another style replaces the card
    text: The end
```

Editing `project.yaml`, or updating Cutaway, can change how a card looks in
films rendered afterwards. To rule that out, freeze it:

```sh
cutaway card freeze series       # writes global/cards/series.mp4
cutaway card thaw series         # draws it from project.yaml again
```

Every scene then uses that clip, and can't override it. Its sounds are still
made from the settings it had. `cutaway check` says when `project.yaml` no longer
matches the clip. A card with the title or number in it can't be frozen.

## Styles of your own

```sh
cutaway card copy stencil rusty            # global/styles/rusty.yaml
cutaway card copy stencil rusty --shared   # ROOT/styles/, for every project
```

A style is settings and layers. `$name` is a setting; layers are drawn in order.

```yaml
about: What it looks like, in a line.
vars:
  behind:                        # empty: cards set it, or it's left out
  color: '#ffffff'
  text: '{title}'
fade: [0.35, 0.5]                # from and to black, seconds
layers:
  - {view: $behind, blur: 3, dim: 0.5}
  - {box: [0, 70, 100, 16], color: '#000000', alpha: 0.7, in: wipe}
  - {text: $text, at: [50, 78], size: 90, color: $color, start: 0.6, in: fade}
```

| Layer | Draws | Takes |
|---|---|---|
| `fill: COLOUR` | the whole frame | |
| `view: VIEW` | a picture, as in a scene | `blur`, `dim` |
| `art: FILE` | a picture file, see-through parts included | `at`, `width`, `shadow` |
| `text: WORDS` | a line, or a list of them | `at`, `size`, `font`, `color`, `align`, `space`, `leading`, `width`, `lines`, `case: upper`, `shadow`, `type` (letters a second) |
| `box: [X, Y, WIDTH, HEIGHT]` | a block of colour | `color`, `alpha` |
| `neon: [LINE, …]` | lit tube on a wall | `behind`, `dark`, `font`, `case` |
| `paint: [LINE, …]` | words sprayed on a wall | `behind`, `wear`, `light`, `font` |
| `scan: 0 to 1` | a worn screen over what's below | |

Any layer can have `start` and `end`, in seconds; `end-1` is a second before the
card ends. `art`, `text` and `box` can
come in by `fade`, `rise`, `slide` or `drop`, a `box` by `wipe` as well, taking
`over` seconds. A layer with nothing to show is left out.

Places and widths are percentages of the frame. Sizes are pixels at 1080p; a
title too long for two lines gets smaller.

`font` is a name from the project's `fonts`, one of `neon`, `stencil`, `mono`
and `plain`, or a file.
