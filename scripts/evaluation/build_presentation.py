"""Build the editable methodology deck. Requires python-pptx (presentation only)."""

from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.util import Inches, Pt


ROOT = Path(__file__).resolve().parents[2]
OUTPUT = ROOT / "demo" / "valutazione" / "valutazione.pptx"
NAVY = RGBColor.from_string("142738")
TEAL = RGBColor.from_string("007E87")
GRAY = RGBColor.from_string("526574")
WHITE = RGBColor.from_string("FFFFFF")

# Numerical examples are from the supplied mathematical appendix, not new results.
SLIDES = [
    ("Valutare la ricerca di colonne per join", "Matematica e disegno sperimentale · 18 dicembre 2026", [
        "Tre motori: lessicale, semantico puro, ibrido.",
        "Una coppia query–colonna, una rubrica binaria comune.",
        "Stato: setup e metodo definiti; nuova campagna ancora da eseguire."],
     "Fonti: docs/ROADMAP.md, docs/EVALUATION_DESIGN.md e docs/archive/02_allegato_matematico_v2_1.md. Nessun dato di esempio è un risultato della nuova campagna."),
    ("Prima del benchmark: scegliere la granularità", "Numero di cluster e dimensioni effettive", [
        "Embedding: griglia proposta k = 8, 16, 24, 32, 48, 64; figli da 2 a 8.",
        "Campione fisso, valutazione separata e almeno 3 seed; nessuna etichetta di test.",
        "Confrontare silhouette, stabilità ARI, copertura, distribuzioni delle taglie, RAM e tempo.",
        "Ottimo entro griglia e vincoli; mantenere il padre indiviso se i figli non sono ammissibili."],
     "La roadmap specifica i vincoli proposti e il caso KG separato. Non è stato eseguito il nuovo studio; 24 cluster non sono dichiarati ottimali."),
    ("Query scelte dal gruppo", "20 test e 6 pilot disgiunte", [
        "Quote test proposte: geografia 3; persone/enti 3; codici 3; categorie di dominio 3.",
        "Lingue 2; date 2; contesto ambiguo 2; numeriche 2.",
        "Due numeriche: identificativo e misura quantitativa; stessa rubrica, nessun fallimento presunto.",
        "Variare cardinalità, dominio, lingua e qualità header; congelare prima dei giudizi."],
     "Gli ID sono scelti manualmente dal gruppo. Le categorie sono proposte e non strati probabilistici. Gli intervalli non generalizzano a query future."),
    ("430 disponibili, 400 da annotare", "Deduplicare prima di contare", [
        "Uq = unione degli ID validi di tutte le fonti abilitate; richiedere |Uq| ≥ 430.",
        "Ogni motore deve restituire almeno 10 colonne distinte; esclusa l’intera tabella sorgente.",
        "H0 = unione dei top-30 dei tre motori; H1 è esterno a tutta H0.",
        "Cq = H0 ∪ H1; |Cq| = 400. Conservare fonti multiple e ranking originali."],
     "KG, cluster e sottocluster sono fonti ausiliarie. Un rank superiore a 30 in un motore non basta se il candidato è top-30 in un altro. Lo screening non garantisce rilevanza."),
    ("Un giudice automatico, un audit umano", "8000 coppie di test · massimo 500 atti umani", [
        "Unico giudice Sol: predizione binaria fi per ogni coppia del pool.",
        "Sviluppo: 10 few-shot + 40 ulteriori giudizi pilot; audit iniziale fino a 450 atti.",
        "Quattro gruppi globali: top-10 sì/no × predizione positiva/negativa.",
        "Audit cieco casuale senza reinserimento: quote iniziali 125 / 100 / 100 / 125."],
     "Verificare ID API, disponibilità e tariffe prima dell'esecuzione. Seconde letture rientrano nei 500 atti. Quote congelate prima dei giudizi; censire gruppi piccoli e redistribuire secondo regola prestabilita."),
    ("Correggere i totali con HT e PPI", "La correzione stima gli errori del giudice", [
        "Yi ∈ {0,1}: rilevanza umana; fi ∈ {0,1}: predizione congelata.",
        "ρi = mg / Mg per la coppia i nel gruppo g; audit con probabilità positiva.",
        "T̂(a) = ΣC ai fi + ΣS ai (Yi − fi) / ρi",
        "Per il totale dei rilevanti: R̂ = Σg Mg xg / mg."],
     "S è l'audit, C il pool completo, Mg la dimensione del gruppo, mg il campione, xg i positivi umani. I pesi ai selezionano query, top-k o DCG. Il totale si semplifica perché fi è costante entro gruppo; non applicare il tasso medio a ogni query."),
    ("Che cosa garantisce lo stimatore?", "Non distorsione dei totali additivi", [
        "Se Zi indica l’inclusione nell’audit, E[Zi] = ρi.",
        "E[T̂(a)] = Σ ai fi + Σ ai (Yi − fi) E[Zi]/ρi = Σ ai Yi.",
        "Non servono errori LLM indipendenti, omogenei o mediamente nulli.",
        "Recall, F1 e NDCG sono rapporti plug-in: la non distorsione non si trasferisce."],
     "La garanzia è condizionata a query, pool, ranking e predizioni congelati; presume etichette umane finali corrette rispetto alla rubrica. Non attribuisce etichette certe alle coppie non auditate."),
    ("Intervalli esatti a popolazione finita", "Quattro intervalli, un evento simultaneo", [
        "Xg ~ Hypergeom(Mg, Kg, mg); invertire le due code per il totale vero Kg.",
        "Bonferroni: α = 0,05; con 4 gruppi non censiti αg = 0,0125.",
        "P(tutti i Kg nei rispettivi intervalli) ≥ 95%.",
        "Ricavare limiti pesati assegnando i positivi ignoti ai pesi minori o maggiori."],
     "Ogni intervallo base è almeno al 98,75% con quattro gruppi. Gruppi censiti sono esatti. Si includono gli zeri fuori dal dominio per i limiti pesati. Tutte le metriche derivano dallo stesso evento, senza ulteriori IC per query."),
    ("Le quattro metriche comuni", "k = 10 principale · k = 5 secondario", [
        "Precision = Tek / (Qk); pooled Recall = Tek / R.",
        "F1 micro = 2 Tek / (Qk + R).",
        "DCG = Σj Yj / log2(j+1); IDCGq = Σj≤min(Rq,k) 1/log2(j+1).",
        "NDCG macro = media delle DCGq/IDCGq; per Rq = 0 adottare 0."],
     "R è il totale dei rilevanti nel pool comune; Rq quello della query. Precision macro coincide con micro quando tutte hanno k risultati. Recall è micro, NDCG macro. Gestire denominatori nulli e stime raw fuori range come nell'allegato."),
    ("Esempio matematico, non risultato", "8000 coppie ipotetiche · 450 audit", [
        "Mg = (260, 140, 740, 6860); mg = (125, 100, 100, 125).",
        "Positivi umani xg = (110, 10, 80, 0).",
        "LLM: 1000 positivi; totale corretto R̂ = 834,8.",
        "IC simultaneo sul totale: [733, 1184]; zero osservazioni positive non prova assenza."],
     "Esempio illustrativo dell'allegato §3–4. Intervalli base: [212,240], [10,21], [511,653], [0,270]. L'incertezza sui negativi non verificati può restare grande."),
    ("Una conclusione proporzionata all’evidenza", "Confronti appaiati e limiti espliciti", [
        "Report per 3 motori e 4 metriche: LLM-only, stime corrette, IC simultanei.",
        "Conservare raw, giudizi, ranking, snapshot, costi e manifest; dichiarare ogni proiezione.",
        "Pooled recall riguarda il pool: nessuna stima dei rilevanti esterni o di nuove query.",
        "Aggiornare queste slide con risultati reali solo dopo M9; seguire i checkpoint della roadmap."],
     "Le 2 query numeriche documentano casi limite, anche se il modello riesce. Gli IC non misurano il bias umano. Riferimenti scientifici e differenze rispetto ai paper sono nell'allegato; nessun esperimento è dichiarato concluso qui."),
]


def box(slide, x, y, w, h, text, size, color, bold=False):
    shape = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    frame = shape.text_frame
    frame.word_wrap = True
    frame.margin_left = frame.margin_right = Inches(.03)
    for index, line in enumerate(text.split("\n")):
        p = frame.paragraphs[0] if index == 0 else frame.add_paragraph()
        p.text = line
        p.font.name = "Aptos"
        p.font.size = Pt(size)
        p.font.bold = bold
        p.font.color.rgb = color
    return shape


def main():
    deck = Presentation()
    deck.slide_width, deck.slide_height = Inches(13.333), Inches(7.5)
    deck.core_properties.title = "Joinable Table Search — matematica e valutazione"
    deck.core_properties.subject = "Disegno sperimentale, HT/PPI e intervalli simultanei"
    for number, (title, subtitle, bullets, notes) in enumerate(SLIDES, 1):
        slide = deck.slides.add_slide(deck.slide_layouts[6])
        slide.background.fill.solid()
        slide.background.fill.fore_color.rgb = WHITE
        box(slide, .65, .35, 12, .35, "SOURCE DISCOVERY  /  METODO DI VALUTAZIONE", 12, TEAL, True)
        box(slide, .65, .95, 12, .75, title, 30, NAVY, True)
        box(slide, .65, 1.85, 12, .5, subtitle, 20, TEAL)
        for index, bullet in enumerate(bullets):
            box(slide, .7, 2.7 + index * .9, .35, .55, f"{index+1:02}", 15, TEAL, True)
            box(slide, 1.25, 2.65 + index * .9, 11.2, .8, bullet, 21, NAVY)
        box(slide, .65, 7.0, 11.4, .25, "18.12.2026 · Setup e disegno; risultati della nuova campagna non ancora disponibili", 10, GRAY)
        box(slide, 12.1, 7.0, .6, .25, str(number), 10, GRAY)
        slide.notes_slide.notes_text_frame.text = notes
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    deck.save(OUTPUT)
    print(f"{OUTPUT}: {len(deck.slides)} slide modificabili con note")


if __name__ == "__main__":
    main()
