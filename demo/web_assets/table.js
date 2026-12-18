import {api, header, icon, node, number, title} from './ui.js';

const COLUMN = 148;
const GUTTER = 39;
const ROW = 31;
const HEAD = 39;
const GROUP = 31;
const TILE_ROWS = 16;
const TILE_COLUMNS = 8;
const MAX_TILES = 28;
const MIN_COLUMN = 80;
const RESIZE_EDGE = 24;
const queue = [];
let active = 0;

function drain() {
  while (active < 4 && queue.length) {
    const item = queue.shift();
    if (!item.visible()) {
      item.resolve(null);
      continue;
    }
    active++;
    item.load().then(item.resolve, item.reject).finally(() => { active--; drain(); });
  }
}

function scheduled(load, visible) {
  return new Promise((resolve, reject) => {
    queue.push({load, visible, resolve, reject});
    drain();
  });
}

export function tableViewport({groups, snapshot, mode = 'read', label = 'Tabella', resizable = false,
  selection, onColumn, onAll, onSubmit, onStale, highlighted = new Set()}) {
  let columnCount = 0;
  const sections = groups.map(group => {
    const first = columnCount;
    columnCount += group.columns?.length ?? group.table.column_count;
    return {...group, first, stop: columnCount, rows: group.table.data_row_count ?? group.table.row_count};
  });
  const grouped = sections.some(section => section.columns);
  const heading = HEAD + (grouped ? GROUP : 0);
  const tiles = new Map();
  const pending = new Set();
  const headers = sections.map(section => new Map((section.columns ?? section.table.columns ?? [])
    .map((col, index) => [section.columns ? index : col.column_index, col])));
  const surface = node('div', {class: 'table-surface'});
  const grid = node('div', {class: `table-viewport ${mode}${resizable ? ' resizable' : ''}`, role: 'grid', tabindex: '0', 'aria-label': label,
    'aria-readonly': mode === 'select' ? undefined : 'true', 'aria-colcount': columnCount + 1,
    style: {'--row-height': `${ROW}px`, '--head-height': `${HEAD}px`}}, surface);
  let frame = 0;
  let visible = false;
  let hot = null;
  let error = null;
  const widths = new Map();
  const offsets = resizable ? new Float64Array(columnCount + 1) : null;
  let baseWidth;
  let offsetsDirty = true;
  let drag = null;
  let revealColumn = !grouped && groups.length === 1 && highlighted.size ? Math.min(...highlighted) : null;

  function drawSoon() {
    if (!frame) frame = requestAnimationFrame(() => draw(visible));
  }

  function setWidth(index, width) {
    const next = Math.max(MIN_COLUMN, Math.round(width));
    if (widths.get(index) !== next) {
      widths.set(index, next);
      offsetsDirty = true;
    }
  }

  function layoutColumns(width) {
    if (offsets && (offsetsDirty || baseWidth !== width)) {
      for (let x = 0; x < columnCount; x++) offsets[x + 1] = offsets[x] + (widths.get(x) ?? width);
      offsetsDirty = false;
    }
    baseWidth = width;
  }

  function offsetAt(index) {
    return offsets ? offsets[index] : index * baseWidth;
  }

  function columnAt(position) {
    if (!offsets) return Math.floor(position / baseWidth);
    let first = 0;
    let last = columnCount;
    while (first < last) {
      const middle = Math.floor((first + last) / 2);
      if (offsets[middle + 1] <= position) first = middle + 1;
      else last = middle;
    }
    return first;
  }

  function dragWidth(scroll) {
    setWidth(drag.index, drag.width + drag.pointerX - drag.startX + scroll - drag.scrollX);
  }

  function resizeHandle(index, width, text) {
    return node('div', {class: 'column-resize', role: 'separator', tabindex: '0',
      'aria-label': `Ridimensiona la colonna ${text}`, 'aria-orientation': 'vertical',
      'aria-valuemin': MIN_COLUMN, 'aria-valuenow': width, 'aria-valuetext': `${width} pixel`, 'data-focus': `resize-${index}`,
      onpointerdown: event => {
        if (event.button !== 0 || drag) return;
        event.preventDefault();
        drag = {index, width, pointerId: event.pointerId, startX: event.clientX, pointerX: event.clientX,
          scrollX: grid.scrollLeft, moved: false};
        grid.setPointerCapture(event.pointerId);
        grid.classList.add('resizing');
      },
      onkeydown: event => {
        const direction = {ArrowLeft: -1, ArrowRight: 1}[event.key];
        if (!direction && event.key !== 'Home') return;
        event.preventDefault();
        if (direction) setWidth(index, (widths.get(index) ?? width) + direction * (event.shiftKey ? 80 : 20));
        else offsetsDirty = widths.delete(index) || offsetsDirty;
        revealColumn = index;
        drawSoon();
      },
    });
  }

  function load(section, sectionIndex, row, column) {
    const key = `${sectionIndex}/${row}/${column}`;
    if (tiles.has(key) || pending.has(key) || error) return;
    const projection = section.columns?.slice(column, column + TILE_COLUMNS);
    pending.add(key);
    scheduled(() => api('viewport', {params: {snapshot, table_id: section.table.table_id,
      row_offset: row, row_limit: TILE_ROWS, data_rows: true, column_offset: projection ? 0 : column, column_limit: TILE_COLUMNS,
      ...(projection ? {column_indexes: projection.map(col => col.column_index).join(',')} : {}),
      ...(resizable ? {full_text: true} : {}),
    }}), () => grid.isConnected && visible).then(data => {
      if (!data) return;
      if (tiles.size >= MAX_TILES) tiles.delete(tiles.keys().next().value);
      const positions = new Map(data.row_indexes.map((index, i) => [index, data.row_offset + i]));
      tiles.set(key, new Map(data.cells.map(cell => [`${positions.get(cell.row_index)}/${cell.column_index}`, cell])));
      section.rows = data.table.data_row_count;
      data.columns.forEach((col, index) => headers[sectionIndex].set(column + index, col));
      drawSoon();
    }).catch(problem => {
      error = problem;
      if (problem.code === 'stale_snapshot') onStale?.(problem);
      drawSoon();
    }).finally(() => pending.delete(key));
  }

  function draw(fetch = visible) {
    frame = 0;
    if (!grid.isConnected) return;
    const columnWidth = !grouped && columnCount > 0 && columnCount <= 3 ?
      Math.max(104, Math.min(COLUMN, Math.floor((grid.clientWidth - GUTTER) / columnCount))) : COLUMN;
    let edgeScroll = 0;
    const currentScroll = grid.scrollLeft;
    if (drag?.moved) {
      const edge = grid.getBoundingClientRect().left + grid.clientWidth;
      if (drag.pointerX > drag.startX) edgeScroll = Math.max(0, Math.min(RESIZE_EDGE, drag.pointerX - edge + RESIZE_EDGE));
      dragWidth(currentScroll + edgeScroll);
    }
    layoutColumns(columnWidth);
    const rows = Math.max(0, ...sections.map(section => section.rows));
    grid.setAttribute('aria-rowcount', rows + 1);
    surface.style.height = `${heading + rows * ROW}px`;
    surface.style.width = `${GUTTER + offsetAt(columnCount)}px`;
    if (edgeScroll) grid.scrollLeft = currentScroll + edgeScroll;
    if (revealColumn !== null) {
      const boundary = GUTTER + offsetAt(revealColumn + 1);
      grid.scrollLeft = Math.min(Math.max(grid.scrollLeft, boundary - grid.clientWidth + 8), boundary - GUTTER - 8);
      revealColumn = null;
    }
    const scrollX = grid.scrollLeft;
    const scrollY = grid.scrollTop;
    const x0 = columnAt(scrollX);
    const x1 = Math.min(columnCount, columnAt(scrollX + grid.clientWidth) + 2);
    const y0 = Math.max(0, Math.floor(scrollY / ROW));
    const y1 = Math.min(rows, Math.max(y0, Math.ceil((scrollY + grid.clientHeight - heading) / ROW)));
    const focused = grid.contains(document.activeElement) ? document.activeElement.dataset.focus : null;
    const body = Array.from({length: Math.max(0, y1 - y0)}, (_, index) =>
      node('div', {role: 'row', 'aria-rowindex': index + y0 + 2, class: 'data-row',
        style: {top: `${heading + (y0 + index) * ROW}px`}},
      node('div', {role: 'rowheader', class: 'row-number', style: {left: `${scrollX}px`}}, number.format(y0 + index + 1))));
    const top = node('div', {class: 'table-head', style: {top: `${scrollY}px`, height: `${heading}px`}});
    const headerRow = node('div', {role: 'row', 'aria-rowindex': '1', class: 'head-row',
      style: {top: `${grouped ? GROUP : 0}px`}});
    const corner = node('div', {class: 'table-corner', role: 'columnheader', style: {left: `${scrollX}px`}});
    if (mode === 'select' && sections.length === 1 && onAll) {
      const state = selection(sections[0].table, null);
      corner.append(node('button', {class: 'corner-button', type: 'button', 'data-focus': 'corner',
        'aria-label': `Seleziona tutta la tabella ${title(sections[0].table)}`,
        title: 'Seleziona tutta la tabella', 'aria-pressed': String(state), onclick: event => onAll(sections[0].table, event)}, icon('select', 16)));
    } else corner.textContent = '#';
    headerRow.append(corner);
    top.append(headerRow);

    for (const [sectionIndex, section] of sections.entries()) {
      if (section.stop <= x0 || section.first >= x1) continue;
      const left = GUTTER + offsetAt(section.first);
      const groupWidth = offsetAt(section.stop) - offsetAt(section.first);
      if (grouped) top.append(node('div', {class: 'source-band', title: title(section.table),
        style: {left: `${left}px`, width: `${groupWidth}px`, paddingLeft: `${Math.min(
          Math.max(12, scrollX + GUTTER - left + 12), groupWidth - 40)}px`}}, title(section.table)));
      for (let x = Math.max(x0, section.first); x < Math.min(x1, section.stop); x++) {
        const index = x - section.first;
        const col = headers[sectionIndex].get(index);
        const columnBlock = Math.floor(index / TILE_COLUMNS) * TILE_COLUMNS;
        const width = offsetAt(x + 1) - offsetAt(x);
        const position = {left: `${GUTTER + offsetAt(x)}px`, width: `${width}px`};
        const selected = col && mode === 'select' && selection(section.table, col);
        const candidate = !grouped && highlighted.has(index);
        const colKey = `${sectionIndex}-${index}`;
        const state = `${candidate ? ' candidate' : ''}${selected ? ' selected' : ''}${hot === colKey ? ' hot' : ''}`;
        const text = col ? header(col) : '…';
        const headingCell = node('div', {class: `column-heading${state}`, role: 'columnheader', 'aria-colindex': x + 2,
          'aria-label': candidate && col ? `${text} · colonna candidata` : null,
          'data-column': colKey, style: position});
        if (mode === 'select' && col) {
          headingCell.classList.add('selectable');
          const label = candidate ? `${text} · colonna candidata` : col.distinct_count ? text : `${text} (senza valori validi)`;
          headingCell.append(node('button', {type: 'button', title: label, 'aria-label': label,
            'aria-disabled': col.distinct_count ? null : 'true', 'data-focus': colKey,
            'aria-pressed': Boolean(selected).toString(), onclick: event => onColumn(section.table, col, event),
            onkeydown: event => {
              if (event.key === 'Enter' && selected && !event.ctrlKey && !event.metaKey) {
                event.preventDefault();
                onSubmit?.();
              }
            }}, text));
        } else {
          headingCell.append(node('span', {title: text}, text));
        }
        if (resizable && col) headingCell.append(resizeHandle(x, width, text));
        headerRow.append(headingCell);
        for (let y = y0; y < Math.min(y1, section.rows); y++) {
          const rowBlock = Math.floor(y / TILE_ROWS) * TILE_ROWS;
          const tile = tiles.get(`${sectionIndex}/${rowBlock}/${columnBlock}`);
          if (fetch && !tile) load(section, sectionIndex, rowBlock, columnBlock);
          const data = tile?.get(`${y}/${col?.column_index}`);
          const value = data?.text;
          body[y - y0].append(node('div', {role: 'gridcell', 'aria-colindex': x + 2,
            class: `cell${state}${data?.is_header ? ' original-header' : ''}${tile && value == null ? ' missing' : ''}`,
            'data-column': colKey, title: value, style: position}, value ?? (tile ? '—' : '')));
        }
        if (fetch && !section.rows && !col) load(section, sectionIndex, 0, columnBlock);
      }
    }
    surface.replaceChildren(top, ...body);
    if (error) surface.append(node('button', {class: 'table-retry', type: 'button',
      title: error.message, style: {left: `${scrollX + GUTTER + 8}px`, top: `${scrollY + heading + 8}px`},
      onclick: () => { error = null; drawSoon(); }}, 'Riprova il caricamento'));
    if (focused) surface.querySelector(`[data-focus="${focused}"]`)?.focus({preventScroll: true});
    if (edgeScroll && grid.scrollLeft > currentScroll) drawSoon();
  }

  if (resizable) {
    grid.addEventListener('pointermove', event => {
      if (drag?.pointerId !== event.pointerId) return;
      drag.pointerX = event.clientX;
      drag.moved ||= drag.pointerX !== drag.startX;
      drawSoon();
    });
    for (const type of ['pointerup', 'pointercancel', 'lostpointercapture']) grid.addEventListener(type, event => {
      if (drag?.pointerId !== event.pointerId) return;
      if (type === 'pointerup') {
        drag.pointerX = event.clientX;
        if (drag.moved || drag.pointerX !== drag.startX) dragWidth(grid.scrollLeft);
      }
      drag = null;
      grid.classList.remove('resizing');
      drawSoon();
    });
  }

  if (mode === 'select') {
    grid.addEventListener('pointerover', event => {
      const next = event.target.closest('.column-heading.selectable')?.dataset.column ?? null;
      if (next === hot) return;
      hot = next;
      surface.querySelectorAll('[data-column]').forEach(element => element.classList.toggle('hot', element.dataset.column === hot));
    });
    grid.addEventListener('pointerleave', () => {
      hot = null;
      surface.querySelectorAll('.hot').forEach(element => element.classList.remove('hot'));
    });
  }
  grid.addEventListener('scroll', drawSoon, {passive: true});
  const observer = new IntersectionObserver(([entry]) => {
    visible = entry.isIntersecting;
    if (visible) drawSoon();
  }, {rootMargin: '100px'});
  observer.observe(grid);
  const resize = new ResizeObserver(drawSoon);
  resize.observe(grid);
  grid.refreshSelection = () => draw(false);
  grid.dispose = () => { observer.disconnect(); resize.disconnect(); cancelAnimationFrame(frame); visible = false; };
  return grid;
}
