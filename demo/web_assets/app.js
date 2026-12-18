import {api, dimensions, empty, header, icon, iconButton, message, node, number, overlay, percent, seconds, title} from './ui.js';
import {tableViewport} from './table.js';
import {graphChooser, graphView} from './graph.js';
import {coverageLabel, joinEvidence, semanticSignals} from './semantic.js';
import {clusterView} from './clusters.js';

const main = document.querySelector('#content');
const topbar = document.querySelector('#topbar');
const announcement = document.querySelector('#announcement');
const selections = new Map();
const views = new Set();
const homeCache = new Map();
const caps = {missing: 'mancante', incompatible: 'incompatibile', unavailable: 'temporaneamente indisponibile'};
const capabilityLabels = {browse: 'Catalogo', lexical: 'Ricerca lessicale', exact: 'Ricerca esatta', kg: 'Grafo dei metadati',
  hybrid: 'Ricerca ibrida', semantic_text: 'Ricerca semantica da testo', semantic: 'Ricerca di tabelle simili',
  semantic_join: 'Ricerca semantica per join'};
const searchModes = {
  ibrida: {label: 'Ibrida', apiMode: 'hybrid'},
  lessicale: {label: 'Lessicale', apiMode: 'catalog'},
  semantica: {label: 'Semantica', apiMode: 'semantic'},
};
const featuredLimit = 12;
const queryLength = 500;
const maxColumns = 32;
const minimumServiceVersion = 14;
const selectionTip = 'Tieni premuto Ctrl (Cmd su Mac) per selezionare più colonne.';
let state;
let graphHeaders = false;
let cartExpanded = true;
let busy = false;
let requestVersion = 0;
let renderController;
let matchController;
let lastResult = readSession('mentor.lastResult');
let submittedSelection;
let selectionBar;
let searchButton;
let searchField;

function readSession(key) {
  try { return JSON.parse(sessionStorage.getItem(key)); } catch { return null; }
}

function saveSession(key, data) {
  try { sessionStorage.setItem(key, JSON.stringify(data)); } catch { /* The current page remains usable. */ }
}

function deleteSession(key) {
  try { sessionStorage.removeItem(key); } catch { /* Storage may be disabled. */ }
}

function showNotice(text, type = 'notice', retry) {
  const notice = message(text, type);
  if (retry) notice.append(node('button', {class: 'text-button notice-retry', type: 'button', onclick: retry}, 'Riprova'));
  document.querySelector('#page-notice')?.replaceChildren(notice);
}
function path() { return location.pathname; }
function params() { return new URLSearchParams(location.search); }
function homeMode() {
  const requested = params().get('modo');
  return Object.hasOwn(searchModes, requested) ? requested : 'ibrida';
}
function homeSearchUrl(q, mode) {
  const query = new URLSearchParams(q ? {q} : {});
  if (q && mode !== 'ibrida') query.set('modo', mode);
  return query.size ? `/?${query}` : '/';
}
function resultId() { return params().get('id') || lastResult; }
function reportedError(error) {
  if (error.name === 'AbortError') return;
  if (error.code === 'stale_snapshot') {
    closeDialogs();
    refresh({stale: true});
  } else showNotice(error.message, 'error');
}

function navigate(url, {replace = false, searchDraft} = {}) {
  if (busy) cancelMatches();
  closeDialogs();
  const old = history.state ?? {};
  if (!replace) history.replaceState({...old, scroll: window.scrollY}, '');
  history[replace ? 'replaceState' : 'pushState']({searchDraft}, '', url);
  window.scrollTo(0, 0);
  render();
  main.focus({preventScroll: true});
}

function closeDialogs() {
  [...document.querySelectorAll('dialog[open]')].reverse().forEach(dialog => dialog.close());
}

function cancelMatches() {
  requestVersion++;
  matchController?.abort();
  matchController = null;
  busy = false;
  if (selectionBar) document.querySelector('#page-notice')?.replaceChildren();
}

function link(label, url, symbol, current) {
  return node('a', {href: url, 'aria-current': current ? 'page' : null, onclick: event => {
    if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey || event.button) return;
    event.preventDefault();
    navigate(url);
  }}, symbol && icon(symbol, 17), label);
}

function countSelection() {
  return [...selections.values()].reduce((total, item) => total + (item.all ? item.eligible - (item.excluded?.length ?? 0) : item.columns.length), 0);
}

function selected(table, column) {
  const group = selections.get(table.table_id);
  if (!column) return !group?.all ? false : group.excluded?.length ? 'mixed' : true;
  return Boolean(group && (group.all ? column.distinct_count && !group.excluded?.includes(column.column_id) :
    group.columns.some(item => item.column_id === column.column_id)));
}

function selectColumn(table, column, event) {
  if (!column.distinct_count) {
    showNotice(`${header(column)} in ${title(table)} non contiene valori dati validi.`, 'error');
    return;
  }
  if (busy) cancelMatches();
  let group = selections.get(table.table_id);
  if (!(event.ctrlKey || event.metaKey)) {
    const same = countSelection() === 1 && selected(table, column) && !group?.all;
    selections.clear();
    if (!same) selections.set(table.table_id, {table, columns: [column]});
  } else if (group?.all) {
    const excluded = new Set(group.excluded ?? []);
    if (excluded.has(column.column_id)) excluded.delete(column.column_id);
    else excluded.add(column.column_id);
    if (excluded.size === group.eligible) selections.delete(table.table_id);
    else selections.set(table.table_id, {...group, excluded: [...excluded]});
  } else {
    group ??= {table, columns: []};
    group.columns = group.columns.some(item => item.column_id === column.column_id) ?
      group.columns.filter(item => item.column_id !== column.column_id) : [...group.columns, column];
    if (group.columns.length) selections.set(table.table_id, group);
    else selections.delete(table.table_id);
  }
  updateSelection();
}

async function selectAll(table, event) {
  if (busy) cancelMatches();
  const group = selections.get(table.table_id);
  if (group?.all) {
    if (group.excluded?.length) selections.set(table.table_id, {...group, excluded: []});
    else selections.delete(table.table_id);
    updateSelection();
    return;
  }
  const snapshot = state.snapshot;
  const keep = event.ctrlKey || event.metaKey;
  const previous = selectionRevision;
  try {
    const data = await api('table', {params: {snapshot, table_id: table.table_id, column_limit: 1}});
    if (snapshot !== state.snapshot || previous !== selectionRevision) return;
    const eligible = data.table.searchable_count;
    if (!eligible) { showNotice('Questa tabella non contiene colonne con valori validi.'); return; }
    if (!keep) selections.clear();
    selections.set(table.table_id, {table, all: true, eligible});
    updateSelection();
  } catch (error) { reportedError(error); }
}

let selectionRevision = 0;
let lastAnnouncedCount = 0;
function renderCart(amount, exactReady) {
  selectionBar.hidden = amount === 0;
  if (!amount) {
    selectionBar.replaceChildren();
    cartExpanded = true;
    return;
  }

  const toggle = node('button', {class: 'cart-toggle', type: 'button',
    title: cartExpanded ? 'Comprimi selezione verso destra' : 'Apri selezione',
    'aria-expanded': String(cartExpanded), 'aria-controls': 'selection-cart-body', onclick: () => {
      cartExpanded = !cartExpanded;
      updateSelection();
      selectionBar.querySelector('.cart-toggle').focus();
    }}, icon('select', 16), node('span', {}, 'Selezione'), icon('chevronRight', 16));
  function remove(table, column) {
    if (busy) cancelMatches();
    const group = selections.get(table.table_id);
    if (column && group.columns.length > 1) {
      group.columns = group.columns.filter(item => item.column_id !== column.column_id);
    } else selections.delete(table.table_id);
    updateSelection();
    (selectionBar.querySelector('.cart-remove') ?? selectionBar.querySelector('.cart-toggle') ?? searchField).focus();
  }
  const groups = [...selections.values()].map(({table, all, columns, excluded}) => {
    const rows = all ? [null] : columns;
    return node('li', {class: 'cart-group'}, node('strong', {class: 'cart-source'}, title(table)),
      node('ul', {}, rows.map(column => {
        const label = column ? header(column) : excluded?.length ? 'Tutta la tabella, con eccezioni' : 'Tutta la tabella';
        return node('li', {}, node('span', {}, label), iconButton('close', `Rimuovi ${label} da ${title(table)}`,
          () => remove(table, column), {class: 'icon-button cart-remove'}));
      })));
  });
  const clear = iconButton('trash', 'Svuota selezione', () => {
    if (busy) cancelMatches();
    selections.clear();
    updateSelection();
    searchField.focus();
  }, {class: 'icon-button cart-clear'});
  const singleColumn = amount === 1 && [...selections.values()][0].columns?.[0];
  const semanticReady = state?.capabilities.semantic_join === 'ready';
  const invalid = busy || amount > maxColumns;
  const body = node('div', {id: 'selection-cart-body', class: 'cart-body', hidden: !cartExpanded},
    node('ul', {class: 'cart-list'}, groups),
    amount > maxColumns && message(`La ricerca interattiva accetta fino a ${maxColumns} colonne con dati. Restringi la selezione.`, 'error'),
    amount <= maxColumns && !exactReady && message(state?.capability_details?.exact?.action ||
      'La ricerca esatta è indisponibile per questa generazione.'),
    node('div', {class: 'cart-search-group'}, node('h3', {}, 'Cerca tabelle per join'),
      [['lexical', 'Lessicale', exactReady], ['semantic', 'Semantica', semanticReady], ['hybrid', 'Ibrida', exactReady]]
        .map(([mode, label, ready]) => node('button', {class: 'button secondary cart-column-action', type: 'button',
          disabled: invalid || !ready, onclick: () => submitMatches(mode)}, label)),
      singleColumn && node('button', {class: 'button primary cart-column-action', type: 'button',
        disabled: invalid || !exactReady, onclick: () => submitMatches('lexical', {column: singleColumn})},
      'Trova colonne per un join esatto')),
    node('div', {class: 'cart-actions'}, clear));
  selectionBar.replaceChildren(toggle, body);
}

function updateSelection() {
  selectionRevision++;
  const amount = countSelection();
  const exactReady = state?.capabilities.exact === 'ready';
  if (searchButton) searchButton.disabled = busy;
  for (const view of views) if (view.isConnected) view.refreshSelection?.();
  if (!selectionBar || path() === '/grafo') return;
  const countText = `${number.format(amount)} ${amount === 1 ? 'colonna selezionata' : 'colonne selezionate'}`;
  if (amount !== lastAnnouncedCount) {
    lastAnnouncedCount = amount;
    announcement.textContent = countText;
  }
  renderCart(amount, exactReady);
  if (state?.snapshot) saveSession('mentor.selection', {snapshot: state.snapshot, items: [...selections], cartExpanded});
}

function viewport(groups, viewportMode, label, snapshot = state.snapshot, highlighted) {
  return tableViewport({groups, snapshot, highlighted, mode: viewportMode, label, selection: selected, onColumn: selectColumn,
    onAll: selectAll, onSubmit: submitMatches, onStale: reportedError});
}

function expand(groups, titleText, subtitle, trigger, snapshot = state.snapshot, highlighted, mount) {
  const grid = tableViewport({groups, snapshot, highlighted, label: titleText, resizable: true, onStale: reportedError});
  const dialog = overlay(titleText, subtitle, node('div', {class: 'table-overlay-body'}, grid), trigger, 'table-overlay', mount);
  dialog.addEventListener('close', () => grid.dispose());
}

function searchHeader() {
  const graphPage = path() === '/grafo';
  const clustersPage = path() === '/cluster';
  const label = 'Cerca tabelle';
  searchField = node('input', {type: 'search', name: 'q', maxlength: queryLength + ' /semantic'.length,
    autocomplete: 'off', oninput: event => event.currentTarget.setCustomValidity(''),
    value: history.state?.searchDraft ?? (graphPage ? '' : params().get('q')) ?? '', 'aria-label': label,
    title: 'Usa /semantic o /lexical per scegliere la modalità di ricerca.',
    placeholder: 'Cerca tabelle per nome o argomento…'});
  searchButton = iconButton('search', label, null, {type: 'submit'});
  const form = node('form', {class: 'search-form', role: 'search', onsubmit: event => {
    event.preventDefault();
    submitText();
  }}, searchField, searchButton);
  const brand = link('', '/', null, false);
  brand.className = 'brand';
  brand.setAttribute('aria-label', 'Source Discovery · Home');
  brand.append(node('span', {class: 'brand-mark'}, icon('logo', 22)), node('span', {}, 'Source Discovery'));
  topbar.replaceChildren(node('div', {class: 'topbar-inner'}, brand,
    node('div', {class: 'search-controls', hidden: path() === '/stato'}, form),
    node('nav', {'aria-label': 'Navigazione principale'}, link('Home', '/', 'home', path() === '/'),
      link('Risultati', lastResult ? `/risultati?id=${encodeURIComponent(lastResult)}` : '/risultati', 'results', path() === '/risultati'),
      link('Grafo', '/grafo', 'graph', graphPage), link('Cluster', '/cluster', 'grid', clustersPage))));
}

function heading(name, description, meta) {
  return node('header', {class: 'page-heading'}, node('div', {}, node('h1', {}, name), node('p', {}, description)), meta);
}

function resultMeta(data) {
  const count = ['exact', 'join'].includes(data.kind) ? (data.total === 1 ? 'colonna trovata' : 'colonne trovate') :
    (data.total === 1 ? 'tabella trovata' : 'tabelle trovate');
  return node('div', {class: 'result-meta', 'aria-live': 'polite'}, icon('clock', 16),
    `${number.format(data.total)} ${count} in ${seconds.format(data.elapsed_ms / 1000)} s`);
}

function matchDetails(item, result) {
  const sourcesByTarget = new Map();
  for (const match of item.matches) {
    const sources = sourcesByTarget.get(match.target.column_id) ?? new Set();
    sources.add(match.source.column_id);
    sourcesByTarget.set(match.target.column_id, sources);
  }
  const reused = [...sourcesByTarget.values()].some(sources => sources.size > 1);
  const details = node('details', {class: 'match-details'}, node('summary', {}, 'Colonne abbinate', icon('chevron', 15)));
  const lines = item.matches.map(match => {
    const group = result.query.find(source => source.table.table_id === match.source_table_id);
    return node('li', {}, node('small', {}, title(group.table)), node('div', {}, header(match.source), icon('arrow', 13), header(match.target)),
      match.overlap != null && node('small', {}, `Copertura esatta · ${percent.format(match.overlap / match.query_distinct)}`),
      match.semantic && semanticSignals({signals: {vector: match.semantic}}, {semanticLabel: 'Posizione semantica della colonna'}),
      joinEvidence(match, result.snapshot, reportedError));
  });
  details.append(node('ul', {class: 'match-list'}, lines));
  if (reused) details.append(message('Una colonna candidata contribuisce a più abbinamenti.'));
  if (item.header_hints?.length) details.append(node('p', {class: 'muted'}, `Intestazioni uguali: ${item.header_hints.map(header).join(', ')}`));
  return details;
}

function catalogEvidence(item) {
  const text = Object.values(item.evidence || {}).flat()[0];
  const graph = item.kg;
  const safe = text && new DOMParser().parseFromString(text, 'text/html').body.textContent;
  return [safe && node('p', {class: 'catalog-evidence', title: safe}, safe), Boolean(graph?.relations?.length) &&
    node('details', {class: 'match-details'}, node('summary', {}, `Grafo · posizione testuale ${graph.lexical_rank}`),
      node('p', {class: 'muted'}, `Bonus ${number.format(graph.bonus)}`),
      node('ul', {class: 'match-list'}, graph.relations.map(relation => node('li', {},
        `${({article_link: 'Link verso un articolo', shared_article: 'Stesso articolo', shared_header: 'Intestazione condivisa'})[relation.type]} · ` +
        `${relation.header ?? relation.node} · riferimento ${relation.reference_table_id}`))))];
}

function originBadge(inLexical, inSemantic) {
  if (!inLexical && !inSemantic) return null;
  const badge = inLexical && inSemantic ? 'L&S' : inLexical ? 'L' : 'S';
  const label = {L: 'Candidato lessicale', S: 'Candidato semantico', 'L&S': 'Candidato lessicale e semantico'}[badge];
  return node('span', {class: 'rank-badge origin', role: 'img', title: label, 'aria-label': label}, badge);
}

function rankingBadge(item, result) {
  if (item.matches) {
    return originBadge(Boolean(item.signals?.lexical) || item.matches.some(match => match.overlap != null),
      Boolean(item.signals?.vector) || item.matches.some(match => match.semantic));
  }
  if (result?.kind !== 'text') return null;
  if (result.mode === 'hybrid') {
    const inLexical = Boolean(item.signals?.lexical || result.effective === 'catalog');
    const inSemantic = Boolean(item.signals?.vector);
    return originBadge(inLexical, inSemantic);
  }
  if (result.mode !== 'catalog' || !item.kg) return null;
  const delta = item.kg.lexical_rank - item.kg.reranked_rank;
  if (!delta) return null;
  const places = Math.abs(delta);
  const label = `Il grafo ha fatto ${delta > 0 ? 'guadagnare' : 'perdere'} ${places} ${places === 1 ? 'posizione' : 'posizioni'}`;
  return node('span', {class: `rank-badge ${delta > 0 ? 'up' : 'down'}`, role: 'img', title: label, 'aria-label': label},
    `${delta > 0 ? '↑' : '↓'} ${number.format(places)}`);
}

function card(item, result) {
  const snapshot = result?.snapshot ?? state.snapshot;
  const targets = item.matches?.map(match => match.target) ?? (item.column ? [item.column] : []);
  const highlighted = new Set(targets.map(column => column.column_index));
  const grid = viewport([{table: item}], 'select', title(item), snapshot, highlighted);
  const home = path() === '/';
  const similar = state?.capabilities.semantic === 'ready';
  views.add(grid);
  return node('article', {class: 'table-card'}, node('header', {class: 'table-card-header'},
    item.rank && node('div', {class: 'rank-group'},
      node('span', {class: 'rank', 'aria-label': `Posizione ${item.rank}`}, `#${item.rank}`), rankingBadge(item, result)),
    node('div', {class: 'table-title'}, node('h2', {title: title(item)}, title(item)), node('p', {}, dimensions(item))),
    node('div', {class: 'card-actions'},
      iconButton('graph', `Apri nel grafo · ${title(item)}`, () => goGraph(item.table_id)),
      similar && iconButton('similarTables', `Cerca tabelle simili · ${title(item)}`,
        () => discover('similar', {table_id: item.table_id})),
      home && iconButton('grid', `Apri nel clustering · ${title(item)}`,
        () => navigate(`/cluster?${new URLSearchParams({tabella: item.table_id})}`)),
      iconButton('expand', `Espandi tabella · ${title(item)}`, event =>
        expand([{table: item}], title(item), dimensions(item), event.currentTarget, snapshot, highlighted)))),
  grid, item.matches ? node('footer', {class: 'card-footer'},
    item.coverage != null && node('div', {class: 'card-score'}, node('strong', {}, percent.format(item.coverage)),
      node('span', {}, `copertura esatta · ${item.matches.filter(match => match.overlap != null).length}/${result.query_columns} colonne`)),
    item.signals && semanticSignals(item, {lexicalLabel: 'Posizione esatta'}), matchDetails(item, result)) :
    item.signals ? node('footer', {class: 'card-footer semantic-footer'}, semanticSignals(item), catalogEvidence(item)) :
    node('div', {class: 'card-evidence'},
      result?.kind === 'text' && semanticSignals({signals: {lexical: {rank: item.rank}}}), catalogEvidence(item)));
}

function grid(items, result) {
  const offset = result?.page ? (result.page - 1) * result.page_size : 0;
  if (result?.kind === 'exact') {
    const [{table, columns: [source]}] = result.query;
    items = items.map((hit, index) => ({
      ...hit.table, rank: offset + index + 1, coverage: hit.coverage,
      matches: [{source_table_id: table.table_id, source, target: hit, overlap: hit.overlap,
        query_distinct: result.query_distinct, shared: hit.shared, missing: hit.missing}],
    }));
  } else if (result?.kind === 'join') {
    const {table, column: source} = result.source;
    result = {...result, query: [{table, columns: [source]}]};
    items = items.map(item => ({...item, matches: [{source_table_id: table.table_id, source,
      target: item.column, semantic: item.signals?.vector}]}));
  }
  return node('div', {class: 'card-grid'}, items.map(item => card(item, result)));
}

function resultGrid(data, context = data) {
  const emptyResults = context.kind === 'text' ? 'Nessuna tabella trovata' : 'Nessuna corrispondenza';
  if (!data.items.length) return empty(emptyResults, 'Prova con una ricerca diversa.');
  function turn(page) {
    const url = new URL(location.href);
    url.searchParams.set('id', data.id);
    url.searchParams.set('pagina', page);
    navigate(url.pathname + url.search);
  }
  const pagination = node('nav', {class: 'search-pagination', 'aria-label': 'Pagine dei risultati'},
    node('button', {class: 'button secondary', type: 'button', disabled: data.page === 1,
      onclick: () => turn(data.page - 1)}, 'Precedente'),
    node('span', {'aria-live': 'polite'}, `Pagina ${number.format(data.page)} di ${number.format(data.pages)}`),
    node('button', {class: 'button secondary', type: 'button', disabled: data.page === data.pages,
      onclick: () => turn(data.page + 1)}, 'Successiva'));
  return node('div', {class: 'search-results'}, grid(data.items, context), pagination);
}

async function loadSearch(body, signal, id = params().get('id')) {
  const snapshot = state.snapshot;
  const requested = Number(params().get('pagina'));
  const page = id && Number.isSafeInteger(requested) && requested > 0 ? requested : 1;
  if (!id && body) {
    ({id} = await api('search-results', {body: {snapshot, ...body}, signal}));
    if (signal.aborted) return null;
    const url = new URL(location.href);
    url.searchParams.set('id', id);
    url.searchParams.set('pagina', 1);
    history.replaceState(history.state, '', url);
  }
  if (!id) return null;
  while (!signal.aborted) {
    const data = await api('search-results', {params: {snapshot, id, page}, signal});
    if (data.state === 'ready') return data;
    await new Promise(resolve => {
      const timer = setTimeout(finish, 450);
      signal.addEventListener('abort', finish, {once: true});
      if (signal.aborted) finish();
      function finish() { clearTimeout(timer); signal.removeEventListener('abort', finish); resolve(); }
    });
  }
  return null;
}

function searchError(error, content, signal, restart) {
  if (signal.aborted) return;
  if (error.code === 'stale_snapshot') {
    content.replaceChildren(empty('Il catalogo è cambiato', error.message,
      node('button', {class: 'button secondary', type: 'button', onclick: () => {
        history.replaceState({}, '', '/');
        refresh({stale: true});
      }}, 'Aggiorna il catalogo')));
    return;
  }
  content.replaceChildren(empty(error.code === 'expired_search' ? 'Ripeti la ricerca' : 'Ricerca indisponibile',
    error.message, restart ?
      node('button', {class: 'button secondary', type: 'button', onclick: restart}, 'Ripeti la ricerca') :
      link('Esplora il catalogo', '/', 'arrow', false)));
}

function queryPanel(result) {
  const groups = result.query;
  const projection = viewport(groups, 'query', 'Colonne della query', result.snapshot);
  views.add(projection);
  return node('aside', {class: 'query-panel'}, node('header', {class: 'query-header'}, node('div', {}, node('h2', {}, 'Query di partenza'),
    node('p', {}, `${number.format(result.query_columns)} ${result.query_columns === 1 ? 'colonna' : 'colonne'} · ` +
      `${number.format(groups.length)} ${groups.length === 1 ? 'tabella' : 'tabelle'}`)),
  iconButton('expand', 'Espandi tabella della query', event => expand(groups, 'Colonne della query',
    'Righe di esempio indipendenti per fonte', event.currentTarget, result.snapshot))),
  projection, node('p', {class: 'query-caption'}, 'Righe di esempio indipendenti per fonte.'),
  result.skipped_columns > 0 && node('p', {class: 'query-caption'}, `${number.format(result.skipped_columns)} colonne senza dati escluse.`));
}

function submitText() {
  const text = searchField.value.trim();
  let mode = 'ibrida';
  const q = text.replace(/(?:^|\s+)\/(semantic|lexical)(?=\s|$)/gi, (_, tag) => {
    mode = tag.toLowerCase() === 'semantic' ? 'semantica' : 'lessicale';
    return '';
  }).trim();
  if ((!q && mode !== 'ibrida') || q.length > queryLength) {
    searchField.setCustomValidity(q ? `La ricerca accetta fino a ${queryLength} caratteri.` : 'Scrivi un argomento da cercare.');
    searchField.reportValidity();
    return;
  }
  navigate(homeSearchUrl(q, mode));
}

function searchModePicker(q, selected) {
  return node('div', {class: 'search-modes', role: 'group', 'aria-label': 'Modalità di ricerca'},
    Object.entries(searchModes).map(([key, {label}]) => node('button', {
      class: 'search-mode', type: 'button', 'aria-pressed': String(key === selected),
      onclick: () => {
        if (key === selected) return;
        navigate(homeSearchUrl(q, key), {searchDraft: searchField.value});
        document.querySelector('.search-mode[aria-pressed="true"]')?.focus({preventScroll: true});
      },
    }, label)));
}

function discover(kind, ids) {
  navigate(`/risultati?${new URLSearchParams({semantica: kind, snapshot: state.snapshot, ...ids})}`);
}

async function renderDiscovery(kind, intro, content, signal) {
  const name = kind === 'join' ? 'Colonne per significato' : 'Tabelle simili';
  const query = params();
  const back = () => link('Esplora il catalogo', '/', 'search', false);
  intro.replaceChildren(back(), heading(name, ''));
  if (query.get('snapshot') !== state.snapshot) {
    content.replaceChildren(empty('La sorgente appartiene a un altro snapshot', 'Selezionala di nuovo nel catalogo attivo.',
      link('Torna alla Home', '/', 'arrow', false)));
    return;
  }
  content.replaceChildren(message('Ricerca semantica in corso…'));
  try {
    const data = await loadSearch({kind, table_id: query.get('table_id') ?? undefined,
      column_id: query.get('column_id') ?? undefined}, signal);
    if (!data || signal.aborted) return;
    const {source} = data;
    const label = [title(source.table), source.column && header(source.column)].filter(Boolean).join(' · ');
    intro.replaceChildren(back(), heading(name, `Sorgente · ${label}`, resultMeta(data)));
    content.replaceChildren(resultGrid(data));
  } catch (error) {
    searchError(error, content, signal, () => {
      query.delete('id'); query.delete('pagina');
      navigate(`/risultati?${query}`, {replace: true});
    });
  }
}

async function submitMatches(mode = 'lexical', {column} = {}) {
  const ready = state?.capabilities[mode === 'semantic' ? 'semantic_join' : 'exact'] === 'ready';
  const amount = countSelection();
  if (!amount || amount > maxColumns || busy || !ready) return;
  const version = ++requestVersion;
  matchController = new AbortController();
  busy = true;
  updateSelection();
  showNotice(column ? 'Ricerca delle colonne in corso…' : 'Ricerca delle tabelle per join in corso…');
  const snapshot = state.snapshot;
  try {
    const body = column ? {snapshot, kind: 'exact', column_id: column.column_id} :
      {snapshot, kind: 'matches', mode, selections: [...selections.values()].map(group => ({
        table_id: group.table.table_id,
        ...(group.all ? {all: true, exclude: group.excluded ?? []} : {columns: group.columns.map(column => column.column_id)}),
      }))};
    const data = await api('search-results', {signal: matchController.signal, body});
    if (version !== requestVersion || snapshot !== state.snapshot) return;
    lastResult = data.id;
    saveSession('mentor.lastResult', lastResult);
    submittedSelection = {id: data.id, entries: JSON.stringify([...selections])};
    navigate(`/risultati?id=${encodeURIComponent(lastResult)}&pagina=1`);
  } catch (error) {
    if (version === requestVersion) {
      if (['empty_column', 'stale_snapshot', 'unprofiled', 'selection_limit'].includes(error.code)) reportedError(error);
      else if (error.name !== 'AbortError') showNotice(error.message, 'error', () => submitMatches(mode, {column}));
    }
  }
  finally { if (version === requestVersion) { busy = false; updateSelection(); } }
}

function goGraph(tableId) { navigate(`/grafo?${new URLSearchParams({tabella: tableId})}`); }

function graphSearch() {
  const label = 'Trova una tabella nel grafo';
  const field = node('input', {type: 'search', name: 'q', maxlength: queryLength, 'aria-label': label,
    placeholder: `${label}…`, value: params().get('q') ?? ''});
  return node('form', {class: 'search-form graph-search-form', role: 'search', 'aria-label': label, onsubmit: event => {
    event.preventDefault();
    const q = field.value.trim();
    navigate(q ? `/grafo?${new URLSearchParams({q})}` : '/grafo');
  }}, field, iconButton('search', label, null, {type: 'submit'}));
}

async function renderGraph(content, signal) {
  const tableId = params().get('tabella');
  const q = params().get('q');
  if (state.capabilities.kg !== 'ready') {
    content.replaceChildren(empty('Grafo indisponibile', 'Il grafo della generazione attiva è ' + (caps[state.capabilities.kg] ?? 'indisponibile') + '.',
      node('button', {class: 'button secondary', type: 'button', onclick: () => refresh()}, 'Riprova')));
    return;
  }
  const snapshot = state.snapshot;
  if (q) {
    const results = await api('home', {params: {snapshot, q, kg: false, limit: 8, stats: true}, signal});
    if (signal.aborted) return;
    const comparable = value => value.replaceAll('_', ' ').trim().replace(/\s+/g, ' ').toLowerCase();
    const named = results.items.filter(item => comparable(title(item)) === comparable(q));
    if (named.length === 1 || results.items.length === 1) {
      const match = named[0] ?? results.items[0];
      navigate(`/grafo?${new URLSearchParams({tabella: match.table_id})}`, {replace: true});
    } else content.replaceChildren(graphChooser(results.items, goGraph));
    return;
  }
  const example = tableId || (await api('home', {params: {snapshot, limit: 1, stats: true}, signal})).items[0]?.table_id;
  if (!example) { content.replaceChildren(empty('Il catalogo è vuoto', 'Attiva una generazione che contenga tabelle.')); return; }
  const data = await api('graph', {params: {snapshot, table_id: example, headers: graphHeaders}, signal});
  if (signal.aborted) return;
  const view = graphView({data, includeHeaders: graphHeaders, onFocus: goGraph, onError: reportedError,
    onHeaders: checked => { graphHeaders = checked; render(); },
    onExpand: (table, trigger) => expand([{table}], title(table), dimensions(table), trigger, snapshot)});
  views.add(view);
  content.replaceChildren(view);
}

function clusteringStatus(views, activeSnapshot) {
  const actions = {missing: 'Genera una mappa Cluster per la generazione attiva.',
    incompatible: 'Ricostruisci la mappa per la generazione attiva.',
    unavailable: 'Verifica l’accesso agli artefatti Cluster e riprova.'};
  return node('section', {class: 'semantic-status', 'aria-labelledby': 'clustering-status'},
    node('h2', {id: 'clustering-status'}, 'Copertura del clustering'),
    node('dl', {}, Object.entries({kg: 'Grafo dei metadati', embedding: 'Embedding'}).map(([view, label]) => {
      const {state: availability, coverage} = views[view] ?? {};
      if (!coverage) return node('div', {class: 'status-row'}, node('dt', {}, label), node('dd', {},
        node('strong', {class: 'status-problem'}, caps[availability] ?? 'Indisponibile'),
        activeSnapshot && actions[availability] && node('p', {}, actions[availability])));
      const {seeds, considered, assigned, isolated, missing_vectors: missing, total, catalog_tables: catalog} = coverage;
      const full = coverage.scope === 'full';
      const eligible = considered + missing;
      const share = eligible ? ` (${percent.format(assigned / eligible)})` : '';
      return node('div', {class: 'status-row'}, node('dt', {}, label), node('dd', {},
        node('strong', {class: 'status-ready'}, 'Disponibile'),
        node('p', {}, full ? `Corpus completo · ${number.format(catalog)} tabelle del catalogo`
          : `Campione iniziale · ${number.format(seeds)} su ${number.format(catalog)} tabelle del catalogo`),
        node('p', {}, `${number.format(assigned)} su ${number.format(eligible)} tabelle assegnate${share}`),
        node('span', {}, `${number.format(total)} cluster · ${view === 'kg'
          ? `${full ? '' : `${number.format(considered - seeds)} tabelle aggiunte dal grafo · `}${number.format(isolated)} isolate`
          : `${number.format(missing)} tabelle senza embedding`}`),
        full && view === 'embedding' && coverage.pending_tables !== undefined && node('p', {},
          `${number.format(coverage.pending_tables)} pendenti · ${number.format(coverage.skipped_tables)} escluse`)));
    })));
}

function statusPanel() {
  const refreshButton = node('button', {class: 'button secondary', type: 'button', onclick: () => refresh()}, 'Aggiorna stato');
  if (state?.connectionError) {
    return empty('Connessione all’API indisponibile', state.action, refreshButton);
  }
  if (!state) return message('Verifica dei servizi…');
  const {coverage, progress, counts} = state.embeddings ?? {};
  const phase = progress && ({embedding: 'Generazione in corso', indexing: 'Indicizzazione in corso',
    interrupted: 'Interrotta, ripeti il comando per riprendere', ready: 'Generazione completata'})[progress.phase];
  return node('section', {class: 'status-panel', 'aria-label': 'Capacità della generazione'},
    node('div', {class: 'status-heading'}, node('p', {}, state.snapshot ?
      `${state.snapshot} · ${({full: 'Corpus completo', sample: 'Campione', fixture: 'Fixture'})[state.scope] ?? state.scope}` :
      'Generazione da attivare'), refreshButton),
    node('dl', {}, Object.entries(capabilityLabels).map(([role, label]) => {
      const current = state.capabilities[role];
      const detail = state.capability_details?.[role];
      const value = current === 'ready' ? 'Disponibile' : caps[current] ?? 'Indisponibile';
      return node('div', {class: 'status-row'}, node('dt', {}, label), node('dd', {},
        node('strong', {class: current === 'ready' ? 'status-ready' : 'status-problem'}, value),
        detail?.prerequisite && node('span', {}, detail.prerequisite),
        current !== 'ready' && detail?.action && node('p', {}, detail.action)));
    })),
    coverage && node('div', {class: 'semantic-status'}, node('h2', {}, 'Copertura semantica'),
      node('p', {}, coverageLabel(coverage)),
      counts && node('p', {}, `${number.format(counts.columns)} colonne indicizzate`),
      phase && node('p', {}, `${phase} · ${number.format(progress.saved)} / ${number.format(progress.total)} vettori salvati · ${number.format(progress.indexed ?? 0)} indicizzati · ${number.format(progress.running_batches)} batch attivi`)),
    clusteringStatus(state.clustering ?? {}, state.snapshot));
}

async function render() {
  renderController?.abort();
  renderController = new AbortController();
  const {signal} = renderController;
  for (const view of views) view.dispose?.();
  views.clear();
  selectionBar = null;
  document.title = path() === '/grafo' ? 'Knowledge Graph · Source Discovery' :
    path() === '/risultati' ? 'Risultati · Source Discovery' :
    path() === '/cluster' ? 'Cluster · Source Discovery' :
    path() === '/stato' ? 'Stato · Source Discovery' : 'Source Discovery';
  searchHeader();
  const notice = node('div', {id: 'page-notice'});
  const intro = node('div');
  const content = node('div', {class: 'page-content'});
  if (path() === '/stato') {
    main.replaceChildren(notice, heading('Stato del sistema', 'Disponibilità dei servizi per la generazione attiva.'), statusPanel());
    return;
  }
  if (path() === '/cluster' && state?.snapshot) {
    const snapshot = state.snapshot;
    const view = clusterView(snapshot, {signal, goGraph, tableId: params().get('tabella'),
      expandTable: (table, trigger, mount) =>
        expand([{table}], title(table), dimensions(table), trigger, snapshot, undefined, mount),
      refresh: () => refresh({stale: true})});
    views.add(view);
    main.replaceChildren(notice, view.root);
    return;
  }
  if (state?.snapshot && path() !== '/grafo') {
    selectionBar = node('aside', {class: 'selection-cart', 'aria-label': 'Selezione per la ricerca', hidden: true});
    main.replaceChildren(notice, intro, node('div', {class: 'browse-layout'}, content, selectionBar));
    updateSelection();
  } else main.replaceChildren(notice, content);
  if (!state?.snapshot) {
    const problem = state?.outdated ? 'Aggiornamento dell’API richiesto' :
      state?.connectionError ? 'Connessione all’API indisponibile' : 'Catalogo indisponibile';
    content.append(empty(problem,
      state?.action || 'Avvia Explorer e attiva una generazione.',
      node('button', {class: 'button secondary', type: 'button', onclick: () => refresh()}, 'Riprova')));
    return;
  }
  if (path() === '/risultati') {
    const semantic = params().get('semantica');
    if (semantic === 'similar' || semantic === 'join') {
      await renderDiscovery(semantic, intro, content, signal);
      return;
    }
    const id = resultId();
    if (!id) { content.append(empty('Nessuna ricerca avviata', 'Scegli una o più colonne dalla Home per trovare corrispondenze.',
      link('Esplora il catalogo', '/', 'arrow', false))); return; }
    content.append(message('Preparazione della graduatoria…'));
    let result;
    try {
      result = await loadSearch(null, signal, id);
    } catch (error) {
      searchError(error, content, signal);
      return;
    }
    if (!result || signal.aborted) return;
    if (submittedSelection?.id === id) {
      if (submittedSelection.entries === JSON.stringify([...selections])) {
        selections.clear();
        updateSelection();
      }
      submittedSelection = null;
    }
    const modes = {lexical: 'Lessicale', semantic: 'Semantica', hybrid: 'Ibrida'};
    intro.append(heading(result.kind === 'exact' ? 'Colonne per un join esatto' : 'Tabelle candidate per join',
      result.kind === 'exact' ? (result.tie_breaker === 'idf' ?
        'Valori distinti condivisi, con spareggio per informatività.' : 'Valori distinti condivisi.') :
        modes[result.mode ?? 'lexical'], resultMeta(result)));
    if (result.tie_breaker === 'column_id') intro.append(message('Frequenze indisponibili. Le parità sono ordinate per ID colonna.'));
    if (result.fallback) intro.append(message(`Mostriamo le corrispondenze esatte. ${result.fallback.message}`));
    if (result.unprofiled_columns?.length) {
      const missing = result.unprofiled_columns.map(column => {
        const group = result.query.find(source => source.table.table_id === column.table_id);
        return `${title(group?.table)} · ${header(column)}`;
      });
      intro.append(message(`Colonne senza profilo semantico · ${missing.join(', ')}`));
    }
    content.replaceChildren(node('div', {class: 'results-layout'}, queryPanel(result), resultGrid(result)));
    return;
  }
  if (path() === '/grafo') {
    content.append(heading('Knowledge Graph', 'Esplora i collegamenti osservati tra tabelle, articoli e intestazioni.'), graphSearch());
    const graphBody = node('div', {}, message('Caricamento del grafo…'));
    content.append(graphBody);
    try { await renderGraph(graphBody, signal); }
    catch (error) {
      if (signal.aborted) return;
      graphBody.replaceChildren(empty('Impossibile aprire il grafo', error.message,
        node('button', {class: 'button secondary', type: 'button', onclick: () => navigate('/grafo')}, 'Apri l’esempio')));
      reportedError(error);
    }
    return;
  }
  const q = (params().get('q') || '').trim();
  const selectedMode = homeMode();
  const {label, apiMode} = searchModes[selectedMode];
  const subtitle = q || selectionTip;
  const snapshot = state.snapshot;
  const lookup = snapshot;
  const pageTitle = q ? 'Risultati della ricerca di tabelle' : 'Esplora il catalogo';
  const pageHeading = heading(pageTitle, subtitle);
  intro.append(pageHeading);
  if (q) intro.append(searchModePicker(q, selectedMode));
  content.append(message('Caricamento delle tabelle…'));
  try {
    const data = q ? await loadSearch({kind: 'text', q, mode: apiMode}, signal) : homeCache.get(lookup) || await api('home', {
      params: {snapshot, limit: featuredLimit, stats: true}, signal,
    });
    if (!data || signal.aborted) return;
    if (!q) homeCache.set(lookup, data);
    const meta = q ? resultMeta(data) :
      state.scope !== 'full' &&
      node('span', {class: 'scope'}, state.scope === 'sample' ? 'Campione' : 'Fixture');
    pageHeading.replaceWith(heading(pageTitle, subtitle, meta));
    if (data.fallback) intro.append(message(`Ricerca per significato indisponibile. Mostriamo i risultati lessicali. ${data.fallback.message}`));
    if (q && data.kg && data.kg !== 'ready' && apiMode !== 'semantic') {
      intro.append(message('Grafo indisponibile. Il ramo testuale usa l’ordine BM25.'));
    }
    if (q && apiMode === 'hybrid' && !data.fallback &&
      data.items.some(item => !item.signals?.lexical || !item.signals?.vector)) {
      intro.append(node('p', {class: 'result-meta'}, 'Ogni posizione indica il rango nella lista che ha proposto la tabella.'));
    }
    content.replaceChildren(q ? resultGrid(data, {...data, effective: data.effective_mode}) :
      data.items.length ? grid(data.items) : empty('Catalogo vuoto', 'Attiva una generazione che contenga tabelle.'));
    updateSelection();
  } catch (error) {
    if (signal.aborted) return;
    if (error.code === 'stale_snapshot') { searchError(error, content, signal); return; }
    const headingText = error.code === 'expired_search' ? 'Ripeti la ricerca' :
      q ? `Ricerca ${label.toLowerCase()} indisponibile` : 'Catalogo indisponibile';
    content.replaceChildren(empty(headingText, error.message,
      node('div', {class: 'catalog-actions'},
        node('button', {class: 'button secondary', type: 'button', onclick: () =>
          q ? navigate(homeSearchUrl(q, selectedMode), {replace: true}) : refresh()}, 'Riprova'),
        q && apiMode !== 'catalog' && link('Passa alla ricerca lessicale', homeSearchUrl(q, 'lessicale'), 'search', false),
        q && apiMode === 'catalog' && link('Sfoglia il catalogo', '/', 'grid', false))));
  }
}

let startup = true;
let refreshing = false;
let staleRequested = false;
let knownSnapshot;
async function refresh({stale = false} = {}) {
  if (refreshing) {
    staleRequested ||= stale;
    return;
  }
  refreshing = true;
  try {
    const next = await api('status');
    if (next.api_version !== 2 || !Number.isInteger(next.service_version) || next.service_version < minimumServiceVersion) {
      state = {snapshot: null, capabilities: {}, outdated: true,
        action: 'Avvia il launcher dell’Explorer per aggiornare l’API, poi riprova.'};
      render();
      return;
    }
    const changed = knownSnapshot !== undefined && next.snapshot !== knownSnapshot;
    if (stale || changed) {
      closeDialogs();
      selections.clear(); homeCache.clear(); lastResult = null; cancelMatches();
      (readSession('mentor.resultIds') || []).forEach(id => deleteSession(`mentor.result.${id}`));
      submittedSelection = null;
      deleteSession('mentor.resultIds');
      deleteSession('mentor.selection'); deleteSession('mentor.lastResult');
    } else if (startup) {
      const saved = readSession('mentor.selection');
      if (saved?.snapshot === next.snapshot) {
        saved.items.forEach(([id, group]) => selections.set(id, group));
        cartExpanded = saved.cartExpanded ?? true;
      }
    }
    state = next;
    knownSnapshot = next.snapshot;
    startup = false;
    render();
    if (stale || changed) showNotice('Il catalogo è cambiato. Seleziona di nuovo le colonne sullo snapshot attivo.');
  } catch (error) {
    state = {snapshot: null, capabilities: {}, action: error.message, connectionError: true};
    render();
  } finally {
    refreshing = false;
    if (staleRequested) {
      staleRequested = false;
      refresh({stale: true});
    }
  }
}

window.addEventListener('popstate', () => {
  if (busy) cancelMatches();
  closeDialogs();
  render();
  requestAnimationFrame(() => window.scrollTo(0, history.state?.scroll || 0));
});
searchHeader();
main.append(message('Apertura del catalogo…'));
refresh();
