# Getting started

## Installing

Cutaway needs [ffmpeg](https://ffmpeg.org/download.html) and Python 3.11 or
later. On Linux and macOS, from the source folder:

```sh
scripts/build.sh --deps --install    # the cutaway command, with the window and the terminal interface
cutaway doctor
```

The binary is also in `dist/`, to copy to another computer. On Windows, with ffmpeg on the
PATH:

```
scripts\build.ps1 -Deps -Install
```

| | Linux | macOS | Windows |
|---|---|---|---|
| Films, cards, captions, sound | yes | yes | yes |
| Placeholder speech (`--scratch`) | with espeak-ng | with espeak-ng | with espeak-ng |
| Character voices | with an NVIDIA GPU | not tried | not tried |

Cutaway is tested on Linux. Nothing in the rest of it is particular to Linux, but
the other two have not been tried yet.

## A folder for your work

```sh
cutaway config set root ~/cutaway
```

Projects and voices go there, and nothing of Cutaway's own does. The window asks for
it the first time.

## A first scene

```sh
cutaway new dockside/ds0001 'The night shift'
cutaway gui ds0001
```

Put pictures in `~/cutaway/projects/dockside/scenes/ds0001/shots/`, frame them in
the window's **Framing** tab, and write the scene in **Script**. The
[walkthrough](workflow.md) goes through a whole film.

## Three interfaces

```sh
cutaway gui
cutaway tui
cutaway projects
```

They work on the same files, so you can change between them at any time, and
edit the files yourself.

## Help

Every page here is in the window's Help menu, under `?` in the terminal
interface, and in `help`:

```sh
cutaway help
cutaway help targets
cutaway help caption size
```

A page name shows that page; other words search. With
[glow](https://github.com/charmbracelet/glow) installed, `help` shows pages in it.
