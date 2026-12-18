# The window

`cutaway gui`, or `cutaway gui SCENE`. On the left are your projects, with their scenes
and every file in them. Click a scene to work on it, a project for what its scenes share,
or a file to see it.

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

## A scene

At the top are its length, its size, and how many lines have no voice. The menu
beside the buttons picks which [target](targets.md) everything below is for.

**Preview** shows any moment as it will be in the film. Drag the slider, or pick a
cut from the list. Double-click a cut to see where it's written. **Save this
frame** puts it in `render/`, without its caption.

**Script** is `scene.yaml`. Save checks it and says what's wrong with it. If a
file changed outside while you were typing, Save asks before writing over it.

**Framing** makes views by eye:

1. Pick a picture.
2. Click to aim the camera. Scroll to zoom.
3. To lift someone off the background, hold Shift and drag a box round them.
4. Give the view a name, say who's in it, and **Put it in the scene**.

Pick a view that's there already to change it. With an upright target chosen, only
its framing for upright films is changed.

**Storyboard** has every cut on one sheet.

**Films** has one row for each target: whether it's rendered, and where it was
uploaded. Type or paste the address there once it is.

## The buttons

| | |
|---|---|
| Check | missing pictures, sounds and voices, and films too long for where they're going |
| Speak the lines | makes the lines that have no recording |
| Draft | half size, quickly, and plays it |
| Render | the finished film, for the target chosen |

They run one after another. **Output** shows what they print, and **Stop** ends them.

## A project

**Project file** is `project.yaml`. **Cards** shows each title card and freezes the
ones that are finished. **Voices** casts the characters: describe someone, make
candidates, play them, and keep one. The menu under the candidates picks who or what makes them,
and **set 2** is other ones. **Most like** says who in the cast each could be taken for.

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
