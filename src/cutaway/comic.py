'''Comic pages: panels and speech bubbles on a page, kept in a file beside the panels.

A scene's pages are SCENE/comic/page-01.yaml and so on, with their pictures beside them:

    size: [1600, 2400]
    background: '#ffffff'
    panels:
      - {image: panel-01.png, box: [40, 40, 740, 560], focus: [50, 50], zoom: 1}
    bubbles:
      - {text: Hello., who: ada, kind: speech, box: [80, 70, 300, 120], tail: [260, 330]}

Boxes are [x, y, width, height] in the page's pixels. A bubble is speech, thought,
caption or sound. `render` draws the pages into SCENE/render/comic-01.png and so on,
which the scene's website files list as its pictures.
'''

from __future__ import annotations

import math
import re
import shutil
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Optional

import yaml
from PIL import Image, ImageDraw, ImageFont, ImageOps

from .model import IMAGES, Scene, SceneError, read_yaml

FONTS = Path(__file__).resolve().parent / 'fonts'
KINDS = ('speech', 'thought', 'caption', 'sound')
SIZE = (1600, 2400)
MARGIN, GUTTER = 48, 28
#: panels a page gets when it's made from a scene
PER_PAGE = 6


@dataclass
class Panel:
    image: str
    box: list = field(default_factory=lambda: [0, 0, 400, 300])
    #: the point of the picture kept in the middle, in percent, and how far in it is
    focus: list = field(default_factory=lambda: [50, 50])
    zoom: float = 1.0


@dataclass
class Bubble:
    text: str
    kind: str = 'speech'
    who: str = ''
    box: list = field(default_factory=lambda: [0, 0, 300, 120])
    #: where the tail points; none for a caption or a sound
    tail: Optional[list] = None
    #: degrees, for a sound
    turn: float = 0.0


@dataclass
class Page:
    path: Path
    size: list = field(default_factory=lambda: list(SIZE))
    background: str = '#ffffff'
    border: int = 4
    panels: list[Panel] = field(default_factory=list)
    bubbles: list[Bubble] = field(default_factory=list)

    def file(self, name: str) -> Path:
        p = Path(name).expanduser()
        return p if p.is_absolute() else self.path.parent / p

    def save(self) -> Path:
        data = {
            'size': list(self.size), 'background': self.background, 'border': self.border,
            'panels': [_short(asdict(p), Panel) for p in self.panels],
            'bubbles': [_short(asdict(b), Bubble) for b in self.bubbles],
        }
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(yaml.safe_dump(data, sort_keys=False, allow_unicode=True, width=120, default_flow_style=None), encoding='utf-8')
        return self.path


def _short(d: dict, cls) -> dict:
    '''Leaves out what is as it would be anyway.'''
    blank = cls(**{k: d[k] for k in ('image', 'text') if k in d})
    out = {}
    for k, v in d.items():
        if k in ('image', 'text', 'box') or v != getattr(blank, k):
            out[k] = [round(x) if isinstance(x, float) and k in ('box', 'tail') else x for x in v] if isinstance(v, list) else v
    return out


def _box(v, where: str) -> list:
    if not (isinstance(v, (list, tuple)) and len(v) == 4 and all(isinstance(x, (int, float)) for x in v)):
        raise SceneError(f'{where}: box is [x, y, width, height]')
    return [float(x) for x in v]


def load(path: Path) -> Page:
    path = Path(path)
    data = read_yaml(path)
    page = Page(path=path, size=list(data.get('size') or SIZE), background=str(data.get('background') or '#ffffff'), border=int(data.get('border', 4)))
    for n, raw in enumerate(data.get('panels') or []):
        where = f'{path.name} panel {n + 1}'
        if not isinstance(raw, dict) or not raw.get('image'):
            raise SceneError(f'{where}: a panel needs an image')
        extra = set(raw) - set(Panel.__dataclass_fields__)
        if extra:
            raise SceneError(f'{where}: unknown {", ".join(sorted(extra))}')
        page.panels.append(Panel(image=str(raw['image']), box=_box(raw.get('box', [0, 0, 400, 300]), where),
                                 focus=list(raw.get('focus') or [50, 50]), zoom=float(raw.get('zoom', 1))))
    for n, raw in enumerate(data.get('bubbles') or []):
        where = f'{path.name} bubble {n + 1}'
        if not isinstance(raw, dict):
            raise SceneError(f'{where}: a bubble is a table')
        extra = set(raw) - set(Bubble.__dataclass_fields__)
        if extra:
            raise SceneError(f'{where}: unknown {", ".join(sorted(extra))}')
        kind = str(raw.get('kind', 'speech'))
        if kind not in KINDS:
            raise SceneError(f'{where}: kind is {", ".join(KINDS)}')
        tail = raw.get('tail')
        page.bubbles.append(Bubble(text=str(raw.get('text', '')), kind=kind, who=str(raw.get('who') or ''), box=_box(raw.get('box', [0, 0, 300, 120]), where),
                                   tail=[float(tail[0]), float(tail[1])] if tail else None, turn=float(raw.get('turn', 0))))
    return page


def folder(scene_dir: Path) -> Path:
    return Path(scene_dir) / 'comic'


def pages(scene_dir: Path) -> list[Path]:
    return sorted(folder(scene_dir).glob('page-*.yaml'))


def next_page(scene_dir: Path) -> Path:
    taken = {int(m.group(1)) for p in pages(scene_dir) if (m := re.match(r'page-(\d+)$', p.stem))}
    return folder(scene_dir) / f'page-{next(n for n in range(1, 1000) if n not in taken):02}.yaml'


# ── laying out ──────────────────────────────────────────────────────────────────────────


def grid(count: int, size=SIZE, margin: int = MARGIN, gutter: int = GUTTER) -> list[list[float]]:
    '''Boxes for count panels: two to a row, the last alone across the page when it's odd.'''
    w, h = size
    rows = max(1, math.ceil(count / 2))
    row_h = (h - 2 * margin - gutter * (rows - 1)) / rows
    out = []
    for n in range(count):
        r, c = divmod(n, 2)
        alone = n == count - 1 and count % 2
        cw = (w - 2 * margin) if alone else (w - 2 * margin - gutter) / 2
        out.append([margin + (0 if alone else c * (cw + gutter)), margin + r * (row_h + gutter), cw, row_h])
    return out


def bubble_spots(panel_box: list, lines: list[tuple[str, str]], size=SIZE) -> list[Bubble]:
    '''Bubbles along the top of a panel, left and right in turn, their tails toward the middle.'''
    x, y, w, h = panel_box
    out = []
    bw = min(w * 0.46, 420)
    for n, (who, text) in enumerate(lines):
        bh = min(h * 0.4, 80 + 40 * math.ceil(len(text) / 24))
        left = n % 2 == 0
        bx = x + (18 if left else w - bw - 18)
        by = y + 18 + (n // 2) * (bh + 14)
        out.append(Bubble(text=text, who=who, box=[bx, by, bw, bh], tail=[bx + bw * (0.7 if left else 0.3), min(y + h - 20, by + bh + h * 0.18)]))
    return out


def from_scene(ep: Scene, per_page: int = PER_PAGE) -> list[Path]:
    '''Pages from a scene: each cut that shows a view is a panel, and its lines are bubbles on it.'''
    from .director import timeline
    from .render import still

    import cv2

    tl = timeline(ep)
    cuts = [c for c in tl.cuts if c.view]
    if not cuts:
        raise SceneError(f'{ep.id} has no cut that shows a view, so there is nothing for panels')
    here = folder(ep.path.parent)
    here.mkdir(parents=True, exist_ok=True)
    made = []
    for first in range(0, len(cuts), per_page):
        group = cuts[first : first + per_page]
        page = Page(path=next_page(ep.path.parent))
        for n, (cut, box) in enumerate(zip(group, grid(len(group)))):
            name = f'{page.path.stem}-panel-{n + 1}.png'
            im = still(ep, tl, (cut.start + cut.end) / 2, False)
            if not cv2.imwrite(str(here / name), im):
                raise SceneError(f'cannot write {here / name}')
            page.panels.append(Panel(image=name, box=box))
            said = [(s.line.who, s.line.text) for s in tl.spoken if cut.start <= s.start < cut.end]
            page.bubbles += bubble_spots(box, said)
        made.append(page.save())
    return made


def from_pictures(scene_dir: Path, pictures: list[Path]) -> Path:
    '''A page of pictures, copied in beside it, in a grid with no bubbles yet.'''
    page = Page(path=next_page(scene_dir))
    page.path.parent.mkdir(parents=True, exist_ok=True)
    for p, box in zip(pictures, grid(len(pictures))):
        p = Path(p).expanduser()
        if not p.is_file() or p.suffix.lower() not in IMAGES:
            raise SceneError(f'{p}: not a picture')
        name = re.sub(r'[^\w.-]+', '-', p.name)
        if p.resolve() != (page.path.parent / name).resolve():
            shutil.copy2(p, page.path.parent / name)
        page.panels.append(Panel(image=name, box=box))
    return page.save()


# ── drawing ─────────────────────────────────────────────────────────────────────────────


def colour(text: str, default=(255, 255, 255)) -> tuple:
    s = str(text or '').lstrip('#')
    try:
        return tuple(int(s[i : i + 2], 16) for i in (0, 2, 4)) if len(s) == 6 else default
    except ValueError:
        return default


def wrap(text: str, font, width: float) -> list[str]:
    rows: list[str] = []
    for para in text.split('\n'):
        row = ''
        for word in para.split():
            trial = f'{row} {word}' if row else word
            if row and font.getlength(trial) > width:
                rows.append(row)
                row = word
            else:
                row = trial
        rows.append(row)
    return rows


def fitted(text: str, path: Path, w: float, h: float, top: int = 48, least: int = 14):
    '''The largest font size at which text fits a box, and its lines.'''
    for px in range(top, least - 1, -2):
        f = ImageFont.truetype(str(path), px)
        rows = wrap(text, f, w)
        if len(rows) * px * 1.18 <= h and all(f.getlength(r) <= w for r in rows):
            return f, rows, px
    f = ImageFont.truetype(str(path), least)
    return f, wrap(text, f, w), least


def draw_panel(page: Page, im: Image.Image, p: Panel) -> None:
    x, y, w, h = (round(v) for v in p.box)
    if w < 2 or h < 2:
        return
    src = page.file(p.image)
    try:
        pic = ImageOps.exif_transpose(Image.open(src)).convert('RGB')
    except OSError:
        raise SceneError(f'{page.path.name}: {p.image} cannot be read as a picture') from None
    scale = max(w / pic.width, h / pic.height) * max(1.0, p.zoom)
    pw, ph = pic.width * scale, pic.height * scale
    fx, fy = (min(100, max(0, float(v))) / 100 for v in (p.focus + [50, 50])[:2])
    left = min(max(0, fx * pw - w / 2), pw - w)
    top = min(max(0, fy * ph - h / 2), ph - h)
    cut = pic.crop((left / scale, top / scale, (left + w) / scale, (top + h) / scale)).resize((w, h), Image.LANCZOS)
    im.paste(cut, (x, y))
    if page.border:
        ImageDraw.Draw(im).rectangle((x, y, x + w - 1, y + h - 1), outline=(0, 0, 0), width=page.border)


def draw_bubble(page: Page, im: Image.Image, b: Bubble, plain: Path, bold: Path) -> None:
    x, y, w, h = b.box
    d = ImageDraw.Draw(im)
    line = max(2, page.border - 1)
    if b.kind == 'sound':
        f, rows, px = fitted(b.text.upper(), bold, w, h, top=160, least=24)
        layer = Image.new('RGBA', (round(w), round(h)))
        ld = ImageDraw.Draw(layer)
        total = len(rows) * px * 1.1
        for n, row in enumerate(rows):
            ld.text((w / 2, (h - total) / 2 + n * px * 1.1 + px / 2), row, font=f, anchor='mm', fill=(250, 210, 40), stroke_width=max(3, px // 12), stroke_fill=(0, 0, 0))
        layer = layer.rotate(b.turn, expand=True, resample=Image.BICUBIC)
        im.paste(layer, (round(x + w / 2 - layer.width / 2), round(y + h / 2 - layer.height / 2)), layer)
        return
    fill = (255, 246, 196) if b.kind == 'caption' else (255, 255, 255)
    box = (x, y, x + w, y + h)
    if b.kind == 'caption':
        d.rectangle(box, fill=fill, outline=(0, 0, 0), width=line)
    elif b.kind == 'thought':
        d.rounded_rectangle(box, radius=min(w, h) / 2, fill=fill, outline=(0, 0, 0), width=line)
    else:
        d.ellipse(box, fill=fill, outline=(0, 0, 0), width=line)
    if b.tail and b.kind in ('speech', 'thought'):
        cx, cy = x + w / 2, y + h / 2
        tx, ty = b.tail
        if b.kind == 'speech':
            ang = math.atan2(ty - cy, tx - cx) + math.pi / 2
            half = min(w, h) * 0.16
            base = [(cx + math.cos(ang) * half, cy + math.sin(ang) * half), (cx - math.cos(ang) * half, cy - math.sin(ang) * half)]
            d.polygon([base[0], (tx, ty), base[1]], fill=fill, outline=(0, 0, 0), width=line)
            # the bubble's inside again, over the tail's root, so the two read as one shape
            inset = line + 1
            d.ellipse((x + inset, y + inset, x + w - inset, y + h - inset), fill=fill)
        else:
            for k, r in ((0.62, 0.09), (0.8, 0.06), (0.95, 0.035)):
                px_, py_ = cx + (tx - cx) * k, cy + (ty - cy) * k
                rr = min(w, h) * r
                d.ellipse((px_ - rr, py_ - rr, px_ + rr, py_ + rr), fill=fill, outline=(0, 0, 0), width=line)
    pad = 0.08 if b.kind == 'caption' else 0.2
    tw, th = w * (1 - 2 * pad), h * (1 - (0.2 if b.kind == 'caption' else 0.36))
    f, rows, px = fitted(b.text, plain, tw, th)
    total = len(rows) * px * 1.18
    for n, row in enumerate(rows):
        at_x = x + w * pad if b.kind == 'caption' else x + w / 2
        d.text((at_x, y + (h - total) / 2 + n * px * 1.18 + px * 0.59), row, font=f, fill=(20, 20, 20), anchor='lm' if b.kind == 'caption' else 'mm')


def render(page: Page, scale: float = 1.0) -> Image.Image:
    w, h = (round(v) for v in page.size)
    im = Image.new('RGB', (w, h), colour(page.background))
    for p in page.panels:
        draw_panel(page, im, p)
    plain, bold = FONTS / 'plain.ttf', FONTS / 'stencil.ttf'
    for b in page.bubbles:
        draw_bubble(page, im, b, plain, bold)
    return im if scale == 1 else im.resize((round(w * scale), round(h * scale)), Image.LANCZOS)


def render_all(scene_dir: Path) -> list[Path]:
    '''Every page of a scene as SCENE/render/comic-01.png and on; pages taken away go too.'''
    out = Path(scene_dir) / 'render'
    out.mkdir(parents=True, exist_ok=True)
    made = []
    for n, path in enumerate(pages(scene_dir), 1):
        target = out / f'comic-{n:02}.png'
        render(load(path)).save(target)
        made.append(target)
    for old in out.glob('comic-*.png'):
        if old not in made:
            old.unlink()
    return made
