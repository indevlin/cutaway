# From nothing to a finished film

A worked example: a project called `dockside`, and its first scene, `ds0001`,
with two people, Hana and Otto. Steps 1 and 2 are done once for a project. Every
later scene starts at step 3.

## 1. Start the project

```sh
cutaway new dockside/ds0001 'The night shift'
cd ~/cutaway/projects/dockside
```

`project.yaml` is what every scene shares. Say who's in it and how it looks:

```yaml
name: Dockside
subtitle: Nothing to declare

palette:
  main: '#ffc45c'
  paper: '#f2f2ee'

cast:
  hana: {name: Hana, color: '#f2a6ff'}
  otto: {name: Otto, color: '#8fe08a', face: hidden}

cards:
  series:
    style: neon
    for: 5
    sounds: [{name: neon, at: 0.4}]
    color: main
  scene:
    style: plain
    for: 4
    color: paper
    accent: main
  thumb:
    style: thumb
    accent: main

opening: [series, scene]
closing: []
```

See the cards before going further:

```sh
cutaway card sheet                # every style, with this project's name
cutaway card play series          # one card, with sound
cutaway card freeze series        # once you like it: the same clip in every scene
```

## 2. Cast the voices

Needs the speech model: [voices.md](voices.md). Without it, carry on; the film
has captions timed to be read.

Write `global/voices/hana/voice.yaml`:

```yaml
description: >-
  Female, about 30, warm alto. A harbour clerk near the end of a double shift:
  quick, dry, slightly hoarse. Clean studio recording, no music.
moods:
  calm:
    text: Evening. Papers on the desk, please, and mind the cat.
  annoyed:
    text: No. The form says blue ink, so it's blue ink.
    style: Clipped and fed up, a little louder.
```

```sh
cutaway voice audition hana --count 6
cutaway voice play hana
cutaway voice keep hana calm 3
cutaway voice audition hana annoyed --count 6 --act
cutaway voice keep hana annoyed 2
```

If she sounds like everyone else: [voices.md](voices.md#when-they-all-sound-the-same).

The same for `otto`. This is only casting: it settles how they sound. Their
lines are made in step 6.

## 3. Take the pictures

For a later scene, start here:

```sh
cutaway new ds0002 'Low tide'
```

For a conversation, take:

- two angles of each person
- one of them together
- one or two objects or places

Walking and gestures are cut around: someone leaves, the view changes, they've
arrived. Put the pictures in `scenes/ds0001/shots/`. Ones that several scenes
use go in the project's `global/shots/`.

## 4. Frame the views

In the window's **Framing** tab, or on a page in your browser:

```sh
cutaway frame ds0001
```

![Framing a picture by eye](images/framing.png)

Click to aim, scroll to zoom, and copy each view into `scenes/ds0001/scene.yaml`
under `views`. `shot` can be any part of a file's name.

## 5. Write the scene

```yaml
title: The night shift
number: 1

cards:
  thumb:
    behind: {shot: otto_front, focus: [38, 45], zoom: 1.6}
    text: Whose cat is this?

views:
  both: {shot: both, who: [hana, otto], zoom: 1.1}
  hana: {shot: hana_front, who: hana, focus: [45, 50], zoom: 1.5}
  hana-side: {shot: hana_side, who: hana, focus: [40, 50], zoom: 1.6}
  otto: {shot: otto_front, who: otto, focus: [50, 48], zoom: 1.5}
  desk: {shot: desk, zoom: 2}

parts:
  - name: arrive
    view: both
    move: push
    in: fade
    for: 3
    sounds: [{name: boom, at: 0.5, gain: 0.5}]
  - name: talk
    talk: [both, hana, hana-side, otto, desk]
    lines:
      - hana: Evening. Anything to declare?
      - otto: "One cat. It isn't mine."
      - hana (annoyed): Then whose is it?
      - pause: 1
      - otto: It was on the ship when I woke up.
  - name: leave
    view: desk
    out: fade
    for: 3
```

Everything that can go in it: [scenes.md](scenes.md).

```sh
cutaway check ds0001              # missing pictures, sounds and voices
cutaway plan ds0001               # every cut and line, with its time
cutaway board ds0001              # every cut on one sheet
```

Change the file and look again until the board tells the story.

![Every cut of the scene on one sheet](images/storyboard.png)

## 6. Speak the lines

```sh
cutaway speak ds0001
```

It lists any line that strayed from its voice. Give that line `take: 1` in
scene.yaml and run it again; only changed lines are made. `render` warns when
lines have no speech, because `speak` is easy to forget.

## 7. Render

```sh
cutaway render ds0001 --draft --open      # half size, in the cache
cutaway render ds0001
```

`scenes/ds0001/render/` then has:

| File | For |
|---|---|
| `ds0001.mp4` | uploading; captions are in the picture |
| `ds0001-poster.jpg` | the thumbnail, from the scene's `thumb` card |
| `ds0001.transcript.md` | a web page |
| `ds0001.cutaway.json` | a website's program to read: [Uploading](publishing.md) |
| `captions/ds0001.srt` | search and translation. With captions in the picture already, anyone who turns subtitles on sees both |

For an upright version as well, [targets.md](targets.md):

```sh
cutaway frame ds0001 --target shorts
cutaway render ds0001 --target shorts
```

## 8. Make the pictures that go with it

The thumbnail is made from the scene's `thumb` card. Two to four words that make
someone curious work better than the title, which is shown beside it anyway.
To see it without rendering:

```sh
cutaway card show thumb --scene ds0001 --out ~/ds0001-thumb.jpg
```

Any frame, without its caption. `plan` has the times:

```sh
cutaway still ds0001 14.5 ~/ds0001-still.jpg --clean
```

An upright portrait, from a frame where they're in the middle:

```sh
magick ~/ds0001-still.jpg -gravity center -crop 864x1080+0+0 +repage ~/hana.webp
```

## 9. Upload it

On the service's own page. Then keep the address with the scene:

```sh
cutaway link ds0001 https://youtu.be/aBcDeFgHiJk
```

## 10. Keep what can't be made again

Back up the project's folder, or keep it in git without `shots/` and `render/`.
`global/voices/` and `lines/` matter most: generating them again gives a different
reading. The cache never needs keeping:

```sh
cutaway clean dockside/ds0001
```

## Next time

If the scene came out well, start the next from it:

```sh
cutaway template save ds0001
cutaway new ds0002 'Low tide'
```

In short, for each scene:

```sh
cutaway new ds0003 'TITLE'        # then add pictures to its shots/
cutaway frame ds0003              # then write scene.yaml
cutaway board ds0003
cutaway speak ds0003
cutaway render ds0003
cutaway card show thumb --scene ds0003 --out ~/ds0003-thumb.jpg
```
