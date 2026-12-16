# The window

`cutaway gui`, or `cutaway gui SCENE`. Projects and their scenes are on the left.
Click a scene to work on it, or a project for what its scenes share.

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
candidates, play them, and keep one.

## Keys

| | |
|---|---|
| Ctrl+N | new scene |
| Ctrl+S | save |
| Ctrl+K | check |
| Ctrl+L | speak the lines |
| Ctrl+D | draft |
| Ctrl+R, Ctrl+Shift+R | render, render every target |
| Ctrl+T | targets |
| F1, Ctrl+Shift+H | help, search the help |
