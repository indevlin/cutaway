'''A page for framing shots by eye. It opens from disk and needs nothing else.'''

from __future__ import annotations

import html
import json
from pathlib import Path

from .model import IMAGES, EpisodeError

PAGE = r'''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Framing: %(title)s</title>
<style>
  :root { color-scheme: dark; }
  * { box-sizing: border-box; }
  body { margin: 0; height: 100vh; display: grid; grid-template-columns: 230px 1fr 400px; background: #1d2423; color: #e9eeec; font: 15px/1.45 system-ui, sans-serif; }
  nav { overflow: auto; padding: 8px; background: #161c1b; }
  nav button { display: block; width: 100%%; padding: 4px; margin: 0 0 8px; border: 2px solid transparent; background: none; color: inherit; font: inherit; font-size: 12px; text-align: left; overflow-wrap: anywhere; cursor: pointer; }
  nav button[aria-current] { border-color: #f5a43a; }
  nav img { width: 100%%; display: block; margin-bottom: 4px; }
  main { position: relative; display: grid; place-items: center; overflow: hidden; padding: 16px; }
  #stage { position: relative; line-height: 0; cursor: crosshair; touch-action: none; }
  #stage img { max-width: 100%%; max-height: calc(100vh - 32px); user-select: none; -webkit-user-drag: none; }
  #frame { position: absolute; border: 2px solid #f5a43a; box-shadow: 0 0 0 9999px rgb(0 0 0 / .45); pointer-events: none; }
  #box { position: absolute; border: 2px dashed #7fe0ff; pointer-events: none; }
  #clip { position: absolute; inset: 0; overflow: hidden; pointer-events: none; }
  aside { overflow: auto; padding: 16px; background: #161c1b; }
  canvas { width: 100%%; background: #000; display: block; }
  label { display: block; margin: 14px 0 4px; }
  input[type=range] { width: 100%%; }
  input[type=text], select, textarea { width: 100%%; padding: 6px 8px; background: #24302e; color: inherit; border: 1px solid #40514e; font: inherit; }
  textarea { height: 190px; font: 13px/1.5 ui-monospace, monospace; }
  .row { display: flex; gap: 8px; margin-top: 10px; }
  .row button { padding: 8px 12px; border: 0; background: #f5a43a; color: #17201f; font: inherit; font-weight: 600; cursor: pointer; }
  .row button.plain { background: #33423f; color: inherit; }
  :focus-visible { outline: 3px solid #7fe0ff; outline-offset: 2px; }
  p { margin: 0 0 12px; color: #b3c1bd; }
</style></head>
<body>
<nav id="list" aria-label="Shots"></nav>
<main><div id="stage"><img id="shot" alt=""><div id="clip"><div id="frame"></div><div id="box" hidden></div></div></div></main>
<aside>
  <canvas id="view" width="960" height="540"></canvas>
  <label for="name">View name</label><input id="name" type="text" value="view">
  <label for="on">Who is in it (comma separated)</label><input id="on" type="text">
  <label for="zoom">Zoom <output id="zoomOut"></output></label><input id="zoom" type="range" min="1" max="6" step="0.05" value="1">
  <label for="roll">Roll <output id="rollOut"></output></label><input id="roll" type="range" min="-30" max="30" step="0.5" value="0">
  <label for="move">Move</label><select id="move"><option value="">chosen for me</option>%(moves)s</select>
  <label for="yaml">For views: in episode.yaml</label><textarea id="yaml" readonly></textarea>
  <div class="row"><button id="copy">Copy</button><button id="noBox" class="plain">Clear cut-out box</button></div>
  <p style="margin-top:14px">Click to aim. Scroll to zoom. Hold Shift and drag around a person to lift them off the background.</p>
</aside>
<script>
const SHOTS = %(shots)s, W = %(w)d, H = %(h)d;
const $ = id => document.getElementById(id), img = $('shot');
let at = [50, 50], box = null, drag = null, current = null;

SHOTS.forEach(s => {
  const b = document.createElement('button'), i = document.createElement('img');
  i.src = s.url; i.loading = 'lazy'; i.alt = '';
  b.append(i, s.name); b.onclick = () => open(s, b); $('list').append(b); s.button = b;
});

function open(s, b) {
  current = s; box = null; at = [50, 50]; $('zoom').value = 1; $('roll').value = 0;
  document.querySelectorAll('nav button').forEach(x => x.removeAttribute('aria-current'));
  b.setAttribute('aria-current', 'true'); img.onload = draw; img.src = s.url;
}

function geometry() {
  const w = img.naturalWidth, h = img.naturalHeight, z = +$('zoom').value, roll = +$('roll').value;
  const scale = Math.max(W / w, H / h) * z, a = Math.abs(roll * Math.PI / 180);
  const hw = (W * Math.cos(a) + H * Math.sin(a)) / (2 * scale), hh = (H * Math.cos(a) + W * Math.sin(a)) / (2 * scale);
  let cx = w * at[0] / 100, cy = h * at[1] / 100;
  cx = hw * 2 <= w ? Math.min(Math.max(cx, hw), w - hw) : w / 2;
  cy = hh * 2 <= h ? Math.min(Math.max(cy, hh), h - hh) : h / 2;
  return { w, h, z, roll, scale, cx, cy };
}

function draw() {
  if (!current || !img.naturalWidth) return;
  const g = geometry(), c = $('view'), x = c.getContext('2d'), k = c.width / W;
  c.height = c.width * H / W;
  x.setTransform(1, 0, 0, 1, 0, 0); x.clearRect(0, 0, c.width, c.height);
  x.translate(c.width / 2, c.height / 2); x.rotate(-g.roll * Math.PI / 180); x.scale(g.scale * k, g.scale * k); x.drawImage(img, -g.cx, -g.cy);
  const f = $('frame').style, fw = W / g.scale / g.w * 100, fh = H / g.scale / g.h * 100;
  f.width = fw + '%%'; f.height = fh + '%%'; f.left = g.cx / g.w * 100 - fw / 2 + '%%'; f.top = g.cy / g.h * 100 - fh / 2 + '%%';
  f.transform = `rotate(${g.roll}deg)`;
  const b = $('box'); b.hidden = !box;
  if (box) { b.style.left = box[0] + '%%'; b.style.top = box[1] + '%%'; b.style.width = box[2] - box[0] + '%%'; b.style.height = box[3] - box[1] + '%%'; }
  $('zoomOut').value = g.z.toFixed(2); $('rollOut').value = g.roll + '°';
  const n = v => +v.toFixed(1), on = $('on').value.split(',').map(s => s.trim()).filter(Boolean);
  let y = `  ${$('name').value.trim() || 'view'}:\n    shot: ${JSON.stringify(current.name)}\n    focus: [${n(at[0])}, ${n(at[1])}]\n    zoom: ${g.z.toFixed(2)}\n`;
  if (on.length) y += `    who: [${on.join(', ')}]\n`;
  if (g.roll) y += `    roll: ${g.roll}\n`;
  if ($('move').value) y += `    move: ${$('move').value}\n`;
  if (box) y += `    cutout: {box: [${box.map(n).join(', ')}]}\n`;
  $('yaml').value = y;
}

function where(e) {
  const r = img.getBoundingClientRect();
  return [(e.clientX - r.left) / r.width * 100, (e.clientY - r.top) / r.height * 100].map(v => Math.min(100, Math.max(0, v)));
}
$('stage').addEventListener('pointerdown', e => {
  e.preventDefault(); $('stage').setPointerCapture(e.pointerId);
  const p = where(e); drag = { box: e.shiftKey, from: p }; if (!e.shiftKey) { at = p; draw(); }
});
$('stage').addEventListener('pointermove', e => {
  if (!drag) return; const p = where(e);
  if (drag.box) box = [Math.min(p[0], drag.from[0]), Math.min(p[1], drag.from[1]), Math.max(p[0], drag.from[0]), Math.max(p[1], drag.from[1])]; else at = p;
  draw();
});
$('stage').addEventListener('pointerup', () => { if (drag && drag.box && box && box[2] - box[0] < 2) box = null; drag = null; draw(); });
$('stage').addEventListener('wheel', e => { e.preventDefault(); $('zoom').value = +$('zoom').value * (e.deltaY < 0 ? 1.06 : 1 / 1.06); draw(); }, { passive: false });
['name', 'on', 'zoom', 'roll', 'move'].forEach(id => $(id).addEventListener('input', draw));
$('noBox').onclick = () => { box = null; draw(); };
$('copy').onclick = () => { $('yaml').select(); document.execCommand('copy'); $('copy').textContent = 'Copied'; setTimeout(() => $('copy').textContent = 'Copy', 1200); };
if (SHOTS.length) open(SHOTS[0], SHOTS[0].button);
</script></body></html>
'''


def write(shots: Path, out: Path, size: tuple[int, int] = (1920, 1080)) -> Path:
    from .camera import MOVES

    files = sorted(p for p in shots.glob('*') if p.suffix.lower() in IMAGES) if shots.is_dir() else []
    if not files:
        raise EpisodeError(f'no pictures in {shots}')
    items = json.dumps([{'name': p.name, 'url': p.as_uri()} for p in files]).replace('</', '<\\/')
    moves = ''.join(f'<option>{m}</option>' for m in MOVES)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(PAGE % {'title': html.escape(shots.name), 'shots': items, 'w': size[0], 'h': size[1], 'moves': moves}, encoding='utf-8')
    return out
