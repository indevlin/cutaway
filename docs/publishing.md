# Uploading, and films on a website

Cutaway makes the files. Uploading is yours to do, on each service's own page.
Then tell Cutaway where each film went:

```sh
cutaway link ds0001 https://youtu.be/aBcDeFgHiJk
cutaway link ds0001 https://www.youtube.com/shorts/zYxWvUtSrQp
cutaway link ds0001                                  # lists them
cutaway link ds0001 --target shorts --forget
```

It works out which film from the address; `--target` says so when it can't. They're kept
in `scenes/ds0001/links.yaml`.

## What goes with a film

A few lines in `scene.yaml` go with it wherever it's shown:

```yaml
title: The night shift
description: Hana finds a cat with no paperwork.
tags: [cats, customs]
```

and in `project.yaml`, where the films go and who's in them:

```yaml
channels:
  youtube: https://www.youtube.com/@example

cast:
  hana:
    name: Hana
    role: Harbour clerk
    about: She has seen every form there is.
    portrait: art/hana.png
```

The poster is the scene's `thumb` [card](cards.md), else the middle of its longest
cut. Other pictures in `render/`, such as stills you saved, go with the film
too. What they show can be written in `scene.yaml`:

```yaml
images:
  ds0001-14.5.png: Otto holding the cat at arm's length.
```

## For a website

`render` writes `render/ds0001.cutaway.json` beside the film and `cutaway.json` in
the project's folder. Between them they have the title, description, cast, films,
addresses, poster and transcript. A program that reads them can make a page for each
scene, and [Files for other programs](format.md) says exactly what's in them.

```sh
cutaway export ds0001          # write a scene's again, after changing its words
cutaway export dockside        # every scene of a project
```

`export` doesn't render anything.

### Pressroom

[Pressroom](https://github.com/indevlin/pressroom) makes those pages. With it
installed, **Scene > Export to Pressroom site…** asks which site (remembered for
each project), whether it's this scene or every scene, and then writes the files and
runs Pressroom on them; what it prints is in the log. The same from a terminal:

```sh
cutaway pressroom ds0001 --site ~/sites/dockside
cutaway pressroom dockside --site ~/sites/dockside --film    # every scene; the film itself where there's no address
```

When `pressroom` isn't on your PATH, choose the program in the window, or give
`--program` with where it is. Pressroom's own settings for these pages are in its
`docs/cutaway.md`.
