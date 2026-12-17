# Files for other programs

Two JSON files, in UTF-8. Paths in them are relative to the file they're in, with
`/` between folders. Unknown keys should be ignored; new ones may be added. `version`
goes up only when something here changes its meaning or is taken away, and a reader
should refuse a version newer than it knows.

## A scene

`PROJECT/scenes/SCENE/render/SCENE.cutaway.json`, written by `render` and `export`.

```json
{
  "format": "cutaway-scene",
  "version": 1,
  "made_by": "cutaway 20261215",
  "project": {"id": "dockside", "name": "Dockside", "subtitle": "Nothing to declare"},
  "scene": {"id": "ds0001", "number": 1, "title": "The night shift", "description": "Hana finds a cat."},
  "tags": ["cats"],
  "cast": [{"id": "hana", "name": "Hana", "lines": 2}],
  "films": [
    {
      "target": "youtube", "service": "youtube", "file": "ds0001.mp4",
      "width": 1920, "height": 1080, "aspect": "16:9", "fps": 30,
      "seconds": 25.67, "bytes": 8123456,
      "captions": "burned", "srt": "captions/ds0001.srt", "vtt": "captions/ds0001.vtt"
    }
  ],
  "links": [{"target": "youtube", "service": "youtube", "url": "https://youtu.be/aBcDeFgHiJk"}],
  "poster": {"file": "ds0001-poster.jpg", "width": 1920, "height": 1080},
  "images": [{"file": "ds0001-14.5.png", "width": 1920, "height": 1080, "alt": "Otto holding the cat."}],
  "transcript": {"file": "ds0001.transcript.md"}
}
```

| Key | |
|---|---|
| `project.id`, `scene.id` | folder names. Together they identify the scene, and don't change when the title does |
| `scene.number` | its place in the project |
| `cast` | everyone who speaks or is seen, in order of appearance. `lines` can be 0 |
| `films` | the finished ones there are, the main one first. May be empty |
| `films[].target` | a [target's](targets.md) name |
| `films[].service` | `youtube`, `twitch`, `tiktok`, `instagram`, or empty |
| `films[].captions` | `burned` into the picture, in a `file` to show over it, or `none` |
| `films[].srt`, `.vtt` | subtitles. With `burned`, they are for search and translation, not to be shown as well |
| `links` | where films were uploaded. One for each target at most. May have a target with no film here |
| `images` | other pictures in the folder. `alt` may be empty |
| `transcript` | Markdown; absent until the main film has been rendered |

## A project

`PROJECT/cutaway.json`, written with it.

```json
{
  "format": "cutaway-project",
  "version": 1,
  "made_by": "cutaway 20261215",
  "project": {"id": "dockside", "name": "Dockside", "subtitle": "Nothing to declare"},
  "channels": [{"service": "youtube", "url": "https://www.youtube.com/@example"}],
  "cast": [{"id": "hana", "name": "Hana", "role": "Harbour clerk", "about": "She has seen every form.", "portrait": "art/hana.png"}],
  "scenes": ["scenes/ds0001/render/ds0001.cutaway.json"]
}
```

`role`, `about` and `portrait` are there when the project gives them. A scene's `cast` can have
someone who isn't in the project's: a character with `listed: false`. `scenes` has the
scenes that have been exported. A channel's `service` is the name it has in
`project.yaml`; its address may be a channel or a playlist.
