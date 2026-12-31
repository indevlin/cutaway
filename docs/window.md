# The window

`cutaway` by itself opens it, and `cutaway gui SCENE` opens it at a scene. On the left are your projects, with their scenes
and every file in them. Click a scene to work on it, a project for what its scenes share,
or a file to see it.

![The window, with a scene's preview](images/window.png)

## The list on the left

| Heading | Under it |
|---|---|
| **Scenes** | each scene, with its own pictures, speech and films |
| **Global** | what any scene can use: [characters](characters.md), [voices](voices.md), shots, card styles, templates |
| **Resources** | fonts and art, and notes, plans, blanks or anything else that goes with the project |

They're the folders `scenes/`, `global/` and `resources/`. Rest the mouse on a folder, or click
it, to see what it's for. An older project has its folders elsewhere: right-click the project to
sort them.

## Files

| To | |
|---|---|
| add pictures | drop them on a scene: they go in its `shots/`. Anything else goes in the folder it's dropped on. Or **Add files…**, Ctrl+I |
| use one in a scene | pick it, then **Frame it** |
| rename | F2, or right-click |
| move | drag it. A picture dropped on a project goes in `global/shots/` |
| copy | right-click. A scene's copy has its pictures and speech, and not its films |
| delete | Delete, or right-click. It goes to the wastebasket if the computer has one |

Renaming or moving a picture changes `shot:` wherever it's used, and a path in `project.yaml`
the same way. Below a file is what uses it. Nothing added is written over a file that's there.

Renaming a scene renames its films, poster and transcript too. A website that has already
taken it in knows it by its old name.

Some files keep their names because Cutaway finds them by them: `shots`, speech in `lines/`,
films, and voices.
A folder shows its pictures side by side, and text can be edited in place.

![A scene's pictures](images/files.png)

## A scene

At the top are its length, its size, and how many lines have no voice. The menu
beside the buttons picks which [target](targets.md) everything below is for.

**Preview** shows any moment as it will be in the film. Drag the slider, or pick a
cut from the list. Double-click a cut to see where it's written. **Save this
frame** puts it in `render/`, without its caption.

**Script** is `scene.yaml`, as a form. Save checks it and says what's wrong with it. If a
file changed outside while you were typing, Save asks before writing over it.

![The Script tab](images/script.png)

### The form

Every setting has a field, and everything nested folds away under its own heading:
the scene, its views, its parts, each part's lines and sounds, and so on down. A folded
heading says what's in it, such as `hana (annoyed): Then whose is it?` for a line.

- **Add** puts a new one at the end of a list; the arrows move one up or down, and the
  bin removes it.
- Dropdowns start on **none** and list everything there is to choose: the scene's and
  project's views, the cast, cards, card styles, sounds and sound files, clips,
  pictures, effects, rooms and moves. Where a name of your own can go, such as a sound file, it can be typed.
- A field left on **none** isn't written, so the project's setting or Cutaway's own
  is used.
- The dropdown at the top of a part makes it **One view**, a **Conversation** or a
  **Card**; at the top of a line, a **Line**, **Pause**, **Cut** or **Sound**. What the
  two have in common is kept when it changes.
- A card's settings change with its style, and each says what it is when left out.
- A setting the form has no field for is kept, under **Other settings**.

Numbers that aren't numbers are marked, and Save says where. Double-clicking a cut in
**Preview** opens its part.

The form writes YAML laid out as these pages show it. Comments can't be kept: a file
that has any says so above the form, and Save asks once before leaving them out.

**Edit as text** shows the file itself, and keeps comments and layout exactly as written;
**Edit as form** goes back. Changes not yet saved go with you either way. The choice is
kept for next time. A file that isn't valid YAML opens as text, and says why.

**Framing** makes views by eye:

![The Framing tab](images/framing.png)

1. Pick a picture.
2. Click to aim the camera. Scroll to zoom.
3. To lift someone off the background, hold Shift and drag a box round them.
4. Give the view a name, say who's in it, and **Put it in the scene**.

Pick a view that's there already to change it. With an upright target chosen, only
its framing for upright films is changed.

**Storyboard** has every cut on one sheet.

![The Storyboard tab](images/storyboard.png)

**Films** has one row for each target: whether it's rendered, and where it was
uploaded. Type or paste the address there once it is.

![The Films tab](images/films.png)

## The buttons

| | |
|---|---|
| Check | missing pictures, sounds and voices, and films too long for where they're going |
| Speak the lines | makes the lines that have no recording |
| Draft | half size, quickly, and plays it |
| Render | the finished film, for the target chosen |

They run one after another. **Output** shows what they print, and **Stop** ends them.

## A project

**Project file** is `project.yaml`, as a form like the scene's: targets, cast, views,
cards, palette, look, pace and sound, or **Edit as text**. **Cards** shows each title card and freezes the
ones that are finished. **Voices** casts the characters: describe someone, make
candidates, play them, and keep one. The menu under the candidates picks who or what makes them,
and **set 2** is other ones. **Most like** says who in the cast each could be taken for.

![The Cards tab](images/cards.png)

## Playing sound

The first time you play an audition, a line or any sound file, Cutaway asks which
program plays it: the desktop's default, one of the players it found (ffplay, mpv,
VLC, Audacious and others), or any command, with the file added at the end. The
choice is kept; **View → Audio player…** changes it.

## Light and dark

**View → Colours** picks **Light**, **Dark**, or **Same as the desktop**, which is where
it starts. When the desktop doesn't say, it's dark. The choice is kept, and used from
the next time Cutaway opens. `CUTAWAY_THEME=light` or `dark` in the environment wins over it
for that run. The dark colours are the same in Cutaway, Pressroom and Proprietor.

## Keys

| | |
|---|---|
| Ctrl+N | new scene |
| Ctrl+S | save |
| Ctrl+I | add files |
| F2, Delete | rename or delete what's picked on the left |
| Ctrl+K | check |
| Ctrl+L | speak the lines |
| Ctrl+D | draft |
| Ctrl+R, Ctrl+Shift+R | render, render every target |
| Ctrl+T | targets |
| F1, Ctrl+Shift+H | help, search the help |
