# Project and scene files

A project has scenes, each one film. A scene is made of parts, in order. Both
files are YAML.

Places in a picture are percentages of it: `[50, 50]` is the middle, `[0, 0]`
the top left. Times are seconds.

A line of dialogue that contains `:` `#` `?` or quotes goes in `"quotes"`.

## project.yaml

What every scene shares.

```yaml
name: Kumo Crew
subtitle: Honest Work
size: [1920, 1080]
fps: 30
captions: burn                   # burn | file (only the .srt) | none

fonts:                           # .ttf or .otf
  captions: fonts/captions.ttf
  titles: fonts/titles.ttf
  credits: fonts/credits.ttf
  sign: fonts/sign.ttf

cast:
  merrick:
    name: Merrick                # shown in captions
    color: '#8fe08a'
    face: hidden                 # hidden | seen; see Conversations
    filter: helmet               # helmet | radio | tannoy
    scratch: en-us+m3            # placeholder voice

views: {}                        # views any scene can use

pronounce: {CMDR: Commander}     # written: spoken

look: {shake: 4, vignette: 0.42, contrast: 1.0, warmth: 0, lift: 0, caption_size: 54}
pace: {gap: 0.35, hold_seen: 2.8}
sound: {room: bar, loudness: -16, room_level: 1, voice_level: 1}

cards: {}                        # see Cards

opening:                         # parts that go before every scene's own
  - {name: opening-sign, card: sign, for: 5, room: none, sounds: [{name: neon, at: 0.5}]}
  - {name: opening-title, card: title, for: 4.5, room: none}
closing:                         # and after
  - {name: closing-credit, card: text, for: 4.4, room: none}
```

`pace` also takes `lead`, `tail` (before a part's first line and after its
last), `reading` (characters a second for lines with no voice), `hold_hidden`,
`shortest` (cut) and `early` (how far a cut leads the speaker).

## scene.yaml

```yaml
title: Definitely a rescue
number: 2

views:
  nyah-close: {shot: '094453', who: nyah, focus: [41, 52], zoom: 1.7}

parts:
  - name: first
    view: nyah-close
    lines:
      - nyah: Morning, Commander.
```

A scene can have its own `cards`, `look`, `pace`, `sound`, `fonts` and
`pronounce`. They're laid over the project's, so only what differs is written.
Its own `opening` or `closing` replaces the project's; `false` leaves it out.

## Files

Pictures are found in the scene's `shots/`, then the project's. Fonts, art and
sound files are looked for beside scene.yaml, then beside project.yaml.

## Cards

```yaml
cards:
  sign:                          # words in lit tube on a wall
    behind: {shot: wall}         # a view
    dark: 0.16                   # how much of the wall shows with the sign off
    lines:
      - {text: '{name}', color: '#ff4a38', size: 235, y: 35, lit: 0.5}
      - {text: '{subtitle}', color: '#49d6ff', size: 120, y: 57.5, lit: 1.6, faulty: HONEST}
  title:                         # the scene's own title
    behind: {shot: station}      # blurred
    banner: art/banner.png       # drops in from the top
    text: '{number}. {title}'
    size: 110
  credit:
    logo: art/emblem.png
    text: [A line, Another line]
```

Text can use `{name}`, `{subtitle}`, `{title}` and `{number}` on the sign, and
`{title}` and `{number}` on the others. `lit` is when a line of the sign comes
on, and `faulty` names words in it that won't stay lit. A line with no text is
left off.

## Views

One framing of one picture. `cutaway frame` writes them for you.

| Key | Meaning |
|---|---|
| `shot` | a file name, or any part of one that matches one picture |
| `who` | who is in it: a name or a list. Leave it out for objects and places |
| `focus`, `zoom`, `roll` | where the camera points, how close, how tilted. Zoom 1 is the whole picture |
| `move` | `push` `pull` `pan-left` `pan-right` `tilt-up` `tilt-down` `drift` `snap` `hold`, or steps |
| `amount` | how far it moves; 1 is normal |
| `shake` | held-camera drift in pixels; 0 is a tripod |
| `cutout` | lifts someone off the background; below |
| `like` | start from another view and change some of it |
| `loose` | lets the camera look past the picture's edge |

A move as steps goes through several framings. What a step leaves out stays as
it was:

```yaml
move:
  - [0, {focus: [52, 55], zoom: 1.1}]
  - [4.6, {focus: [44, 38], zoom: 2.9}]
```

### Cut-outs

```yaml
cutout:
  box: [22, 37, 51, 100]         # left, top, right, bottom, snug around them
  bokeh: 2.5                     # blurs what's behind
  sway: 0.12                     # degrees they lean, very slowly
  move: [-0.35, 0, 0.01]         # drift each second: right %, down %, growth
  mask: masks/nyah.png           # your own mask, white where they are
```

It works best on someone who stands out from a darker or plainer background.
Check it with `cutaway still`; if it catches some background, tighten the box
or draw a mask.

## Parts

Each has a `name` and one of `view`, `talk` or `card`.

```yaml
- name: reveal
  view: merrick-front            # one view throughout
  for: 5.4                       # at least this long
  effect: wake
  in: whip                       # cut | fade | whip
  out: fade
  room: hangar
  lines: []
  sounds: []
```

Without `for`, a part lasts as long as its lines. `lead` and `tail` set the
silence around them.

`card` is `black`, `sign`, `title` or `text` (the part's own `text:`, else the
credit); see Cards.

### Lines

```yaml
lines:
  - nyah: You're finally awake.
  - nyah (annoyed): Feet off the bar.       # a mood her voice has
  - merrick: Sorry, CMDR.
    say: Sorry, Commander.                  # spoken differently from the caption
  - nyah: Again, please.
    take: 1                                 # another reading of the same words
    at: 3.2                                 # seconds into the part
    gap: 1.0                                # or a silence before it
  - pause: 1.5
  - sound: glass
  - '*': Docking bay nine is closed.        # the station speaker
```

`say: mine.wav` plays a recording of yours from the scene's `lines/` folder.

### Conversations

`talk` takes several views and cuts between them:

```yaml
- name: chat
  talk: [two, nyah-close, nyah-side, merrick-front, glasses, sign]
  lines:
    - merrick: So I was in distress.
    - nyah: You were in an asteroid. Most of the way in.
    - nyah: Look.
      view: sign                            # cut here for this line
    - cut: glasses                          # a silent cut
      for: 1.5
```

- It opens on a view with more than one person, if there is one
  (`establish: false` doesn't).
- It cuts to whoever speaks, on the view of them seen longest ago, a moment
  before they start.
- A still face that's talking is shown for about 2.8 seconds before it cuts to
  the listener or an object. `face: hidden` in the cast, for masks and helmets,
  makes that 5.5.
- A view seen again is closer or wider and moves another way.

Two views of each person, one of both, and one or two of objects make a good
conversation of any length. Run `cutaway plan` to see the cuts it chose.

### Effects

`effect:` is `wake`, `rise`, `come-to`, `pass-out`, `drunk`, `flicker`,
`fade-in` or `fade-out`. They're made of values you can also set yourself, as
`[time, value]` pairs; a time can be `end-0.5`:

```yaml
blur: [[0, 30], [2, 0]]          # pixels
double: [[0, 40], [2, 0]]        # double vision, pixels
eyes: [[0, 0], [0.5, 1.1]]       # eyelids: 0 shut, 1 open
dim: [[end-1, 1], [end, 0]]
light: 1                         # a failing lamp
```

### Sound

`room` is the background: `bar`, `hangar`, `cockpit`, `quiet` or `none`.
`level` and `muffle` change it over a part, in the same pairs.

`sounds` are names from `cutaway list` or audio files from the scene or the project:

```yaml
sounds:
  - {name: thump, at: 2.7, gain: 0.8, pan: -0.3}
  - {name: music.ogg, at: 0, gain: 0.4}
```

The room drops under speech by itself, and the finished track is set to the
project's loudness.
