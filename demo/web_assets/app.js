import {api, dimensions, empty, header, icon, iconButton, message, node, number, overlay, percent, seconds, title} from './ui.js';
import {tableViewport} from './table.js';
import {graphChooser, graphView} from './graph.js';
import {coverageLabel, semanticJoinActions, semanticSignals} from './semantic.js';
import {clusterView} from './clusters.js';

const main = document.querySelector('#content');
const topbar = document.querySelector('#topbar');
const announcement = document.querySelector('#announcement');
const selections = new Map();
const views = new Set();
const homeCache = new Map();
const caps = {missing: 'mancante', incompatible: 'incompatibile', unavailable: 'temporaneamente indisponibile'};
const capabilityLabels = {browse: 'Catalogo', lexical: 'Ricerca lessicale', exact: 'Ricerca esatta', kg: 'Grafo dei metadati',
  hybrid: 'Ricerca ibrida', semantic_text: 'Ricerca semantica da testo', semantic: 'Ricerca da tabella o colonna'};
const searchModes = {
  ibrida: {label: 'Ibrida', apiMode: 'hybrid'},
  lessicale: {label: 'Lessicale', apiMode: 'catalog'},
  semantica: {label: 'Semantica', apiMode: 'semantic'},
};
const resultLimits = [6, 12, 25];
const defaultLimit = 12;
const queryLength = 500;
const maxColumns = 32;
const selectionTip = 'Tieni premuto Ctrl (Cmd su Mac) per selezionare più colonne.';
let state;
let limit = defaultLimit;
let graphHeaders = false;
let cartExpanded = true;
let busy = false;
let requestVersion = 0;
let renderController;
let matchController;
let lastResult = readSession('mentor.lastResult');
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
function homeSearchUrl(q, mode, size) {
  const query = new URLSearchParams(q ? {q} : {});
  if (q && mode !== 'ibrida') query.set('modo', mode);
  if (size !== defaultLimit) query.set('limite', size);
  return query.size ? `/?${query}` : '/';
}
function resultId() { return params().get('id') || lastResult; }
function currentResult() {
  const result = inMemoryResults.get(resultId()) ?? readSession(`mentor.result.${resultId()}`);
  return result?.snapshot === state?.snapshot ? result : null;
}
const inMemoryResults = new Map();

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
  const semanticReady = state?.capabilities.semantic === 'ready';
  const body = node('div', {id: 'selection-cart-body', class: 'cart-body', hidden: !cartExpanded},
    node('ul', {class: 'cart-list'}, groups),
    amount > maxColumns && message(`La ricerca interattiva accetta fino a ${maxColumns} colonne con dati. Restringi la selezione.`, 'error'),
    amount <= maxColumns && !exactReady && message(state?.capability_details?.exact?.action ||
      'La ricerca esatta è indisponibile per questa generazione.'),
    singleColumn && semanticReady && node('div', {class: 'cart-search-group'}, node('h3', {}, 'Ricerca semantica'),
      node('button', {class: 'button secondary cart-column-action', type: 'button',
        disabled: busy, onclick: () => discover('join', {column_id: singleColumn.column_id})}, 'Trova colonne per significato'),
      node('button', {class: 'button secondary cart-column-action', type: 'button',
        disabled: busy, onclick: () => discover('similar', {column_id: singleColumn.column_id})}, 'Esplora tabelle simili')),
    node('div', {class: 'cart-search-group'}, node('h3', {}, 'Ricerca esatta'),
      singleColumn && node('button', {class: 'button primary cart-column-action', type: 'button',
        disabled: busy || !exactReady, onclick: () => submitMatches(singleColumn)}, 'Trova colonne per un join esatto')),
    node('div', {class: 'cart-actions'}, clear, node('button', {class: `button ${singleColumn ? 'secondary' : 'primary'}`, type: 'button',
      disabled: busy || amount > maxColumns || !exactReady, onclick: () => submitMatches()},
    busy ? 'Ricerca in corso…' : 'Cerca tabelle per corrispondenze')));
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

function viewport(groups, viewportMode, label, snapshot = state.snapshot) {
  return tableViewport({groups, snapshot, mode: viewportMode, label, selection: selected, onColumn: selectColumn,
    onAll: selectAll, onSubmit: submitMatches, onStale: reportedError});
}

function expand(groups, titleText, subtitle, trigger, snapshot = state.snapshot) {
  const grid = tableViewport({groups, snapshot, label: titleText, resizable: true, onStale: reportedError});
  const dialog = overlay(titleText, subtitle, node('div', {class: 'table-overlay-body'}, grid), trigger, 'table-overlay');
  dialog.addEventListener('close', () => grid.dispose());
}

function searchHeader() {
  const graphPage = path() === '/grafo';
  const clustersPage = path() === '/cluster';
  const label = graphPage ? 'Trova una tabella nel grafo' : 'Cerca tabelle';
  searchField = node('input', {type: 'search', name: 'q', maxlength: graphPage ? queryLength : queryLength + ' /semantic'.length,
    autocomplete: 'off', oninput: event => event.currentTarget.setCustomValidity(''),
    value: history.state?.searchDraft ?? params().get('q') ?? '', 'aria-label': label,
    title: graphPage ? null : 'Usa /semantic o /lexical per scegliere la modalità di ricerca.',
    placeholder: label === 'Cerca tabelle' ? 'Cerca tabelle per nome o argomento…' : `${label}…`});
  searchButton = iconButton('search', label, null, {type: 'submit'});
  const form = node('form', {class: 'search-form', role: 'search', onsubmit: event => {
    event.preventDefault();
    submitText(graphPage);
  }}, searchField, searchButton);
  const limits = node('select', {id: 'result-limit', onchange: event => {
    const url = homeSearchUrl((params().get('q') || '').trim(), homeMode(), Number(event.target.value));
    navigate(url, {searchDraft: searchField.value});
    document.getElementById('result-limit')?.focus({preventScroll: true});
  }}, resultLimits.map(size => node('option', {value: size}, String(size))));
  limits.value = limit;
  const brand = link('', '/', null, false);
  brand.className = 'brand';
  brand.setAttribute('aria-label', 'Source Discovery · Home');
  brand.append(node('span', {class: 'brand-mark'}, icon('logo', 22)), node('span', {}, 'Source Discovery'));
  topbar.replaceChildren(node('div', {class: 'topbar-inner'}, brand,
    node('div', {class: 'search-controls', hidden: path() === '/stato'}, form,
      path() === '/' && node('label', {class: 'result-limit', for: limits.id}, 'Risultati', limits)),
    node('nav', {'aria-label': 'Navigazione principale'}, link('Home', '/', 'home', path() === '/'),
      link('Risultati', lastResult ? `/risultati?id=${encodeURIComponent(lastResult)}` : '/risultati', 'results', path() === '/risultati'),
      link('Grafo', '/grafo', 'graph', graphPage), link('Cluster', '/cluster', 'grid', clustersPage))));
}

function heading(name, description, meta) {
  return node('header', {class: 'page-heading'}, node('div', {}, node('h1', {}, name), node('p', {}, description)), meta);
}

function resultMeta(data) {
  const count = data.kind === 'exact' ? (data.total === 1 ? 'colonna trovata' : 'colonne trovate') :
    (data.total === 1 ? 'tabella trovata' : 'tabelle trovate');
  return node('div', {class: 'result-meta', 'aria-live': 'polite'}, icon('clock', 16),
    `${number.format(data.total)} ${count} in ${seconds.format(data.elapsed_ms / 1000)} s` +
    (data.total > data.items.length ? ` · prime ${number.format(data.items.length)}` : ''));
}

function matchDetails(item, result) {
  const reused = new Set(item.matches.map(match => match.target.column_id)).size < item.matches.length;
  const details = node('details', {class: 'match-details'}, node('summary', {}, 'Colonne abbinate', icon('chevron', 15)));
  const lines = item.matches.map(match => {
    const group = result.query.find(source => source.table.table_id === match.source_table_id);
    const examples = node('div', {class: 'match-examples'});
    const check = node('button', {type: 'button', class: 'text-button', onclick: async () => {
      check.disabled = true;
      try {
        const evidence = await api('matches/evidence', {params: {snapshot: result.snapshot,
          source_column_id: match.source.column_id, target_column_id: match.target.column_id}});
        examples.replaceChildren(node('small', {}, `Condivisi: ${evidence.shared.join(', ') || '—'}`),
          node('small', {}, `Assenti: ${evidence.missing.join(', ') || '—'}`));
        check.remove();
      } catch (error) { check.disabled = false; examples.replaceChildren(message(error.message, 'error')); reportedError(error); }
    }}, 'Esempi');
    return node('li', {}, node('small', {}, title(group.table)), node('div', {}, header(match.source), icon('arrow', 13), header(match.target)),
      node('small', {}, `${number.format(match.overlap)} / ${number.format(match.query_distinct)} valori distinti`), check, examples);
  });
  details.append(node('ul', {class: 'match-list'}, lines));
  if (reused) details.append(message('Una colonna candidata contribuisce a più abbinamenti.'));
  if (item.header_hints.length) details.append(node('p', {class: 'muted'}, `Intestazioni uguali: ${item.header_hints.map(header).join(', ')}`));
  return details;
}

function exactDetails(hit, result) {
  return node('footer', {class: 'card-footer exact-evidence'},
    node('div', {class: 'card-score'}, node('strong', {}, number.format(hit.overlap)),
      node('span', {}, `su ${number.format(result.query_distinct)} valori distinti · ${header(hit)}`)),
    node('p', {}, node('strong', {}, 'Condivisi '), hit.shared.join(', ') || '—'),
    node('p', {}, node('strong', {}, 'Assenti '), hit.missing.join(', ') || '—'));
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

function card(item, result, exactHit) {
  const grid = viewport([{table: item}], 'select', title(item));
  const home = path() === '/';
  const similar = state?.capabilities.semantic === 'ready' && result?.kind !== 'join';
  const graph = () => iconButton('graph', `Apri nel grafo · ${title(item)}`, () => goGraph(item.table_id));
  views.add(grid);
  return node('article', {class: 'table-card'}, node('header', {class: 'table-card-header'},
    item.rank && node('span', {class: 'rank', 'aria-label': `Posizione ${item.rank}`}, `#${item.rank}`),
    node('div', {class: 'table-title'}, node('h2', {title: title(item)}, title(item)), node('p', {}, dimensions(item))),
    node('div', {class: 'card-actions'}, home ? null : graph(),
      iconButton('expand', `Espandi tabella · ${title(item)}`, event => expand([{table: item}], title(item), dimensions(item), event.currentTarget)))),
  grid, item.signals ? node('footer', {class: 'card-footer semantic-footer'},
    semanticSignals(item), catalogEvidence(item), result?.kind === 'join' && semanticJoinActions(item, result, reportedError)) :
    exactHit ? exactDetails(exactHit, result) : result ? node('footer', {class: 'card-footer'},
    node('div', {class: 'card-score'}, node('strong', {}, percent.format(item.coverage)),
      node('span', {}, `copertura media · ${item.matches.length}/${result.query_columns} colonne`)),
    matchDetails(item, result)) :
    node('div', {class: 'card-evidence'}, catalogEvidence(item)),
  (home || similar) && node('div', {class: 'semantic-card-action'},
    similar && node('button', {class: 'text-button', type: 'button', onclick: () => discover('similar', {table_id: item.table_id})},
      'Esplora tabelle simili'),
    home && node('div', {class: 'card-destinations'}, graph(),
      iconButton('grid', `Apri nel clustering · ${title(item)}`,
        () => navigate(`/cluster?${new URLSearchParams({tabella: item.table_id})}`)))));
}

function grid(items, result) {
  return node('div', {class: 'card-grid'}, items.map((item, index) => result?.kind === 'exact' ?
    card({...item.table, rank: index + 1}, result, item) : card(item, result)));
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

function submitText(graphPage) {
  const text = searchField.value.trim();
  if (graphPage) {
    navigate(text ? `/grafo?${new URLSearchParams({q: text})}` : '/grafo');
    return;
  }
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
  navigate(homeSearchUrl(q, mode, limit));
}

function searchModePicker(q, selected) {
  return node('div', {class: 'search-modes', role: 'group', 'aria-label': 'Modalità di ricerca'},
    Object.entries(searchModes).map(([key, {label}]) => node('button', {
      class: 'search-mode', type: 'button', 'aria-pressed': String(key === selected),
      onclick: () => {
        if (key === selected) return;
        navigate(homeSearchUrl(q, key, limit), {searchDraft: searchField.value});
        document.querySelector('.search-mode[aria-pressed="true"]')?.focus({preventScroll: true});
      },
    }, label)));
}

function discover(kind, ids) {
  navigate(`/risultati?${new URLSearchParams({semantica: kind, snapshot: state.snapshot, limit, ...ids})}`);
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
    const data = await api(`semantic/${kind}`, {params: query, signal});
    if (signal.aborted) return;
    const {source} = data;
    const label = [title(source.table), source.column && header(source.column)].filter(Boolean).join(' · ');
    intro.replaceChildren(back(), heading(name, `Sorgente · ${label}`,
      node('p', {class: 'result-meta'}, `${number.format(data.items.length)} proposte · ${seconds.format(data.elapsed_ms / 1000)} s`)));
    content.replaceChildren(data.items.length ? grid(data.items, {...data, kind}) :
      empty('Nessuna proposta', 'Scegli una sorgente diversa nel catalogo.'));
  } catch (error) {
    if (signal.aborted) return;
    content.replaceChildren(empty('Ricerca semantica indisponibile', error.message,
      link('Torna alla Home', '/', 'arrow', false)));
    if (error.code === 'stale_snapshot') reportedError(error);
  }
}

async function submitMatches(exactColumn = null) {
  const amount = countSelection();
  if (!amount || amount > maxColumns || busy || state?.capabilities.exact !== 'ready') return;
  const version = ++requestVersion;
  matchController = new AbortController();
  busy = true;
  updateSelection();
  showNotice(exactColumn ? 'Ricerca delle colonne in corso…' : 'Ricerca delle tabelle in corso…');
  const snapshot = state.snapshot;
  try {
    const body = exactColumn ? {snapshot, column_id: exactColumn.column_id, k: limit} :
      {snapshot, limit, selections: [...selections.values()].map(group => ({
        table_id: group.table.table_id,
        ...(group.all ? {all: true, exclude: group.excluded ?? []} : {columns: group.columns.map(column => column.column_id)}),
      }))};
    const data = await api(exactColumn ? 'exact' : 'matches', {signal: matchController.signal, body});
    if (version !== requestVersion || snapshot !== state.snapshot) return;
    const result = {...data, kind: exactColumn ? 'exact' : 'matches'};
    lastResult = crypto.randomUUID();
    const ids = readSession('mentor.resultIds') || [];
    ids.unshift(lastResult);
    while (ids.length > 6) { const old = ids.pop(); deleteSession(`mentor.result.${old}`); inMemoryResults.delete(old); }
    inMemoryResults.set(lastResult, result);
    saveSession('mentor.resultIds', ids);
    saveSession(`mentor.result.${lastResult}`, result);
    saveSession('mentor.lastResult', lastResult);
    selections.clear();
    navigate(`/risultati?id=${encodeURIComponent(lastResult)}`);
  } catch (error) {
    if (version === requestVersion) {
      if (error.code === 'empty_column' || error.code === 'stale_snapshot') reportedError(error);
      else if (error.name !== 'AbortError') showNotice(error.message, 'error', () => submitMatches(exactColumn));
    }
  }
  finally { if (version === requestVersion) { busy = false; updateSelection(); } }
}

function goGraph(tableId) { navigate(`/grafo?${new URLSearchParams({tabella: tableId})}`); }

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
  if (path() === '/') {
    const requested = Number(params().get('limite'));
    limit = resultLimits.includes(requested) ? requested : defaultLimit;
  }
  searchHeader();
  const notice = node('div', {id: 'page-notice'});
  const intro = node('div');
  const content = node('div', {class: 'page-content'});
  if (path() === '/stato') {
    main.replaceChildren(notice, heading('Stato del sistema', 'Disponibilità dei servizi per la generazione attiva.'), statusPanel());
    return;
  }
  if (path() === '/cluster' && state?.snapshot) {
    const view = clusterView(state.snapshot, {signal, goGraph, tableId: params().get('tabella'),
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
    content.append(empty(state?.connectionError ? 'Connessione all’API indisponibile' : 'Catalogo indisponibile',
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
    const result = currentResult();
    if (!result) { content.append(empty('Nessuna ricerca avviata', 'Scegli una o più colonne dalla Home per trovare corrispondenze.',
      link('Esplora il catalogo', '/', 'arrow', false))); return; }
    intro.append(heading(result.kind === 'exact' ? 'Join esatto' : 'Corrispondenze esatte tra tabelle',
      result.kind === 'exact' ? 'Ordinate per numero di valori distinti condivisi.' :
        'Ordinate per copertura media delle colonne selezionate.', resultMeta(result)));
    content.append(node('div', {class: 'results-layout'}, queryPanel(result), result.items.length ? grid(result.items, result) :
        empty('Nessuna corrispondenza', 'Prova a selezionare altre colonne nel catalogo.', link('Torna alla Home', '/', 'arrow', false))));
    return;
  }
  if (path() === '/grafo') {
    content.append(heading('Knowledge Graph', 'Esplora i collegamenti osservati tra tabelle, articoli e intestazioni.'));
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
  const lookup = JSON.stringify([snapshot, limit]);
  const pageTitle = q ? 'Risultati della ricerca' : 'Esplora il catalogo';
  const pageHeading = heading(pageTitle, subtitle);
  intro.append(pageHeading);
  if (q) intro.append(searchModePicker(q, selectedMode));
  content.append(message('Caricamento delle tabelle…'));
  try {
    const data = (!q && homeCache.get(lookup)) || await api('home', {
      params: {snapshot, q, limit, stats: true, kg: false, mode: q ? apiMode : 'catalog'}, signal,
    });
    if (signal.aborted) return;
    if (!q) homeCache.set(lookup, data);
    const meta = q ? (data.total != null ? resultMeta(data) : node('p', {class: 'result-meta', 'aria-live': 'polite'},
      `${number.format(data.items.length)} ${data.items.length === 1 ? 'tabella mostrata' : 'tabelle mostrate'} · ${seconds.format(data.elapsed_ms / 1000)} s`)) :
      state.scope !== 'full' &&
      node('span', {class: 'scope'}, state.scope === 'sample' ? 'Campione' : 'Fixture');
    pageHeading.replaceWith(heading(pageTitle, subtitle, meta));
    if (data.fallback) intro.append(message(`Ricerca per significato indisponibile. Mostriamo i risultati lessicali. ${data.fallback.message}`));
    content.replaceChildren(data.items.length ? grid(data.items) : empty(q ? 'Nessuna tabella trovata' : 'Catalogo vuoto',
      q ? 'Prova un nome, un’intestazione o un argomento diverso.' : 'Attiva una generazione che contenga tabelle.'));
    updateSelection();
  } catch (error) {
    if (signal.aborted) return;
    const headingText = q ? `Ricerca ${label.toLowerCase()} indisponibile` : 'Catalogo indisponibile';
    content.replaceChildren(empty(headingText, error.message,
      node('div', {class: 'catalog-actions'},
        node('button', {class: 'button secondary', type: 'button', onclick: () => refresh()}, 'Riprova'),
        q && apiMode !== 'catalog' && link('Passa alla ricerca lessicale', homeSearchUrl(q, 'lessicale', limit), 'search', false),
        q && apiMode === 'catalog' && link('Sfoglia il catalogo', '/', 'grid', false))));
    if (error.code === 'stale_snapshot') reportedError(error);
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
    if (next.api_version !== 2) throw new Error('Aggiorna l’API con il launcher dell’Explorer.');
    const changed = knownSnapshot !== undefined && next.snapshot !== knownSnapshot;
    if (stale || changed) {
      closeDialogs();
      selections.clear(); homeCache.clear(); lastResult = null; cancelMatches();
      (readSession('mentor.resultIds') || []).forEach(id => deleteSession(`mentor.result.${id}`));
      inMemoryResults.clear();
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
