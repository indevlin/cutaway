# Getting started

## Installing

Cutaway needs [ffmpeg](https://ffmpeg.org/download.html) on the computer. Everything else
is in the download.

1. Get the archive for your system from the
   [releases page](https://github.com/indevlin/cutaway/releases) and unpack it.
2. Open it:

| | |
|---|---|
| Linux | `./install.sh` puts the `cutaway` command in `~/.local/bin` and an entry in the menu. Or run `./cutaway` where it is |
| Windows | double-click `cutaway.exe`. If SmartScreen stops it, **More info**, then **Run anyway** |
| macOS | move **Cutaway** to Applications and open it. The first time, macOS refuses: allow it under **System Settings > Privacy & Security**. It's for Apple silicon; on an Intel Mac, [build it](building.md) |

The programs aren't signed with a Windows or Apple certificate, which is why those two ask.
[How to check a download](building.md#checking-a-download).

Then see that everything it needs is there:

```sh
cutaway doctor
```

On macOS the command is inside the application. To have it as `cutaway`:

```
sudo ln -s /Applications/Cutaway.app/Contents/MacOS/Cutaway /usr/local/bin/cutaway
```

To run it from the source instead, or build it yourself: [Building it](building.md).

| | Linux | macOS | Windows |
|---|---|---|---|
| Films, cards, captions, sound | yes | yes | yes |
| Placeholder speech (`--scratch`) | with espeak-ng | with espeak-ng | with espeak-ng |
| Character voices | with an NVIDIA GPU | not tried | not tried |

Cutaway is made and used on Linux. Each release is built, started and given
a few commands on all three before it's published, but hasn't been used for long on Windows
or macOS.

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
cutaway                # the window
cutaway tui            # full screen in a terminal
cutaway projects       # commands
```

With no desktop to open a window on, as over SSH, `cutaway` lists its commands.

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
