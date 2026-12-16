# Targets

What a film is for decides its shape, and where captions can go. Say so in
`project.yaml`, for every scene, or in `scene.yaml` for one:

```yaml
targets: [youtube, shorts]
```

The first is the main one. Its film is `ds0001.mp4`; the others are
`ds0001-shorts.mp4` and so on. A scene's own list replaces the project's. With no
`targets`, films are `size`, as they always were.

| Name | Size | For |
|---|---|---|
| `youtube` | 1920 x 1080 | a normal YouTube video |
| `shorts` | 1080 x 1920 | YouTube Shorts, up to 3 minutes |
| `reels` | 1080 x 1920 | Instagram Reels, up to 3 minutes to be recommended |
| `tiktok` | 1080 x 1920 | TikTok, up to 3 minutes for every account |
| `feed` | 1080 x 1350 | an upright post in a feed |
| `square` | 1080 x 1080 | a square post |
| `twitch` | 1920 x 1080 | a Twitch upload |
| `web` | 1920 x 1080 | a film kept on your own site |

The limits are the services' own, as of late 2026. `check` and `render` say when a
film is past one.

```sh
cutaway targets                          # the list
cutaway targets ds0001                   # what a scene is made for
cutaway render ds0001                    # the main one
cutaway render ds0001 --target shorts
cutaway render ds0001 --all
```

`plan`, `check`, `board`, `still` and `frame` take `--target` too. A target that
isn't in the scene's list can still be asked for, to try it.

## Framing an upright film

The camera looks at the same point, so a view of one person usually works as it
is. Two people side by side don't fit. Give that view its own framing:

```yaml
views:
  both:
    shot: both
    who: [hana, otto]
    zoom: 1.1
    tall: {focus: [28, 50], zoom: 1.3}
```

`tall` is for upright films and `square` for square ones, and either can change
anything a view has. The framing page and the **Framing** tab show the shape of the
target you chose, and `check` lists views of several people that have no framing of
their own.

## Parts for some targets

```yaml
parts:
  - name: hook
    view: otto
    only: shorts                   # or a list
    lines:
      - otto: "It isn't my cat."
  - name: titles
    card: series
    except: [shorts, reels]
```

A Short works better without a five-second title card. Cards are drawn again for the
shape; a frozen one is used only in films of the shape it was frozen in.

## Settings for one target

As a mapping, each can have settings of its own:

```yaml
targets:
  youtube:
  shorts:
    captions: burn
    look: {caption_size: 80, caption_bottom: 26}
    views:
      both: {zoom: 1.4}
  cinema:                          # one of your own
    size: [2048, 858]
    fps: 24
```

| Key | |
|---|---|
| `size` | width and height, both even |
| `fps` | else the project's |
| `captions` | `burn`, `file` or `none` |
| `look` | laid over the project's `look` |
| `views` | laid over the views with those names |
| `longest` | seconds; `check` says when a film is longer |
| `service` | the site it goes to, so `link` knows whose address it is |

Phones put their own buttons over the bottom of an upright film, so its captions sit
24% up, and are larger. `caption_bottom` is that share.
