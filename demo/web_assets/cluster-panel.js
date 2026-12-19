import {iconButton, node, number} from './ui.js';

const relations = {source: 'Articoli di origine', link: 'Link ad articoli', header: 'Intestazioni condivise'};
const list = (items, render) => node('ul', {class: 'cluster-panel-list'},
  items.map(item => node('li', {}, render(item))));

export function clusterPanel(onClose) {
  const narrow = matchMedia('(max-width: 760px)');
  const dialog = node('dialog', {class: 'cluster-panel', 'aria-labelledby': 'cluster-panel-title'});
  const title = node('h2', {id: 'cluster-panel-title'});
  const close = iconButton('close', 'Chiudi scheda cluster', onClose);
  const content = node('div', {class: 'cluster-panel-body'});
  const grip = node('button', {type: 'button', class: 'cluster-panel-grip', 'aria-label': 'Ridimensiona scheda',
    title: 'Ridimensiona scheda con il trascinamento o le frecce'});
  const handle = node('div', {class: 'cluster-panel-handle', tabindex: '0',
    'aria-label': 'Sposta scheda con il trascinamento o le frecce'}, title);
  dialog.append(node('header', {}, handle, close), content, grip);
  let membersRequest;
  let gesture;
  const resizeObserver = new ResizeObserver(() => keepInBounds());

  function geometry() {
    const board = dialog.parentElement.getBoundingClientRect();
    const panel = dialog.getBoundingClientRect();
    return {x: panel.left - board.left, y: panel.top - board.top, w: panel.width, h: panel.height};
  }

  function place({x, y, w, h}) {
    if (narrow.matches) {
      dialog.style.height = `${Math.max(Math.min(240, innerHeight), Math.min(innerHeight * .94, h))}px`;
      return;
    }
    const board = dialog.parentElement;
    const width = Math.min(board.clientWidth - 16, Math.max(270, w));
    const height = Math.min(board.clientHeight - 16, Math.max(210, h));
    Object.assign(dialog.style, {
      width: `${width}px`, height: `${height}px`,
      left: `${Math.max(8, Math.min(board.clientWidth - width - 8, x))}px`,
      top: `${Math.max(8, Math.min(board.clientHeight - height - 8, y))}px`,
      right: 'auto', bottom: 'auto',
    });
  }

  function keepInBounds() {
    if (dialog.open && dialog.style.height) place(geometry());
  }

  function adjust(kind, initial, dx, dy) {
    if (kind === 'resize') dialog.classList.add('is-resized');
    if (narrow.matches) {
      if (kind === 'resize') place({...initial, h: initial.h - dy});
    } else if (kind === 'move') {
      place({...initial, x: initial.x + dx, y: initial.y + dy});
    } else {
      const left = Math.max(8, Math.min(initial.x + initial.w - 270, initial.x + dx));
      place({...initial, x: left, w: initial.w + initial.x - left, h: initial.h + dy});
    }
  }

  for (const [target, kind] of [[handle, 'move'], [grip, 'resize']]) {
    target.addEventListener('pointerdown', event => {
      if (event.button !== 0 || (kind === 'move' && narrow.matches)) return;
      gesture = {target, id: event.pointerId, initial: geometry(), x: event.clientX, y: event.clientY};
      target.setPointerCapture(event.pointerId);
      target.focus({preventScroll: true});
      event.preventDefault();
    });
    target.addEventListener('pointermove', event => {
      if (gesture?.target !== target || gesture.id !== event.pointerId) return;
      adjust(kind, gesture.initial, event.clientX - gesture.x, event.clientY - gesture.y);
    });
    for (const type of ['pointerup', 'pointercancel', 'lostpointercapture']) {
      target.addEventListener(type, () => { gesture = null; });
    }
    target.addEventListener('keydown', event => {
      const delta = {ArrowLeft: [-16, 0], ArrowRight: [16, 0], ArrowUp: [0, -16], ArrowDown: [0, 16]}[event.key];
      if (!delta || (kind === 'move' && narrow.matches)) return;
      event.preventDefault();
      adjust(kind, geometry(), ...delta);
    });
  }

  function show(heading, body, focus = false) {
    membersRequest?.abort();
    title.textContent = heading;
    content.replaceChildren(...(Array.isArray(body) ? body.filter(item => item) : [body]));
    if (!dialog.open) {
      if (narrow.matches) dialog.showModal();
      else dialog.show();
      resizeObserver.observe(dialog.parentElement);
      keepInBounds();
    }
    if (focus) close.focus({preventScroll: true});
  }

  function resize() {
    handle.tabIndex = narrow.matches ? -1 : 0;
    dialog.removeAttribute('style');
    dialog.classList.remove('is-resized');
    if (!dialog.open) return;
    const active = document.activeElement;
    dialog.close();
    if (narrow.matches) dialog.showModal();
    else dialog.show();
    if (dialog.contains(active)) active.focus({preventScroll: true});
  }

  handle.tabIndex = narrow.matches ? -1 : 0;
  narrow.addEventListener('change', resize);
  dialog.addEventListener('cancel', event => { event.preventDefault(); onClose(); });
  dialog.addEventListener('keydown', event => {
    if (event.key === 'Escape' && !narrow.matches) {
      event.preventDefault();
      event.stopPropagation();
      onClose();
    }
  });
  dialog.addEventListener('click', event => { if (event.target === dialog) onClose(); });

  function cluster(data, {onTable, onExpandTable, loadMembers, onError, focus}) {
    const controller = new AbortController();
    const current = controller.signal;
    const render = item => node('div', {class: 'cluster-member-actions'},
      node('button', {type: 'button', title: item.title, onclick: event => onTable(item, event.currentTarget)},
        node('span', {class: 'cluster-member-title'}, item.title), node('span', {'aria-hidden': 'true'}, '↗')),
      onExpandTable && iconButton('expand', `Apri tabella a schermo intero · ${item.title}`,
        event => onExpandTable(item, event.currentTarget), {class: 'cluster-expand-table'}));
    const rows = list(data.items, render);
    const more = node('button', {type: 'button', class: 'cluster-back', onclick: () => load()}, 'Carica altre tabelle');
    const feedback = node('div', {'aria-live': 'polite'});
    const scroll = node('div', {class: 'cluster-member-scroll', tabindex: '0', role: 'region',
      'aria-label': 'Elenco scorrevole delle tabelle del cluster'}, rows, more, feedback);
    let offset = data.items.length;
    let pending = false;
    let failed = false;
    more.hidden = offset >= data.count;

    async function load() {
      if (pending || offset >= data.count || current.aborted) return;
      pending = true;
      failed = false;
      const active = document.activeElement;
      const moveFocus = active === more || feedback.contains(active);
      more.hidden = false;
      more.setAttribute('aria-disabled', 'true');
      if (moveFocus) more.focus({preventScroll: true});
      feedback.replaceChildren();
      more.textContent = 'Caricamento…';
      try {
        const page = await loadMembers(offset, current);
        if (current.aborted) return;
        const additions = page.items.map(item => node('li', {}, render(item)));
        const retainFocus = moveFocus && document.activeElement === more;
        rows.append(...additions);
        offset = additions.length ? offset + additions.length : data.count;
        more.hidden = offset >= data.count;
        if (retainFocus) additions[0]?.querySelector('button').focus({preventScroll: true});
      } catch (error) {
        if (current.aborted) return;
        failed = true;
        const issue = onError(error, current, load);
        if (issue) feedback.replaceChildren(issue);
        const retainFocus = document.activeElement === more;
        more.hidden = Boolean(issue);
        if (retainFocus) feedback.querySelector('button')?.focus({preventScroll: true});
      } finally {
        pending = false;
        more.textContent = 'Carica altre tabelle';
        more.removeAttribute('aria-disabled');
      }
    }

    scroll.addEventListener('scroll', () => {
      if (!failed && scroll.scrollTop > 0 && scroll.scrollHeight - scroll.clientHeight - scroll.scrollTop < 65) load();
    });
    show(data.title, [
      node('p', {class: 'cluster-panel-count'}, `${number.format(data.count)} tabelle`),
      node('div', {class: 'cluster-terms'}, data.terms.map(term => node('span', {}, term))),
      Object.keys(data.relations).length > 0 && node('dl', {class: 'cluster-relations'},
        Object.entries(data.relations).map(([relation, count]) => node('div', {},
          node('dt', {}, relations[relation]), node('dd', {}, number.format(count))))),
      node('h3', {}, 'Tabelle del cluster'),
      scroll,
    ], focus);
    membersRequest = controller;
  }

  function table(data, {onBack, onColumn, pager}) {
    show(data.title, [
      node('button', {type: 'button', class: 'cluster-back', onclick: onBack}, '← Torna al cluster'),
      node('h3', {}, `Colonne della tabella · ${number.format(data.total)}`),
      data.items.length ? list(data.items, item => node('button', {type: 'button',
        disabled: !item.position, onclick: () => onColumn(item)},
      item.title, !item.position && node('small', {}, 'Embedding assente'))) :
        node('p', {}, 'Nessuna colonna disponibile.'),
      pager,
    ]);
  }

  function hide() {
    membersRequest?.abort();
    gesture = null;
    resizeObserver.disconnect();
    dialog.close();
  }

  return {dialog, show, cluster, table, hide, narrow: () => narrow.matches,
    dispose() { narrow.removeEventListener('change', resize); hide(); }};
}
