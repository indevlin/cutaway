# Characters

A character that more than one scene uses has a folder in the project. Its name, colour,
pictures and framings are in there, and any scene can use them without copying anything.

```
PROJECT/characters/nyah/
  character.yaml
  shots/                 her pictures
  looks/NAME/            pictures of her in another outfit
  masks/                 for cut-outs, if she has any
```

```yaml
name: Nyah Prince                # shown in captions
color: '#f2a6ff'
role: Bartender                  # these three go on the cast list
about: She remembers everything.
portrait: nyah.webp              # beside this file, or in the project
views:
  close: {shot: '094453', focus: [41, 52], zoom: 1.7}
  left: {shot: '094449', focus: [43, 52], zoom: 1.5}
```

It also takes `face`, `filter` and `scratch`, as in [project.yaml](scenes.md). The folder's
name is what lines call them, and the name of their [voice](voices.md).

A view called `close` is `nyah-close` in a scene. `who` is the character unless it says
otherwise.

```yaml
parts:
  - name: bar
    talk: [nyah-close, nyah-left]
    lines:
      - nyah: Morning, Commander.
```

A scene can define a view of the same name to have its own. Someone in one scene only can
stay in `cast` in that scene's scene.yaml, or in project.yaml.

## Making one

```sh
cutaway character                            # who there is, with their looks and views
cutaway character new otto                   # a new one, or one from project.yaml's cast
cutaway character new hana --from ds0001     # with the views ds0001 has of her alone, and their pictures
```

`new` moves the entry out of `cast` in project.yaml. The scene it copies from isn't
changed, so its film stays as it was.

## Looks

A look is a character in another outfit, from some scene onwards:

```yaml
face: hidden
filter: helmet
views:
  front: {shot: front, focus: [45, 51], zoom: 1.3}
looks:
  uniform:
    from: 12                     # the number of the first scene
  disguise:                      # no from: only where a scene asks for it
    face: seen
    filter: ''
    views:
      front: {focus: [50, 48]}
```

Pictures in `looks/uniform/` are used before those in `shots/`. With a `front.png` in both,
`otto-front` shows the uniform from scene 12, and scenes 1 to 11 keep what they had. A look
can change anything above it except `listed`; what it leaves out stays the same. A cut-out
fits one picture, so a look's own picture has none unless the look gives it one.

A scene asks for a look by name, for a flashback or a disguise. `plain` is the character
with none:

```yaml
cast:
  otto: {look: disguise}
```

```sh
cutaway character look otto uniform --start 12
cutaway character look otto uniform --start 12 --from ds0012
```

Without `from`, `look: uniform` at the top of character.yaml makes one the usual look.

For a change of clothes in the middle of a scene, give the scene a view of its own.

## One scene's version of a picture

A picture in a scene's `shots/` with the same name as a character's is used instead, in
that scene. That suits a screen, a poster or a letter that says something different each
time: keep the blank one with the character, and put the filled-in one in the scene.

`check` says when a picture is see-through in places, such as a blank that nobody filled
in. Those places are black in the film.

## Off the cast list

```yaml
listed: false
```

The character is left out of the project's cast in `cutaway.json`, and still credited in
each scene they're in. It works in project.yaml's `cast` too.

## Resources

Every project has a `resources/` folder for whatever goes with it: reference pictures, plot
notes, blanks. Cutaway never uses anything in it, and the window shows and edits it like
any other folder.
