"""Streamlit presentation for the lexical backend."""
from __future__ import annotations

import html
import os
import re

import pandas as pd
import requests
import streamlit as st


class ExplorerError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def request(action, method="GET", **fields):
    url = os.environ.get("MENTOR_EXPLORER_API", "http://127.0.0.1:8511").rstrip("/")
    if "lexical_http" not in st.session_state:
        st.session_state.lexical_http = requests.Session()
    arguments = {"params": fields} if method == "GET" else {"json": fields}
    try:
        response = st.session_state.lexical_http.request(method, f"{url}/{action}", timeout=(2, 45), **arguments)
        body = response.json()
    except (requests.RequestException, ValueError) as error:
        raise ExplorerError("connection", "Backend Explorer non raggiungibile. Verificare che sia avviato.") from error
    if not response.ok:
        raise ExplorerError(body.get("code"), body.get("message", "Operazione interrotta."))
    return body


def open_table(oid, reset=True):
    st.session_state.lexical_table = oid
    if reset:
        st.session_state.pop("lexical_result", None)


def select_column(oid, column):
    open_table(oid)
    st.session_state.lexical_column = column["column_id"]


def column_label(column):
    return f"{column['column_index'] + 1}. {column['header'] or '(senza intestazione)'}"


def display_cards(items):
    names = {"title": "Titolo", "headers": "Intestazione", "context": "Contesto", "source": "Fonte"}
    for item in items:
        oid = item["table_id"]
        with st.container(border=True):
            st.text(item["label"])
            st.caption(f"{item['row_count']} righe · {item['column_count']} colonne")
            for field, snippets in item.get("evidence", {}).items():
                for text in snippets:
                    plain = html.unescape(re.sub(r"</?em>", "", text))
                    st.text(f"{names.get(field, field)} · {plain}")
            if (graph := item.get("kg")) and graph["relations"]:
                with st.expander(f"Grafo · rango lessicale {graph['lexical_rank']} · bonus {graph['bonus']:.3f}"):
                    for relation in graph["relations"]:
                        if relation["type"] == "article_link":
                            description = f"Link da {relation['link_from']} verso {relation['node']}"
                            description += f" · riga {relation['row'] + 1}, colonna {relation['column'] + 1}"
                        elif relation["type"] == "shared_article":
                            description = f"Stesso articolo · {relation['node']}"
                        else:
                            description = f"Intestazione condivisa · {relation['header']}"
                        st.text(f"{description} · tabella {relation['reference_table_id']}")
            st.button("Apri tabella", on_click=open_table, args=(oid,), key=f"home:{oid}")
            if item["columns"]:
                options = {col["column_id"]: col for col in item["columns"]}
                chosen = st.selectbox("Colonna", options, index=None, format_func=lambda key: column_label(options[key]),
                                      key=f"shortcut-column:{oid}")
                if chosen:
                    st.button("Apri colonna", on_click=select_column, args=(oid, options[chosen]),
                              key=f"shortcut-open:{oid}")


def display_table(snapshot, oid, key):
    detail = request("table", snapshot=snapshot, table_id=oid, column_limit=1)["table"]
    st.text(detail["label"])
    st.caption(f"{detail['data_row_count']} righe · {detail['column_count']} colonne")
    positions = st.columns(2)
    row = int(positions[0].number_input("Prima riga", 1, max(1, detail["data_row_count"]), 1, key=key+"-row")) - 1
    column = int(positions[1].number_input("Prima colonna", 1, max(1, detail["column_count"]), 1,
                                          key=key+"-col")) - 1
    viewport = request("viewport", snapshot=snapshot, table_id=oid, row_offset=row, column_offset=column, data_rows="true")
    labels = {col["column_index"]: column_label(col) for col in viewport["columns"]}
    rows = {index: {label: None for label in labels.values()} for index in viewport["row_indexes"]}
    for cell in viewport["cells"]:
        text = cell["text"]
        rows[cell["row_index"]][labels[cell["column_index"]]] = text
    if rows:
        positions = dict(enumerate(rows.values(), start=viewport["row_offset"] + 1))
        st.dataframe(pd.DataFrame.from_dict(positions, orient="index"))
    return detail, viewport["columns"]


def preview_panel(snapshot, source, candidate, source_column):
    target_id = candidate["table_id"]
    with st.expander("Tabella candidata"):
        target, _ = display_table(snapshot, target_id, f"target:{snapshot}:{target_id}")
    key = f"join:{snapshot}:{source_column}:{candidate['column_id']}"
    target_column = candidate["column_index"]
    count = int(st.number_input("Numero di coppie di chiavi", 1, min(16, source["column_count"],
                                                                    target["column_count"]), 1, key=key+"-count"))
    with st.form(key):
        pairs = []
        for i in range(count):
            selectors = st.columns(2)
            left = int(selectors[0].number_input(f"Colonna sorgente per chiave {i+1}", 1, source["column_count"],
                                                source_column + 1 if i == 0 else i + 1))
            right = int(selectors[1].number_input(f"Colonna candidata per chiave {i+1}", 1, target["column_count"],
                                                 target_column + 1 if i == 0 else i + 1))
            pairs.append([left - 1, right - 1])
        fields = st.text_input("Colonne candidate da aggiungere, in ordine (numeri separati da virgola)",
                               value=str(target_column + 1))
        submitted = st.form_submit_button("Conferma e calcola anteprima")
    if submitted:
        try:
            attributes = [int(value.strip()) - 1 for value in fields.split(",")]
        except ValueError:
            st.error("Specificare i numeri delle colonne da aggiungere.")
            return
        result = request("preview", "POST", snapshot=snapshot, source_id=source["table_id"],
                         target_id=target_id, pairs=pairs, attributes=attributes)
        st.text(f"Uguaglianza: {result['normalization']}. Chiavi incomplete senza corrispondenza.")
        level = "Conteggi completi" if result["measurement"] == "complete" else "Osservazioni sul campione"
        st.caption(f"{level} · righe fisiche esaminate: {result['source_rows_scanned']} a sinistra, "
                   f"{result['target_rows_scanned']} a destra")
        if result["source_columns_returned"] < result["source_columns_total"]:
            st.caption(f"L’anteprima mostra {result['source_columns_returned']} colonne sorgente "
                       f"su {result['source_columns_total']}.")
        if result["output_rows"] is not None:
            st.metric("Righe del left join", result["output_rows"])
        labels = {"zero": "Senza match", "single": "Match singolo", "multiple": "Match multiplo",
                  "indeterminate": "Esito indeterminato"}
        names = [f"{'Sorgente' if col['side'] == 'source' else 'Candidata'} {column_label(col)}"
                 for col in result["schema"]]
        for kind, title in labels.items():
            st.text(f"{title} · {result['counts'][kind]}")
            rows = result["examples"][kind]
            if rows:
                values = [[r["source_row"] + 1, None if r["target_row"] is None else r["target_row"] + 1,
                           r["observed_matches"], *r["values"]] for r in rows]
                st.dataframe(pd.DataFrame(values, columns=["Riga sorgente", "Riga candidata", "Match osservati", *names]))


def main():
    st.set_page_config(page_title="Source Discovery", layout="wide")
    st.title("Source Discovery")
    try:
        status = request("status")
        snapshot = status["snapshot"]
        labels = {"browse": "Catalogo", "lexical": "Ricerca lessicale", "exact": "Ricerca esatta",
                  "preview": "Anteprima", "hybrid": "Ricerca ibrida", "semantic": "Ricerca semantica",
                  "kg": "Grafo dei metadati"}
        states = {"ready": "Disponibile", "missing": "Mancante", "incompatible": "Incompatibile",
                  "unavailable": "Temporaneamente indisponibile"}
        with st.expander("Disponibilità", expanded=snapshot is None):
            for role, value in status["capabilities"].items():
                st.text(f"{labels[role]} · {states[value]}")
        if snapshot is None:
            st.warning(status["action"])
            return
        if st.session_state.get("lexical_snapshot") != snapshot:
            if "lexical_snapshot" in st.session_state:
                st.info("Il catalogo è cambiato. Ricaricare e riconfermare la selezione.")
            for key in ("lexical_result", "lexical_table", "lexical_column", "lexical_home_results"):
                st.session_state.pop(key, None)
            st.session_state.lexical_snapshot = snapshot
        st.caption(f"{status['scope']} · {snapshot}")
        with st.form("lexical-home"):
            q = st.text_input("Cerca tabelle", max_chars=500)
            if st.form_submit_button("Cerca"):
                st.session_state.lexical_query = q.strip()
                st.session_state.pop("lexical_home_results", None)
        query = st.session_state.get("lexical_query", "")
        use_graph = st.checkbox("Riordina con il grafo dei metadati", value=True) if query else False
        try:
            capabilities = status["capabilities"]
            cache_key = (snapshot, query, capabilities["lexical"], capabilities.get("kg"), use_graph)
            cached = st.session_state.get("lexical_home_results")
            if not cached or cached[0] != cache_key:
                home = request("home", q=query, snapshot=snapshot, kg=str(use_graph).lower())
                cached = (cache_key, home)
                if home.get("kg") == capabilities.get("kg") or not use_graph:
                    st.session_state.lexical_home_results = cached
            home = cached[1]
            if use_graph and home.get("kg") in ("missing", "incompatible", "unavailable"):
                st.info(f"Grafo dei metadati · {states[home['kg']]}. Risultati in ordine lessicale.")
            if query and not home["items"]:
                st.info("Nessuna tabella trovata. Prova a riformulare la ricerca.")
            display_cards(home["items"])
        except ExplorerError as error:
            if error.code == "stale_snapshot":
                raise
            st.warning(f"Ricerca della home · {error}")
            display_cards(request("home", snapshot=snapshot)["items"])
        oid = st.session_state.get("lexical_table")
        if not oid:
            return
        st.subheader("Tabella")
        source, headers = display_table(snapshot, oid, f"source:{snapshot}:{oid}")
        options = {col["column_id"]: col for col in headers}
        selected = st.session_state.get("lexical_column")
        if selected and selected not in options:
            position = int(selected.rsplit(":", 1)[-1])
            saved = request("table", snapshot=snapshot, table_id=oid, column_offset=position, column_limit=1)
            options.update((col["column_id"], col) for col in saved["columns"] if col["column_id"] == selected)
        order = list(options)
        chosen = st.selectbox("Colonna sorgente", order, index=order.index(selected) if selected in options else None,
                              format_func=lambda col: column_label(options[col]), key=f"source-choice:{snapshot}:{oid}:{selected}")
        if chosen is None:
            return
        if st.button("Trova colonne per un join esatto", disabled=status["capabilities"]["exact"] != "ready"):
            st.session_state.pop("lexical_result", None)
            st.session_state.lexical_result = (chosen, request("exact", "POST", snapshot=snapshot, column_id=chosen))
        saved = st.session_state.get("lexical_result")
        if not saved or saved[0] != chosen:
            return
        result = saved[1]
        if not result["items"]:
            st.info("Nessuna colonna candidata con valori condivisi.")
            return
        hits = {hit["column_id"]: hit for hit in result["items"]}
        winner = st.selectbox("Colonna candidata", list(hits), format_func=lambda value: (
            f"{hits[value]['table_label']} · {hits[value]['header'] or '(senza intestazione)'} "
            f"· {hits[value]['overlap']}/{result['query_distinct']}"))
        candidate = hits[winner]
        st.text("Esempi condivisi · " + ", ".join(candidate["shared"]))
        st.text("Esempi assenti · " + ", ".join(candidate["missing"]))
        preview_panel(snapshot, source, candidate, options[chosen]["column_index"])
    except ExplorerError as error:
        st.error(str(error))
        if error.code == "stale_snapshot":
            st.button("Ricarica")
