# Comic pages

A scene can be a comic as well as a film, or only a comic: pages of panels with
speech bubbles, captions and sound effects, drawn for its website.

## Making pages

From the scene itself: **Scene > Comic pages from its views**, or

```sh
cutaway comic new dockside/low-tide
```

Each cut that shows a view becomes a panel, six to a page, with the lines spoken
in it as bubbles along its top. From pictures you have, such as screenshots:
**Scene > Comic page from pictures…**, or

```sh
cutaway comic new low-tide ~/shots/one.png ~/shots/two.png ~/shots/three.png
```

They're copied in and laid out two to a row, in the order given. A comic that
isn't a film needs a scene too: start one with **File > New scene** or
`cutaway new`, and only its pages are used.

## Arranging a page

A page opens in the window like any file, from the scene's `comic` folder. There:

- drag a panel or a bubble to move it; the blue square at its corner, once it's
  chosen, resizes it
- the round handle on a speech or thought bubble aims its tail
- double-click a bubble to change what it says
- Ctrl and the mouse wheel zoom the picture in its panel
- **Panel…** adds a picture; **Speech**, **Thought**, **Caption** and **Sound** add
  the rest; the bin takes out what's chosen

**Save** writes the page back to its file. **Draw pages** draws every page of the
scene into its `render` folder as `comic-01.png` and on.

## The file

Each page is `comic/page-01.yaml` and so on in the scene's folder, with its
pictures beside it, so a page can be opened and changed again at any time:

```yaml
size: [1600, 2400]          # pixels
background: '#ffffff'
border: 4                   # the panels' outline; 0 for none
panels:
  - {image: page-01-panel-1.png, box: [48, 48, 738, 760], focus: [50, 40], zoom: 1.2}
bubbles:
  - {text: Morning. You're still here., who: hana, box: [70, 66, 330, 150], tail: [260, 420]}
  - {text: Meanwhile, at the harbour…, kind: caption, box: [820, 60, 380, 80]}
  - {text: KRAKOOM, kind: sound, box: [400, 1300, 700, 260], turn: -8}
```

A box is `[x, y, width, height]`. `focus` is the point of the picture kept in
the middle, in percent, and `zoom` how far in it is. A bubble is `speech`
(the default), `thought`, `caption` or `sound`; `tail` is where a speech or
thought bubble points, and `turn` tips a sound effect, in degrees. The words are
fitted to the box.

## On the website

```sh
cutaway comic draw low-tide
```

draws the pages and writes the scene's [website files](format.md) again, listing
them as its pictures; a scene with no film gets its first page as its poster.
**Scene > Export to Pressroom site…** then makes the episode, with the pages as
its panels.
