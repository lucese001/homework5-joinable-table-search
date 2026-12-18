export function node(tag, attrs = {}, ...children) {
  const element = document.createElement(tag);
  for (const [key, value] of Object.entries(attrs)) {
    if (value == null || value === false) continue;
    if (key === 'class') element.className = value;
    else if (key === 'style') {
      for (const [property, setting] of Object.entries(value)) {
        if (property.startsWith('--')) element.style.setProperty(property, setting);
        else element.style[property] = setting;
      }
    }
    else if (key.startsWith('on')) element.addEventListener(key.slice(2), value);
    else element.setAttribute(key, value === true ? '' : value);
  }
  element.append(...children.flat().filter(child => child != null && child !== false));
  return element;
}

const icons = {
  logo: '<rect x="3" y="4" width="13" height="13" rx="2"/><path d="M8 21h11a2 2 0 0 0 2-2V8M3 9h13M8 9v8"/>',
  search: '<circle cx="10.8" cy="10.8" r="6.3"/><path d="m16 16 4 4"/>',
  home: '<path d="m3 10 9-7 9 7M5 9v11h5v-6h4v6h5V9"/>',
  results: '<path d="M9 6h11M9 12h11M9 18h11M4 6h1m-1 6h1m-1 6h1"/>',
  graph: '<path d="m7 11 8-5M7 13l8 5m3-10v8"/><circle cx="5" cy="12" r="2.5"/><circle cx="18" cy="5" r="2.5"/><circle cx="18" cy="19" r="2.5"/>',
  similarTables: '<rect x="3" y="3" width="13" height="13" rx="2"/><path d="M3 8h13M9 8v8m2 3a2 2 0 0 0 2 2h6a2 2 0 0 0 2-2v-6a2 2 0 0 0-2-2"/>',
  expand: '<path d="M8 4H4v4m12-4h4v4M4 16v4h4m12-4v4h-4"/>',
  fullscreen: '<path d="M9 4H5a1 1 0 0 0-1 1v4m11-5h4a1 1 0 0 1 1 1v4M4 15v4a1 1 0 0 0 1 1h4m11-5v4a1 1 0 0 1-1 1h-4M9 15l6-6m-4 0h4v4"/>',
  close: '<path d="m6 6 12 12M18 6 6 18"/>',
  arrow: '<path d="M4 12h15m-6-6 6 6-6 6"/>',
  grid: '<rect x="4" y="4" width="16" height="16" rx="2"/><path d="M4 9h16M9 9v11"/>',
  select: '<path d="M4 9V4h5m6 0h5v5m0 6v5h-5m-6 0H4v-5m4-3 3 3 5-6"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  minus: '<path d="M5 12h14"/>',
  clock: '<circle cx="12" cy="12" r="8"/><path d="M12 8v5l3 2"/>',
  chevron: '<path d="m6 9 6 6 6-6"/>',
  chevronRight: '<path d="m9 6 6 6-6 6"/>',
  trash: '<path d="M4 7h16M9 7V4h6v3m-9 0 1 13h10l1-13M10 10v6m4-6v6"/>',
};

export function icon(name, size = 18) {
  const image = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  for (const [key, value] of Object.entries({viewBox: '0 0 24 24', width: size, height: size,
    fill: 'none', stroke: 'currentColor', 'stroke-width': '1.65', 'stroke-linecap': 'round',
    'stroke-linejoin': 'round', 'aria-hidden': 'true', focusable: 'false'})) image.setAttribute(key, value);
  image.innerHTML = icons[name];
  return image;
}

export const iconButton = (name, label, action, attrs = {}) =>
  node('button', {class: 'icon-button', type: 'button', title: label, 'aria-label': label, onclick: action, ...attrs}, icon(name));
export const number = new Intl.NumberFormat('it-IT');
export const seconds = new Intl.NumberFormat('it-IT', {minimumFractionDigits: 2, maximumFractionDigits: 2});
export const percent = new Intl.NumberFormat('it-IT', {style: 'percent', maximumFractionDigits: 1});
export const title = table => (table?.label || table?.table_id || '').replaceAll('_', ' ');
export const header = column => column.header || `Colonna ${column.column_index + 1}`;
export const dimensions = table => `${number.format(table.data_row_count ?? table.row_count)} righe · ${number.format(table.column_count)} colonne`;

export async function api(endpoint, {params, body, signal} = {}) {
  const query = params ? `?${new URLSearchParams(params)}` : '';
  let response;
  let data;
  try {
    response = await fetch(`/api/${endpoint}${query}`, {signal, ...(body ? {
      method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body),
    } : {})});
    data = await response.json();
  } catch (error) {
    if (error.name === 'AbortError') throw error;
    throw Object.assign(new Error('Connessione all’API Explorer interrotta. Verifica l’avvio e riprova.'), {code: 'connection'});
  }
  if (!response.ok) throw Object.assign(new Error(data.message || 'Operazione interrotta. Riprova.'), {code: data.code});
  return data;
}

export function empty(titleText, message, action) {
  return node('section', {class: 'empty'}, node('div', {class: 'empty-icon'}, icon('grid', 24)),
    node('h2', {}, titleText), node('p', {}, message), action);
}

export function message(text, type = 'notice') {
  return node('p', {class: type, role: type === 'error' ? 'alert' : 'status'}, text);
}

export function overlay(titleText, subtitle, content, trigger, extraClass = '', mount = document.body) {
  const dialog = node('dialog', {class: `overlay ${extraClass}`, 'aria-label': titleText});
  const close = iconButton('close', 'Chiudi', () => dialog.close(), {autofocus: true});
  dialog.append(node('header', {class: 'overlay-header'}, node('div', {}, node('h2', {}, titleText),
    subtitle && node('p', {}, subtitle)), close), content);
  dialog.addEventListener('click', event => { if (event.target === dialog) dialog.close(); });
  dialog.addEventListener('close', () => {
    dialog.remove();
    if (!document.querySelector('dialog.overlay[open]')) document.body.classList.remove('has-overlay');
    trigger?.focus({preventScroll: true});
  });
  mount.append(dialog);
  document.body.classList.add('has-overlay');
  dialog.showModal();
  return dialog;
}
