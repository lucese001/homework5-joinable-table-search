import {api, icon, message, node, number} from './ui.js';
import {clusterMap, colorAt} from './cluster-map.js';
import {clusterPanel} from './cluster-panel.js';

const modes = {kg: 'Grafo dei metadati', embedding: 'Embedding'};
const action = (label, handler, attributes = {}) =>
  node('button', {type: 'button', onclick: handler, ...attributes}, label);

function pagination(data, count, load) {
  const pages = Math.ceil(count / data.page_size);
  if (pages <= 1) return null;
  const page = Math.floor(data.offset / data.page_size) + 1;
  return node('div', {class: 'cluster-pagination'}, action('Precedente', () => load(data.offset - data.page_size),
    {disabled: page <= 1}), node('span', {}, `Pagina ${page} di ${pages}`),
  action('Successiva', () => load(data.offset + data.page_size), {disabled: page >= pages}));
}

export function clusterView(snapshot, {signal, goGraph, refresh, tableId, expandTable}) {
  const stage = clusterMap();
  const panel = clusterPanel(closePanel);
  const root = node('section', {class: 'cluster-page', 'aria-label': 'Esplorazione dei cluster'});
  const legend = node('div', {class: 'cluster-legend'});
  const stateMessage = node('div', {class: 'cluster-stage-message', 'aria-live': 'polite'});
  const breadcrumbs = node('div', {class: 'cluster-breadcrumbs'});
  const listing = node('section', {class: 'cluster-listing', 'aria-label': 'Indice dei cluster'});
  const modesBar = node('div', {class: 'cluster-tabs', role: 'group', 'aria-label': 'Vista dei cluster'});
  const tablet = matchMedia('(min-width: 640px)');
  const desktop = matchMedia('(min-width: 1024px)');
  const listLimit = () => desktop.matches ? 12 : tablet.matches ? 8 : 4;
  const fullscreenDialog = node('dialog', {class: 'cluster-fullscreen', 'aria-label': 'Mappa dei cluster a schermo intero'});
  let mode = 'kg';
  let overview;
  let parent;
  let selected;
  let table;
  let restoreFocus;
  let clusterTrigger;
  let request;
  let indexRequest;
  let indexPage;
  const tabs = Object.entries(modes).map(([name, label]) => {
    const button = action(label, () => { if (name !== mode) openMode(name); }, {'aria-pressed': String(mode === name)});
    modesBar.append(button);
    return button;
  });

  const board = node('div', {class: 'cluster-board'}, stage.surface, breadcrumbs, stage.toolbar,
    stateMessage, panel.dialog, legend);
  root.append(node('header', {class: 'page-heading cluster-heading'}, node('div', {}, node('h1', {}, 'Cluster'),
    node('p', {}, 'Esplora le comunità del grafo e le affinità semantiche tra tabelle.')), modesBar),
  board, listing, fullscreenDialog);

  function isFullscreen() {
    return document.fullscreenElement === board || fullscreenDialog.open;
  }

  function syncFullscreen() {
    const active = isFullscreen();
    const label = active ? 'Esci da schermo intero' : 'Mappa a schermo intero';
    stage.fullscreen.title = label;
    stage.fullscreen.setAttribute('aria-label', label);
    stage.fullscreen.setAttribute('aria-pressed', String(active));
  }

  async function toggleFullscreen() {
    if (fullscreenDialog.open) {
      fullscreenDialog.close();
      return;
    }
    if (document.fullscreenElement === board) {
      await document.exitFullscreen().catch(() => {});
      return;
    }
    try {
      await board.requestFullscreen();
      if (signal.aborted && document.fullscreenElement === board) await document.exitFullscreen();
    } catch {
      if (signal.aborted || fullscreenDialog.open) return;
      fullscreenDialog.append(board);
      fullscreenDialog.showModal();
      syncFullscreen();
      stage.fullscreen.focus({preventScroll: true});
    }
  }

  stage.fullscreen.addEventListener('click', toggleFullscreen, {signal});
  document.addEventListener('fullscreenchange', syncFullscreen, {signal});
  fullscreenDialog.addEventListener('close', () => {
    if (signal.aborted) return;
    root.insertBefore(board, listing);
    syncFullscreen();
    stage.fullscreen.focus({preventScroll: true});
  }, {signal});

  function ticket() {
    request?.abort();
    request = new AbortController();
    return AbortSignal.any([request.signal, signal]);
  }

  function call(endpoint, fields, current) {
    return api(endpoint, {params: {snapshot, view: mode, ...fields}, signal: current});
  }

  function errorMessage(error, current, retry) {
    if (current.aborted) return null;
    if (error.code === 'stale_snapshot') {
      refresh();
      return null;
    }
    return node('div', {class: 'cluster-error'}, message(error.message, 'error'),
      action(error.code === 'stale_clusters' ? 'Ricarica la vista' : 'Riprova',
        error.code === 'stale_clusters' ? () => openMode(mode) : retry));
  }

  function closePanel() {
    request?.abort();
    panel.hide();
    stage.announce('');
    const tableId = table?.table_id;
    if (table) {
      table = null;
      stage.select(selected, pickTable);
      renderBreadcrumbs();
    } else if (parent) {
      showChildren(parent, selected?.parent ? selected.id : null);
      return;
    } else {
      selected = null;
      if (overview) stage.select(null);
      renderBreadcrumbs();
    }
    const focus = restoreFocus?.isConnected ? restoreFocus :
      stage.marker(tableId) || (clusterTrigger?.isConnected ? clusterTrigger : stage.surface);
    focus.focus({preventScroll: !listing.contains(focus)});
    restoreFocus = selected ? clusterTrigger : null;
    if (!selected) clusterTrigger = null;
  }

  function renderBreadcrumbs() {
    breadcrumbs.replaceChildren();
    if (parent) {
      breadcrumbs.append(action('Panoramica', returnToOverview), node('span', {'aria-hidden': 'true'}, '›'),
        selected ? action(parent.title, () => showChildren(parent))
          : node('span', {class: 'cluster-crumb-current'}, parent.title));
      if (selected && selected.id !== parent.id) {
        breadcrumbs.append(node('span', {'aria-hidden': 'true'}, '›'),
          table ? action(selected.title, backToCluster) : node('span', {class: 'cluster-crumb-current'}, selected.title));
      }
      if (table) {
        breadcrumbs.append(node('span', {'aria-hidden': 'true'}, '›'),
          node('span', {class: 'cluster-crumb-current'}, table.title),
          action('Mostra colonne', () => renderTable(table)));
      } else {
        breadcrumbs.append(action('Tutte le tabelle', showParentMembers));
        if (selected && selected.id !== parent.id) {
          breadcrumbs.append(action('Mostra scheda', () => renderDetail(selected, true)));
        }
      }
      return;
    }
    if (!selected) return;
    breadcrumbs.append(action('Panoramica', () => {
      table = null;
      restoreFocus = clusterTrigger;
      closePanel();
    }), node('span', {'aria-hidden': 'true'}, '›'));
    if (table) {
      breadcrumbs.append(action(selected.title, backToCluster), node('span', {'aria-hidden': 'true'}, '›'),
        node('span', {class: 'cluster-crumb-current'}, table.title),
        action('Mostra colonne', () => renderTable(table)));
    } else {
      breadcrumbs.append(node('span', {class: 'cluster-crumb-current'}, selected.title),
        action('Mostra scheda', () => renderDetail(selected, true)));
    }
  }

  function renderOverview(data) {
    legend.replaceChildren(node('span', {class: 'cluster-legend-symbol', 'aria-hidden': 'true'}),
      node('span', {}, 'Area proporzionale al numero di tabelle'));
    stage.overview(data, openCluster);
    renderIndex(data);
    if (data.page_size !== listLimit()) openIndex(0, false);
    if (!data.total) stateMessage.replaceChildren(message('Nessun gruppo da visualizzare.'));
  }

  function renderIndex(data) {
    indexPage = data;
    const mapOrder = new Map(data.map.map((entry, index) => [entry.id, colorAt(index)]));
    listing.replaceChildren(node('header', {}, node('h2', {}, 'Tutti i cluster'),
      data.total > data.map.length && node('p', {}, `La panoramica mostra i ${data.map.length} gruppi più grandi.`)),
    node('ul', {}, data.items.map(item => node('li', {}, action([
      node('i', {style: {'--island-color': mapOrder.get(item.id) ?? '#85949f'}, 'aria-hidden': 'true'}),
      node('span', {}, item.title), node('small', {}, `${number.format(item.count)} tabelle`), icon('chevronRight', 15),
    ], event => openCluster(item, event.currentTarget))))),
    pagination(data, data.total, openIndex));
  }

  async function openIndex(offset, focus = true) {
    indexRequest?.abort();
    indexRequest = new AbortController();
    const current = AbortSignal.any([signal, indexRequest.signal]);
    const limit = listLimit();
    listing.querySelector('.cluster-error')?.remove();
    try {
      const data = await call('clusters', {offset, limit, build: overview.build}, current);
      if (current.aborted || parent) return;
      renderIndex(data);
      if (focus) listing.querySelector('button')?.focus({preventScroll: true});
    } catch (error) {
      const issue = errorMessage(error, current, () => openIndex(offset, focus));
      if (issue) listing.append(issue);
    }
  }

  function resizeIndex() {
    if (!indexPage || parent) return;
    const limit = listLimit();
    const offset = Math.floor(indexPage.offset / limit) * limit;
    openIndex(offset, listing.contains(document.activeElement));
  }

  tablet.addEventListener('change', resizeIndex, {signal});
  desktop.addEventListener('change', resizeIndex, {signal});

  async function openMode(name, target = null) {
    const current = ticket();
    indexRequest?.abort();
    indexPage = null;
    mode = name;
    overview = parent = selected = table = clusterTrigger = restoreFocus = null;
    panel.hide();
    stage.announce('');
    stage.overview({map: [], edges: []}, openCluster);
    tabs.forEach((tab, index) => tab.setAttribute('aria-pressed', String(Object.keys(modes)[index] === mode)));
    renderBreadcrumbs();
    listing.replaceChildren();
    legend.replaceChildren();
    stateMessage.replaceChildren(message('Caricamento della mappa…'));
    try {
      const data = await call('clusters', {limit: listLimit()}, current);
      if (current.aborted) return;
      overview = data;
      stateMessage.replaceChildren();
      renderOverview(data);
      if (target) {
        const hit = await call('clusters/locate', {table_id: target, build: data.build}, current);
        if (current.aborted) return;
        if (hit.cluster) openCluster(hit.cluster, null, hit);
        else stateMessage.replaceChildren(message('Questa tabella non è assegnata a un cluster nella vista Embedding.'));
      }
    } catch (error) {
      const issue = errorMessage(error, current, () => openMode(name, target));
      if (issue) stateMessage.replaceChildren(issue);
    }
  }

  async function openCluster(item, trigger, target = null) {
    const current = ticket();
    table = null;
    restoreFocus = clusterTrigger = trigger ?? clusterTrigger;
    stage.announce('');
    if (listing.contains(trigger)) board.scrollIntoView({block: 'start', behavior: 'instant'});
    panel.show(item.title, message('Caricamento della scheda…'), true);
    try {
      const data = await call('clusters/detail', {cluster: item.id, build: overview.build,
        ...(target?.hierarchy ? {hierarchy: target.hierarchy} : {})}, current);
      if (current.aborted) return;
      if (data.children?.length) {
        showChildren(data);
        if (target?.child) openChild(target.child, null, target);
        return;
      }
      selected = data;
      stage.select(data, pickTable);
      renderBreadcrumbs();
      renderDetail(data, true);
      if (target) openTable(target.table, null, 0, true);
    } catch (error) {
      const issue = errorMessage(error, current, () => openCluster(item, trigger, target));
      if (issue) panel.show(item.title, issue);
    }
  }

  function returnToOverview() {
    ticket();
    const target = parent?.id;
    parent = selected = table = clusterTrigger = restoreFocus = null;
    panel.hide();
    stage.announce('');
    renderBreadcrumbs();
    renderOverview(overview);
    if (indexPage) renderIndex(indexPage);
    (stage.island(target) ?? stage.surface).focus({preventScroll: true});
  }

  function showChildren(data, focusChild = null) {
    ticket();
    indexRequest?.abort();
    parent = data;
    selected = table = null;
    panel.hide();
    stage.announce('Seleziona un sottocluster.');
    stage.overview({map: data.children, edges: []}, openChild);
    renderBreadcrumbs();
    listing.replaceChildren(node('header', {}, node('h2', {}, 'Sottocluster')),
      node('ul', {}, data.children.map((item, index) => node('li', {}, action([
        node('i', {style: {'--island-color': colorAt(index)}, 'aria-hidden': 'true'}),
        node('span', {}, item.title), node('small', {}, `${number.format(item.count)} tabelle`),
        icon('chevronRight', 15),
      ], event => openChild(item, event.currentTarget))))));
    (stage.island(focusChild) ?? stage.surface).focus({preventScroll: true});
  }

  function showParentMembers() {
    ticket();
    selected = parent;
    table = null;
    stage.select(selected, pickTable);
    renderBreadcrumbs();
    renderDetail(selected, true);
  }

  async function openChild(item, trigger, target = null) {
    const current = ticket();
    table = null;
    restoreFocus = trigger;
    panel.show(item.title, message('Caricamento della scheda…'), true);
    try {
      const data = await call('clusters/detail',
        {cluster: parent.id, child: item.id, build: overview.build, hierarchy: parent.hierarchy}, current);
      if (current.aborted) return;
      selected = data;
      stage.select(data, pickTable);
      renderBreadcrumbs();
      renderDetail(data, true);
      if (target) openTable(target.table, null, 0, true);
    } catch (error) {
      const issue = errorMessage(error, current, () => openChild(item, trigger, target));
      if (issue) panel.show(item.title, issue);
    }
  }

  function renderDetail(data, focus = false) {
    const fields = data.parent
      ? {cluster: data.parent, child: data.id, hierarchy: data.hierarchy, build: data.build}
      : {cluster: data.id, build: data.build, ...(data.hierarchy ? {hierarchy: data.hierarchy} : {})};
    panel.cluster(data, {onTable: pickTable, onExpandTable: mode === 'embedding' && openTableOverlay,
      focus, onError: errorMessage,
      loadMembers: (offset, current) => call('clusters/detail', {...fields, offset}, AbortSignal.any([signal, current]))});
  }

  async function openTableOverlay(item, trigger) {
    if (trigger.getAttribute('aria-disabled') === 'true') return;
    trigger.setAttribute('aria-disabled', 'true');
    try {
      const {table: record} = await call('table', {table_id: item.id, column_limit: 1}, signal);
      if (!signal.aborted && mode === 'embedding' && panel.dialog.open && trigger.isConnected) {
        stateMessage.replaceChildren();
        expandTable(record, trigger, isFullscreen() ? board : undefined);
      }
    } catch (error) {
      const issue = errorMessage(error, signal, () => openTableOverlay(item, trigger));
      if (issue) stateMessage.replaceChildren(issue);
    } finally {
      trigger.removeAttribute('aria-disabled');
    }
  }

  function pickTable(item, trigger) {
    if (mode === 'kg') goGraph(item.id);
    else openTable(item, trigger, 0, true);
  }

  function backToCluster() {
    request?.abort();
    table = null;
    stage.announce('');
    stage.select(selected, pickTable);
    renderBreadcrumbs();
    renderDetail(selected, true);
  }

  async function openTable(item, trigger, offset = 0, revealMap = false) {
    const current = ticket();
    if (trigger) restoreFocus = trigger;
    if (panel.dialog.open) panel.show(item.title, message('Caricamento delle colonne…'));
    try {
      const data = await call('clusters/table',
        {offset, cluster: selected.parent ?? selected.id, table_id: item.id, build: overview.build}, current);
      if (current.aborted) return;
      table = data;
      stage.columns(data, showColumn);
      stage.announce(data.items.some(column => column.position) ? 'Seleziona una colonna nella mappa.'
        : 'Questa pagina non contiene colonne con embedding.');
      renderBreadcrumbs();
      if (revealMap && panel.narrow()) {
        panel.hide();
        stage.surface.focus({preventScroll: true});
      } else renderTable(data);
    } catch (error) {
      const issue = errorMessage(error, current, () => openTable(item, trigger, offset, revealMap));
      if (issue) panel.show(item.title, issue);
    }
  }

  function showColumn(item) {
    stage.highlight(item);
    stage.announce(item.title);
  }

  function renderTable(data) {
    panel.table(data, {onBack: backToCluster, onColumn: showColumn,
      pager: pagination(data, data.total, offset => openTable({id: data.table_id, title: data.title}, null, offset))});
  }

  function escape(event) {
    if (event.key === 'Escape' && !isFullscreen() && !panel.dialog.open && (selected || parent)) {
      event.preventDefault();
      if (parent && !selected) returnToOverview();
      else closePanel();
    }
  }

  root.addEventListener('keydown', escape, {signal});
  queueMicrotask(() => { if (!signal.aborted) openMode(tableId ? 'embedding' : mode, tableId); });
  return {root, dispose() {
    request?.abort();
    indexRequest?.abort();
    panel.dispose();
    stage.dispose();
    fullscreenDialog.close();
    if (document.fullscreenElement === board) document.exitFullscreen().catch(() => {});
  }};
}
