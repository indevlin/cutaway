# Project and scene files

A project has scenes, each one film. A scene is made of parts, in order. Both
files are YAML. In the window, both are forms with a field for each setting below:
see [The window](window.md#the-form). This page is the reference for either way.

Places in a picture are percentages of it: `[50, 50]` is the middle, `[0, 0]`
the top left. Times are seconds.

A line of dialogue that contains `:` `#` `?` or quotes goes in `"quotes"`.

## project.yaml

What every scene shares.

```yaml
name: Dockside
subtitle: Nothing to declare
targets: [youtube]               # what films are for: see targets.md
size: [1920, 1080]               # when there are no targets
fps: 30
captions: burn                   # burn | file (only an .srt beside the film) | none

fonts:                           # .ttf or .otf; Cutaway has its own for any left out
  captions: fonts/captions.ttf
  titles: fonts/titles.ttf
  credits: fonts/credits.ttf

cast:
  otto:
    name: Otto                   # shown in captions
    color: '#8fe08a'
    face: hidden                 # hidden | seen; see Conversations
    filter: helmet               # helmet | radio | tannoy
    scratch: en-us+m3            # placeholder voice
    role: Passenger              # these three go with films: see publishing.md
    about: He has a ticket somewhere.
    portrait: art/otto.png

channels: {youtube: 'https://www.youtube.com/@example'}

views: {}                        # views any scene can use

pronounce: {Cpt: Captain}        # written: spoken

look: {shake: 4, vignette: 0.42, contrast: 1.0, warmth: 0, lift: 0, caption_size: 54, caption_bottom: 6.5}
pace: {gap: 0.35, hold_seen: 2.8}
sound: {room: hangar, loudness: -16, room_level: 1, voice_level: 1}

palette: {red: '#ff4a38'}        # names for colours, to use in cards
cards: {}                        # see cards.md

opening: [series, scene]         # cards, or any parts, that go before every scene's own
closing: [credit]                # and after
```

Someone with pictures of their own, or another outfit later on, is better kept as a
[character](characters.md) than in `cast`.

`pace` also takes `lead`, `tail` (before a part's first line and after its
last), `reading` (characters a second for lines with no voice), `hold_hidden`,
`shortest` (cut) and `early` (how far a cut leads the speaker).

## scene.yaml

```yaml
title: Low tide
number: 2
description: The ship leaves without him.    # goes with the film
tags: [harbour]

views:
  hana-close: {shot: hana_front, who: hana, focus: [45, 50], zoom: 1.7}

parts:
  - name: first
    view: hana-close
    lines:
      - hana: Morning. You're still here.
```

A scene can have its own `cards`, `palette`, `look`, `pace`, `sound`, `fonts` and
`pronounce`. They're laid over the project's, so only what differs is written.
Its `cast` is laid over the project's the same way.
Its own `opening`, `closing` or `targets` replaces the project's; `false` leaves it out.

## Files

Pictures are found in the scene's `shots/`, then `global/shots/`, then its characters'. Fonts, art and
sound files are looked for beside scene.yaml, then beside project.yaml, then in `global/` and
`resources/`.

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
| `tall`, `square` | what's different in films of that shape: [targets.md](targets.md) |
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
  mask: masks/hana.png           # your own mask, white where they are
```

It works best on someone who stands out from a darker or plainer background.
Check it with `cutaway still`; if it catches some background, tighten the box
or draw a mask.

## Parts

Each has a `name` and one of `view`, `talk` or `card`.

```yaml
- name: reveal
  view: otto-front               # one view throughout
  for: 5.4                       # at least this long
  effect: wake
  in: whip                       # cut | fade | whip
  out: fade
  room: hangar
  lines: []
  sounds: []
```

`only: shorts` and `except: [shorts]` keep a part to some [targets](targets.md), or
out of them.

Without `for`, a part lasts as long as its lines. `lead` and `tail` set the
silence around them.

`card` is `black`, or a card from `project.yaml`: [cards.md](cards.md).

### Lines

```yaml
lines:
  - hana: You're finally awake.
  - hana (annoyed): Feet off the desk.      # a mood her voice has
  - otto: Sorry, Cpt.
    say: Sorry, Captain.                    # spoken differently from the caption
  - hana: Again, please.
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
  talk: [both, hana-close, hana-side, otto-front, cat, sign]
  lines:
    - otto: So where does it say no cats?
    - hana: On the sign. The big one. You're leaning on it.
    - hana: Look.
      view: sign                            # cut here for this line
    - cut: cat                              # a silent cut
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

### Music

`music` in scene.yaml lays tracks under parts. Each plays from the start of its
`start` part to the end of its `end` part (left out: the scene's first and last),
fades in and out, loops when it runs out, and drops while anyone speaks:

```yaml
music:
  - {file: harbour-theme.ogg, start: first, end: departure, level: 0.35}
  - {file: sting.ogg, start: last-look, loop: false, fade: 0.5}
```

| | |
|---|---|
| `level` | 0.35 sits under the voices |
| `fade` | seconds in and out; 2 |
| `skip` | seconds into the track it starts from |
| `loop` | plays again from the top; `false` lets it end |
| `duck` | how far it drops under a voice: 0 not at all, 1 to silence; 0.7 |

It sinks a little before a line starts and comes back after it ends, more slowly
than the room. Files are found like any sound: beside scene.yaml, beside
project.yaml, or in `sounds/`. Use music you have the right to use.
