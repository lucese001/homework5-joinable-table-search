import {iconButton, node} from './ui.js';

const palette = ['#198779', '#7858b9', '#ad691a', '#3979bb', '#b85778', '#63852f', '#21839f', '#9864a9'];
const clamp = (value, min, max) => Math.max(min, Math.min(max, value));
const lerp = (old, next, amount) => old + (next - old) * amount;
export const colorAt = index => palette[index % palette.length];

export function clusterMap() {
  const reduced = matchMedia('(prefers-reduced-motion: reduce)');
  const canvas = node('canvas', {'aria-hidden': 'true'});
  const markers = node('div', {class: 'cluster-markers'});
  const surface = node('div', {class: 'cluster-surface', tabindex: '0',
    'aria-label': 'Mappa dei cluster. Usa le frecce per spostarti e più o meno per lo zoom.'}, canvas, markers);
  const hint = node('span', {class: 'cluster-map-hint', role: 'status'});
  const controls = node('div', {class: 'cluster-map-controls'},
    iconButton('minus', 'Riduci mappa', () => zoom(1 / 1.25)),
    iconButton('plus', 'Ingrandisci mappa', () => zoom(1.25)),
    iconButton('expand', 'Adatta mappa alla vista', fit));
  const toolbar = node('div', {class: 'cluster-map-tools'});
  const fullscreen = iconButton('fullscreen', 'Mappa a schermo intero', null, {'aria-pressed': 'false'});
  controls.append(fullscreen);
  toolbar.append(controls, hint);
  const drawing = canvas.getContext('2d');
  const events = new AbortController();
  const options = {signal: events.signal};
  let width = 0;
  let height = 0;
  let ratio = 1;
  let islands = [];
  let baseIslands = [];
  let bridges = [];
  let detail = null;
  let columnView = null;
  let pickedColumn = null;
  let dots = [];
  let frame = 0;
  let ticks = 0;
  let drag = null;
  let hovered = null;
  let camera = {x: 0, y: 0, scale: 1};
  let target = {...camera};

  function schedule() {
    if (!frame) frame = requestAnimationFrame(draw);
  }

  function fit() {
    const active = islands.find(island => island.id === detail?.id);
    const tray = width >= 820 && detail ? 178 : 0;
    if (columnView) target = {x: -tray / 2, y: -15, scale: 1};
    else if (active) {
      const scale = width < 560 ? 1.45 : 1.65;
      target = {x: -active.x * scale - tray / 2, y: -active.y * scale - 18, scale};
    } else target = {x: 0, y: 0, scale: 1};
    schedule();
  }

  function zoom(factor, x = width / 2, y = height / 2) {
    const scale = clamp(target.scale * factor, .65, 3.8);
    const step = scale / target.scale;
    target.x = x - width / 2 - (x - width / 2 - target.x) * step;
    target.y = y - height / 2 - (y - height / 2 - target.y) * step;
    target.scale = scale;
    schedule();
  }

  function anchor(reset) {
    const clusters = Math.max(1, islands.length);
    const max = Math.max(1, ...islands.map(island => island.count));
    for (const [index, island] of islands.entries()) {
      const [x, y] = island.position;
      const angle = index * 2.4;
      island.ax = x * width * .37 + 5 * Math.cos(angle);
      island.ay = y * height * .32 + 5 * Math.sin(angle);
      const unit = clamp(Math.min(width, height) / Math.sqrt(clusters) / 2.2, 16, 77);
      island.radius = clamp(unit * Math.sqrt(island.count / max), 6, 70);
      if (reset) Object.assign(island, {x: island.ax, y: island.ay, vx: 0, vy: 0});
    }
    ticks = 85;
    if (reduced.matches) while (ticks) settle();
  }

  function settle() {
    for (const island of islands) {
      island.vx = (island.vx + (island.ax - island.x) * .016) * .72;
      island.vy = (island.vy + (island.ay - island.y) * .016) * .72;
      island.x += island.vx;
      island.y += island.vy;
    }
    for (let i = 0; i < islands.length; i++) {
      for (let j = i + 1; j < islands.length; j++) {
        const a = islands[i];
        const b = islands[j];
        const dx = (b.x - a.x) || .01;
        const dy = b.y - a.y;
        const distance = Math.hypot(dx, dy);
        const space = a.radius + b.radius + 13;
        if (distance >= space) continue;
        const move = (space - distance) * .32 / distance;
        a.x -= dx * move;
        a.y -= dy * move;
        b.x += dx * move;
        b.y += dy * move;
      }
    }
    ticks--;
  }

  function pixel(x, y) {
    return [width / 2 + camera.x + x * camera.scale, height / 2 + camera.y + y * camera.scale];
  }

  function place(button, x, y, radius) {
    const [left, top] = pixel(x, y);
    button.style.left = `${left}px`;
    button.style.top = `${top}px`;
    button.style.setProperty('--diameter', `${Math.max(28, radius * 2 * camera.scale)}px`);
    button.hidden = left < -radius || left > width + radius || top < -radius || top > height + radius;
  }

  function glow(x, y, radius, color, active) {
    const halo = drawing.createRadialGradient(x, y, radius * .14, x, y, radius * 1.65);
    halo.addColorStop(0, color + (active ? '82' : '50'));
    halo.addColorStop(.56, color + '23');
    halo.addColorStop(1, color + '00');
    drawing.fillStyle = halo;
    drawing.fillRect(x - radius * 2, y - radius * 2, radius * 4, radius * 4);
    drawing.beginPath();
    drawing.arc(x, y, radius, 0, 2 * Math.PI);
    drawing.fillStyle = color + (active ? '22' : '12');
    drawing.fill();
    drawing.strokeStyle = color + (active ? 'ea' : '70');
    drawing.lineWidth = active ? 1.6 : .8;
    drawing.stroke();
  }

  function draw() {
    frame = 0;
    if (!width || !height || !drawing) return;
    if (ticks) {
      settle();
      if (detail && !columnView && !drag && ticks === 0) fit();
    }
    const moving = Object.keys(camera).some(key => Math.abs(camera[key] - target[key]) > .12);
    for (const key of Object.keys(camera)) {
      camera[key] = reduced.matches || !moving ? target[key] : lerp(camera[key], target[key], .18);
    }
    drawing.setTransform(ratio, 0, 0, ratio, 0, 0);
    drawing.clearRect(0, 0, width, height);
    const focus = islands.find(island => island.id === detail?.id);
    if (columnView) {
      const [x, y] = pixel(0, 0);
      glow(x, y, Math.min(width, height) * .25 * camera.scale, focus?.color ?? palette[0], true);
    } else {
      const contact = focus?.id || hovered;
      if (contact) for (const edge of bridges) {
        if (edge.from !== contact && edge.to !== contact) continue;
        const from = islands.find(island => island.id === edge.from);
        const to = islands.find(island => island.id === edge.to);
        if (!from || !to) continue;
        const [x1, y1] = pixel(from.x, from.y);
        const [x2, y2] = pixel(to.x, to.y);
        drawing.beginPath();
        drawing.moveTo(x1, y1);
        drawing.quadraticCurveTo((x1 + x2) / 2, (y1 + y2) / 2 - 18, x2, y2);
        drawing.strokeStyle = '#47719385';
        drawing.lineWidth = clamp(Math.log2(edge.count + 1) / 3, 1, 3);
        drawing.stroke();
      }
      for (const [index, island] of islands.entries()) {
        const [x, y] = pixel(island.x, island.y);
        const active = focus === island || hovered === island.id;
        const radius = (focus === island ? Math.max(island.radius + 22, 38) : island.radius) * camera.scale;
        drawing.globalAlpha = focus && focus !== island ? .32 : 1;
        glow(x, y, radius, island.color, active);
        if (focus !== island) {
          for (let dot = 0; dot < 11; dot++) {
            const angle = dot * 2.4 + index;
            const spread = Math.sqrt((dot + .5) / 11) * radius * .82;
            drawing.fillStyle = island.color + (dot % 3 ? '82' : 'c9');
            drawing.beginPath();
            drawing.arc(x + Math.cos(angle) * spread, y + Math.sin(angle) * spread, dot % 3 ? .85 : 1.45, 0, 2 * Math.PI);
            drawing.fill();
          }
        }
        drawing.globalAlpha = 1;
        place(island.button, island.x, island.y, island.radius);
      }
    }
    for (const [index, dot] of dots.entries()) {
      const [x, y] = dot.item.position;
      const spread = columnView ? Math.min(width, height) * .23 : Math.max(focus.radius + 13, 30) * .78;
      const angle = index * 2.4;
      const displayX = (columnView ? 0 : focus.x) + x * spread + Math.cos(angle) * 5;
      const displayY = (columnView ? 0 : focus.y) + y * spread + Math.sin(angle) * 5;
      place(dot.button, displayX, displayY, 8);
    }
    if (ticks || moving) schedule();
  }

  function makeMarkers() {
    markers.replaceChildren();
    const active = islands.find(island => island.id === detail?.id);
    if (!columnView) {
      for (const island of islands) {
        const focus = island === active;
        island.button.classList.toggle('is-active', focus);
        island.button.tabIndex = focus ? -1 : 0;
        if (!focus) markers.append(island.button);
      }
    }
    const data = columnView?.items.filter(item => item.position) || (active ? detail?.points : null) || [];
    dots = data.map(item => {
      const button = node('button', {class: 'cluster-map-dot', type: 'button', title: item.title,
        'aria-label': item.title, 'aria-pressed': columnView ? 'false' : null,
        onclick: () => (columnView ? pickedColumn : detail.onPick)?.(item, button)},
      node('span', {}, item.title));
      button.style.setProperty('--island-color', active?.color ?? palette[0]);
      markers.append(button);
      return {item, button};
    });
  }

  function overview(data, onPick) {
    detail = null;
    columnView = null;
    hovered = null;
    baseIslands = data.map.map((entry, index) => {
      const color = colorAt(index);
      const button = node('button', {type: 'button', class: 'cluster-island', 'aria-label': entry.title,
        title: entry.title, onclick: () => onPick(entry, button),
        onpointerenter: () => { hovered = entry.id; schedule(); },
        onpointerleave: () => { hovered = null; schedule(); },
        onfocus: () => { hovered = entry.id; schedule(); },
        onblur: () => { hovered = null; schedule(); }},
      node('span', {class: 'cluster-island-label'}, entry.title));
      button.style.setProperty('--island-color', color);
      if (index < 10) button.classList.add('has-label');
      return {...entry, button, color};
    });
    islands = baseIslands;
    bridges = data.edges;
    anchor(true);
    makeMarkers();
    fit();
  }

  function select(selection, onPick) {
    detail = selection && {...selection, onPick};
    columnView = null;
    if (selection && !baseIslands.some(island => island.id === selection.id)) {
      islands = [...baseIslands.slice(0, 47), {...selection, position: [0, 0],
        button: node('button', {type: 'button'}), color: palette[0]}];
      anchor(true);
    } else if (islands !== baseIslands) {
      islands = baseIslands;
      anchor(true);
    }
    makeMarkers();
    fit();
  }

  function columns(data, onPick) {
    columnView = data;
    pickedColumn = onPick;
    makeMarkers();
    fit();
  }

  const resize = new ResizeObserver(() => {
    width = surface.clientWidth;
    height = surface.clientHeight;
    if (!width || !height) return;
    ratio = Math.min(2, devicePixelRatio || 1);
    canvas.width = Math.round(width * ratio);
    canvas.height = Math.round(height * ratio);
    anchor(true);
    fit();
  });
  resize.observe(surface);
  reduced.addEventListener('change', () => { anchor(false); fit(); }, options);
  surface.addEventListener('wheel', event => {
    if (!event.ctrlKey && !event.metaKey) return;
    event.preventDefault();
    const rect = surface.getBoundingClientRect();
    zoom(Math.exp(event.deltaY * -.003), event.clientX - rect.left, event.clientY - rect.top);
  }, {...options, passive: false});
  surface.addEventListener('pointerdown', event => {
    if (event.button !== 0 || event.target.closest('button')) return;
    drag = {id: event.pointerId, x: event.clientX, y: event.clientY, panX: target.x, panY: target.y};
    surface.setPointerCapture(event.pointerId);
  }, options);
  surface.addEventListener('pointermove', event => {
    if (drag?.id !== event.pointerId) return;
    target.x = drag.panX + event.clientX - drag.x;
    target.y = drag.panY + event.clientY - drag.y;
    schedule();
  }, options);
  for (const type of ['pointerup', 'pointercancel', 'lostpointercapture']) {
    surface.addEventListener(type, () => { drag = null; }, options);
  }
  surface.addEventListener('keydown', event => {
    if (event.target !== surface) return;
    const movement = {ArrowLeft: [40, 0], ArrowRight: [-40, 0], ArrowUp: [0, 40], ArrowDown: [0, -40]}[event.key];
    if (movement) {
      target.x += movement[0];
      target.y += movement[1];
      schedule();
    } else if (event.key === '+' || event.key === '=') zoom(1.25);
    else if (event.key === '-') zoom(.8);
    else if (event.key === 'Home') fit();
    else return;
    event.preventDefault();
  }, options);

  return {surface, toolbar, fullscreen, overview, select, columns, announce: text => { hint.textContent = text; },
    island: id => baseIslands.find(item => item.id === id)?.button,
    marker: id => dots.find(dot => dot.item.id === id)?.button,
    highlight(item) {
      for (const dot of dots) dot.button.setAttribute('aria-pressed', String(dot.item.id === item.id));
    },
    dispose() {
      events.abort();
      resize.disconnect();
      cancelAnimationFrame(frame);
    }};
}
