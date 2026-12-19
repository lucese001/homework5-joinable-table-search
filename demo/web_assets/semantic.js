import {api, header, message, node, number, percent} from './ui.js';

const score = new Intl.NumberFormat('it-IT', {maximumFractionDigits: 3});

export function semanticSignals(item, {
  lexicalLabel = 'Posizione testuale', semanticLabel = 'Posizione semantica',
} = {}) {
  const {lexical, vector} = item.signals;
  const ranks = [Number.isInteger(lexical?.rank) && lexical.rank > 0 ? `${lexicalLabel} ${lexical.rank}` : null,
    Number.isInteger(vector?.rank) && vector.rank > 0 ? `${semanticLabel} ${vector.rank}` : null,
    Number.isFinite(vector?.cosine) ? `Coseno stimato ${score.format(vector.cosine)}` : null].filter(Boolean);
  return node('div', {class: 'semantic-signals'},
    item.column && node('strong', {}, header(item.column)),
    item.profile?.label && (!item.column || item.profile.label !== header(item.column)) && node('p', {}, item.profile.label),
    item.profile?.description && node('p', {}, item.profile.description),
    item.profile?.type && node('small', {}, `Tipo dal profilo: ${item.profile.type}`),
    ranks.length > 0 && node('small', {}, ranks.join(' · ')));
}

export function coverageLabel(coverage) {
  const {profiled_tables: profiled, catalog_tables: total, skipped_tables: skipped, pending_tables: pending} = coverage;
  return `${number.format(profiled)} / ${number.format(total)} tabelle con profilo · ${number.format(skipped)} escluse per copertura · ${number.format(pending)} pendenti`;
}

export function joinEvidence(match, snapshot, onError) {
  function examples(shared, missing) {
    return [
      shared.length > 0 && node('small', {}, 'Condivisi · ' + shared.join(', ')),
      missing.length > 0 && node('small', {}, 'Assenti · ' + missing.join(', ')),
    ].filter(Boolean);
  }
  if (match.shared) return node('div', {class: 'semantic-evidence'}, examples(match.shared, match.missing));
  const evidence = node('div', {class: 'semantic-evidence', 'aria-live': 'polite'});
  const check = node('button', {class: 'text-button', type: 'button', onclick: async () => {
    check.disabled = true;
    try {
      const {overlap, source_distinct: distinct, shared, missing} = await api('matches/evidence', {params: {
        snapshot, source_column_id: match.source.column_id, target_column_id: match.target.column_id, counts: true,
      }});
      evidence.replaceChildren(...(overlap > 0 ? [
        match.overlap == null ? node('small', {}, 'Copertura esatta · ' + percent.format(overlap / distinct)) : null,
        ...examples(shared, missing),
      ].filter(Boolean) : []));
    } catch (error) {
      if (!check.isConnected) return;
      evidence.replaceChildren(message(error.message, 'error'));
      onError(error);
    } finally { check.disabled = false; }
  }}, 'Verifica valori condivisi');
  return node('div', {class: 'semantic-join-actions'}, check, evidence);
}
