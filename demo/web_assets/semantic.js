import {api, header, message, node, number, overlay, title} from './ui.js';

const score = new Intl.NumberFormat('it-IT', {maximumFractionDigits: 3});
const outcomes = {zero: 'Senza match', single: 'Match singolo', multiple: 'Match multiplo',
  indeterminate: 'Esito indeterminato'};

export function semanticSignals(item) {
  const {lexical, vector} = item.signals;
  return node('div', {class: 'semantic-signals'},
    item.column && node('strong', {}, header(item.column)),
    item.profile?.label && (!item.column || item.profile.label !== header(item.column)) && node('p', {}, item.profile.label),
    item.profile?.description && node('p', {}, item.profile.description),
    item.profile?.type && node('small', {}, `Tipo dal profilo: ${item.profile.type}`),
    node('small', {}, [lexical && `Posizione testuale ${lexical.rank}`,
      vector && `Coseno stimato ${score.format(vector.cosine)} · posizione vettoriale ${vector.rank}`].filter(Boolean).join(' · ')));
}

export function coverageLabel(coverage) {
  const {profiled_tables: profiled, catalog_tables: total, skipped_tables: skipped, pending_tables: pending} = coverage;
  return `${number.format(profiled)} / ${number.format(total)} tabelle con profilo · ${number.format(skipped)} escluse per copertura · ${number.format(pending)} pendenti`;
}

export function semanticJoinActions(item, result, onError) {
  const evidence = node('div', {class: 'semantic-evidence', 'aria-live': 'polite'});
  const check = node('button', {class: 'text-button', type: 'button', onclick: async () => {
    check.disabled = true;
    try {
      const {overlap, source_distinct: distinct, shared} = await api('matches/evidence', {params: {
        snapshot: result.snapshot, source_column_id: result.source.column.column_id,
        target_column_id: item.column.column_id, counts: true,
      }});
      evidence.replaceChildren(node('p', {}, `${number.format(overlap)} di ${number.format(distinct)} valori distinti sorgente condivisi`),
        shared.length > 0 && node('small', {}, shared.join(', ')));
    } catch (error) {
      evidence.replaceChildren(message(error.message, 'error'));
      onError(error);
    } finally { check.disabled = false; }
  }}, 'Verifica valori condivisi');
  const preview = node('button', {class: 'button secondary', type: 'button',
    onclick: event => openPreview(item, result, event.currentTarget, onError)}, 'Scegli attributi e conferma');
  return node('div', {class: 'semantic-join-actions'}, node('div', {class: 'catalog-actions'}, check, preview), evidence);
}

function openPreview(item, result, trigger, onError) {
  const {snapshot, source} = result;
  const selected = new Set(item.column_count === 1 ? [item.column.column_index] : []);
  const signal = new AbortController();
  const pageSize = 25;
  let offset = 0;
  const choices = node('div', {class: 'semantic-attributes'});
  const output = node('div', {'aria-live': 'polite'});
  const previous = node('button', {class: 'text-button', type: 'button', onclick: () => load(offset - pageSize)}, 'Colonne precedenti');
  const next = node('button', {class: 'text-button', type: 'button', onclick: () => load(offset + pageSize)}, 'Colonne successive');
  const position = node('span', {'aria-live': 'polite'});
  const confirm = node('button', {class: 'button primary', type: 'submit', disabled: !selected.size}, 'Conferma coppia e calcola anteprima');
  const form = node('form', {onsubmit: submit}, node('fieldset', {},
    node('legend', {}, 'Attributi della tabella candidata da aggiungere'), choices,
    node('div', {class: 'catalog-actions'}, previous, position, next)), confirm);
  const dialog = overlay('Anteprima del left join',
    `${title(source.table)} · ${header(source.column)} → ${title(item)} · ${header(item.column)}`,
    node('div', {class: 'semantic-preview'}, form, output), trigger);
  dialog.addEventListener('close', () => signal.abort());
  load(0);

  async function load(start) {
    previous.disabled = next.disabled = true;
    choices.replaceChildren(message('Caricamento delle colonne…'));
    try {
      const {columns} = await api('table', {signal: signal.signal, params: {
        snapshot, table_id: item.table_id, column_offset: start, column_limit: pageSize,
      }});
      offset = start;
      position.textContent = `${offset + 1}–${offset + columns.length} di ${item.column_count}`;
      choices.replaceChildren(...columns.map(column => {
        const index = column.column_index;
        const input = node('input', {type: 'checkbox', checked: selected.has(index), onchange: event => {
          if (event.target.checked && selected.size === 50) {
            event.target.checked = false;
            output.replaceChildren(message('Puoi includere fino a 50 attributi.', 'error'));
            return;
          }
          if (event.target.checked) selected.add(index);
          else selected.delete(index);
          confirm.disabled = !selected.size;
          output.replaceChildren();
        }});
        return node('label', {}, input, `${index + 1}. ${header(column)}`);
      }));
      previous.disabled = offset === 0;
      next.disabled = offset + pageSize >= item.column_count;
    } catch (error) {
      if (error.name === 'AbortError') return;
      choices.replaceChildren(message(error.message, 'error'),
        node('button', {class: 'text-button', type: 'button', onclick: () => load(start)}, 'Riprova'));
      onError(error);
    }
  }

  async function submit(event) {
    event.preventDefault();
    confirm.disabled = true;
    const fieldset = form.querySelector('fieldset');
    fieldset.disabled = true;
    output.replaceChildren(message('Calcolo dell’anteprima…'));
    try {
      const preview = await api('preview', {signal: signal.signal, body: {
        snapshot, source_id: source.table.table_id, target_id: item.table_id,
        pairs: [[source.column.column_index, item.column.column_index]], attributes: [...selected],
      }});
      output.replaceChildren(renderPreview(preview));
    } catch (error) {
      if (error.name === 'AbortError') return;
      output.replaceChildren(message(error.message, 'error'));
      onError(error);
    } finally { fieldset.disabled = false; confirm.disabled = !selected.size; }
  }
}

function renderPreview(data) {
  const stats = data.measurement === 'complete' ? 'Conteggi completi' : 'Osservazioni sul campione';
  return node('section', {},
    node('h3', {}, stats),
    node('p', {}, `Righe esaminate: ${number.format(data.source_rows_scanned)} di sinistra e ${number.format(data.target_rows_scanned)} di destra. Uguaglianza dopo trim, sensibile alle maiuscole.`),
    data.output_rows !== null && node('p', {}, `Righe del left join: ${number.format(data.output_rows)}`),
    data.source_columns_returned < data.source_columns_total && node('p', {},
      `Colonne sorgente mostrate: ${number.format(data.source_columns_returned)} di ${number.format(data.source_columns_total)}`),
    Object.entries(outcomes).map(([outcome, label]) => {
      const examples = data.examples[outcome];
      const caption = `${label} · ${number.format(data.counts[outcome])}`;
      if (!examples.length) return node('p', {}, caption);
      const columns = ['Riga sorgente', 'Riga candidata', 'Match osservati',
        ...data.schema.map(column => `${column.side === 'source' ? 'Sorgente' : 'Candidata'} · ${header(column)}`)];
      const preview = node('table', {}, node('thead', {}, node('tr', {},
        columns.map(column => node('th', {scope: 'col'}, column)))),
      node('tbody', {}, examples.map(row => node('tr', {}, [
        row.source_row + 1, row.target_row === null ? null : row.target_row + 1, row.observed_matches, ...row.values,
      ].map(value => node('td', {}, value ?? '—'))))));
      return node('details', {}, node('summary', {}, caption), node('div', {class: 'semantic-preview-table'}, preview));
    }));
}
