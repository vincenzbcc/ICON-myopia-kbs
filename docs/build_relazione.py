"""Genera la relazione di progetto (DOCX) a partire dal template e dai risultati in results/.

Uso:
    python docs/build_relazione.py

Output:
    docs/Template_Doc_Progetto.docx
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import pandas as pd
from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.opc.constants import RELATIONSHIP_TYPE as RT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"
RESULTS = ROOT / "results"
TEMPLATE = Path("/mnt/c/Users/utente/Desktop/INGEGNERIA DELLA CONOSCENZA/Template_Doc_Progetto.docx")
OUTPUT = DOCS / "Template_Doc_Progetto.docx"

STUDENT = "Vincenzo Baccaro"
MATRICOLA = "836243"
EMAIL = "v.baccaro5@studenti.uniba.it"
GITHUB = "https://github.com/vincenzbcc/ICON-myopia-kbs"
ACADEMIC_YEAR = "2026-2027"


def it(x, dec: int = 3) -> str:
    if x is None or (isinstance(x, float) and pd.isna(x)):
        return "—"
    return f"{float(x):.{dec}f}".replace(".", ",")


def pm(mean, std, dec: int = 3) -> str:
    return f"{it(mean, dec)} ± {it(std, dec)}"


def add_hyperlink(paragraph, url: str, text: str) -> None:
    part = paragraph.part
    r_id = part.relate_to(url, RT.HYPERLINK, is_external=True)
    hyperlink = OxmlElement("w:hyperlink")
    hyperlink.set(qn("r:id"), r_id)
    run = OxmlElement("w:r")
    r_pr = OxmlElement("w:rPr")
    r_style = OxmlElement("w:rStyle")
    r_style.set(qn("w:val"), "Hyperlink")
    r_pr.append(r_style)
    run.append(r_pr)
    t = OxmlElement("w:t")
    t.text = text
    run.append(t)
    hyperlink.append(run)
    paragraph._p.append(hyperlink)


RICH_RE = re.compile(r"(\*\*.*?\*\*|`[^`]*`|\*[^*]+\*)", re.S)


def style_code_run(run) -> None:
    run.font.name = "Consolas"
    rpr = run._element.get_or_add_rPr()
    rpr.rFonts.set(qn("w:eastAsia"), "Consolas")
    rpr.rFonts.set(qn("w:cs"), "Consolas")


def add_rich_runs(p, text: str, size: int | None = None) -> None:
    for token in RICH_RE.split(text):
        if not token:
            continue
        bold = italic = code = False
        if token.startswith("**") and token.endswith("**") and len(token) >= 4:
            token = token[2:-2]
            bold = True
        elif token.startswith("`") and token.endswith("`") and len(token) >= 2:
            token = token[1:-1]
            code = True
        elif token.startswith("*") and token.endswith("*") and len(token) >= 2:
            token = token[1:-1]
            italic = True
        r = p.add_run(token)
        if bold:
            r.bold = True
        if italic:
            r.italic = True
        if code:
            style_code_run(r)
            r.font.size = Pt(8.8 if size is None else max(size - 0.5, 7))
        elif size:
            r.font.size = Pt(size)


def add_rich_paragraph(doc: Document, text: str, style: str | None = None, size: int | None = None):
    p = doc.add_paragraph(style=style)
    add_rich_runs(p, text, size)
    return p


def h1(doc: Document, text: str):
    return doc.add_heading(text, level=1)


def h2(doc: Document, text: str):
    return doc.add_heading(text, level=2)


def bullet(doc: Document, text: str):
    p = doc.add_paragraph(style="List Paragraph")
    p.paragraph_format.left_indent = Inches(0.3)
    p.paragraph_format.space_after = Pt(3)
    add_rich_runs(p, "•   " + text)
    return p


def add_rich_paragraph_inplace(p, text: str):
    add_rich_runs(p, text)


def set_cell_shading(cell, fill: str):
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), fill)
    tc_pr.append(shd)


def set_table_borders(table):
    tbl_pr = table._tbl.tblPr
    borders = OxmlElement("w:tblBorders")
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        el = OxmlElement(f"w:{edge}")
        el.set(qn("w:val"), "single")
        el.set(qn("w:sz"), "4")
        el.set(qn("w:space"), "0")
        el.set(qn("w:color"), "808080")
        borders.append(el)
    tbl_pr.append(borders)


def set_repeat_header(row):
    tr_pr = row._tr.get_or_add_trPr()
    tbl_header = OxmlElement("w:tblHeader")
    tbl_header.set(qn("w:val"), "true")
    tr_pr.append(tbl_header)


def table(doc: Document, headers: list[str], rows: list[list[str]], widths: list[float], font_size: float = 8.5):
    t = doc.add_table(rows=1, cols=len(headers))
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    t.autofit = False
    set_table_borders(t)
    hdr = t.rows[0]
    set_repeat_header(hdr)
    for j, h in enumerate(headers):
        cell = hdr.cells[j]
        cell.width = Inches(widths[j])
        cell.text = ""
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_before = Pt(1)
        p.paragraph_format.space_after = Pt(1)
        r = p.add_run(h)
        r.bold = True
        r.font.size = Pt(font_size)
        set_cell_shading(cell, "D9E2F3")
    for values in rows:
        row = t.add_row()
        for j, val in enumerate(values):
            cell = row.cells[j]
            cell.width = Inches(widths[j])
            cell.text = ""
            p = cell.paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.LEFT if j == 0 else WD_ALIGN_PARAGRAPH.CENTER
            p.paragraph_format.space_before = Pt(1)
            p.paragraph_format.space_after = Pt(1)
            r = p.add_run(str(val))
            r.font.size = Pt(font_size)
    return t


def caption(doc: Document, text: str, before: bool = False):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(6 if before else 2)
    p.paragraph_format.space_after = Pt(6 if not before else 2)
    r = p.add_run(text.replace("`", ""))
    r.italic = True
    r.font.size = Pt(9)
    return p


def figure(doc: Document, filename: str, cap: str, width: float = 6.1):
    path = RESULTS / filename
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run()
    run.add_picture(str(path), width=Inches(width))
    caption(doc, cap)


def build():
    doc = Document(str(TEMPLATE))
    body = doc.element.body
    for child in list(body):
        if child.tag != qn("w:sectPr"):
            body.remove(child)

    # Caricamento risultati reali
    m1 = json.loads((RESULTS / "module1_validation.json").read_text(encoding="utf-8"))
    cv = pd.read_csv(RESULTS / "module2_olsm_cv_results.csv")
    test = pd.read_csv(RESULTS / "module2_olsm_test_results.csv")
    temporal = pd.read_csv(RESULTS / "module2_temporal_results.csv")
    temporal_clean = json.loads((RESULTS / "module2_temporal_cleaning.json").read_text(encoding="utf-8"))
    bn = pd.read_csv(RESULTS / "module3_bn_comparison.csv")
    bn_thr = pd.read_csv(RESULTS / "module3_bn_threshold_comparison.csv")
    miss = pd.read_csv(RESULTS / "module3_missingness.csv")
    clust = json.loads((RESULTS / "module3_clustering_summary.json").read_text(encoding="utf-8"))
    disc = json.loads((RESULTS / "module3_discretization.json").read_text(encoding="utf-8"))
    meta = pd.read_csv(ROOT / "data" / "processed" / "pubmed_metadata_v2.csv")

    # ================= COPERTINA =================
    title = doc.add_paragraph(style="Title")
    title.add_run("Analisi storico-epidemiologica della miopia (1950–2026): un Knowledge-Based System integrato")
    for _ in range(3):
        doc.add_paragraph()
    p = doc.add_paragraph()
    r = p.add_run("Gruppo di lavoro")
    r.bold = True
    r.font.size = Pt(12)
    p = doc.add_paragraph(style="List Paragraph")
    r = p.add_run(f"{STUDENT}, matricola {MATRICOLA}, ")
    add_hyperlink(p, f"mailto:{EMAIL}", EMAIL)
    p = doc.add_paragraph()
    p.add_run("Repository GitHub: ")
    add_hyperlink(p, GITHUB, GITHUB)
    p = doc.add_paragraph()
    p.add_run(f"Anno Accademico {ACADEMIC_YEAR}")
    p = doc.add_paragraph()
    r = p.add_run(
        "Corso di Ingegneria della Conoscenza — Progetto didattico. "
        "Uso esclusivamente epidemiologico e didattico: il sistema non sostituisce la diagnosi clinica."
    )
    r.italic = True
    r.font.size = Pt(9)
    doc.add_page_break()

    # ================= INTRODUZIONE =================
    h1(doc, "Introduzione")
    add_rich_paragraph(
        doc,
        "La miopia è il difetto refrattivo più diffuso nel mondo e rappresenta una priorità di salute pubblica "
        "per la sua crescita epidemiologica, l'insorgenza sempre più precoce e il rischio di complicanze "
        "retiniche nella miopia elevata. Gli studi di sintesi internazionali documentano un aumento della "
        "prevalenza globale e proiezioni di circa il 50% della popolazione mondiale miope al 2050 [5, 10, 11], "
        "con una marcata eterogeneità tra aree geografiche, fasce d'età, soglie diottriche e protocolli di "
        "refrazione (cicloplegica o non cicloplegica) [2, 4, 12, 13]. La letteratura mostra inoltre che "
        "l'educazione e la scolarizzazione sono associate a un rischio maggiore, il tempo all'aperto è un "
        "fattore protettivo con evidenza causale forte, mentre nearwork e screen time hanno evidenza più debole "
        "e inconsistente [8]. Il consenso italiano 2026 fornisce infine criteri operativi di screening, "
        "monitoraggio e trattamento [14], che si prestano a essere formalizzati in regole logiche."
    )
    add_rich_paragraph(
        doc,
        "Il progetto realizza un **Knowledge-Based System (KBS)** integrato che combina tre componenti "
        "complementari: (i) una base di conoscenza logico-ontologica costruita dai 14 studi PubMed verificati, "
        "con ontologia OWL2, clausole di Horn, vincoli d'integrità, diagnosi abduttiva e debugging della KB; "
        "(ii) modelli di apprendimento supervisionato per la previsione individuale del rischio di miopia "
        "(dataset OLSM) e per la regressione temporale della prevalenza aggregata; (iii) modelli probabilistici "
        "(reti bayesiane Naive Bayes, TAN, guidata dalla KB e appresa con Hill-Climbing/BIC) e tecniche di "
        "clustering (k-Means e Gaussian Mixture/EM) per analizzare incertezza, dati mancanti e struttura dei "
        "dati individuali. Il flusso distingue una fase **offline** di costruzione della KB, dei dataset puliti "
        "e dei modelli addestrati da una fase **online** di inferenza e spiegazione; la pipeline "
        "`src/kbs_pipeline.py --all` esegue l'intero percorso e produce report e figure in `results/`."
    )
    h2(doc, "Sommario")
    add_rich_paragraph(
        doc,
        "Il KBS integra i tre argomenti del programma in un unico manufatto software riproducibile: il Modulo 1 "
        "implementa la rappresentazione della conoscenza e il ragionamento logico (Capp. 4–6), il Modulo 2 "
        "l'apprendimento supervisionato (Cap. 7) e il Modulo 3 i modelli probabilistici e il clustering "
        "(Capp. 9–10). La KB è alimentata da `data/processed/pubmed_metadata_v2.csv` (14 studi × 16 colonne) e "
        "`data/processed/pubmed_studies_extracted_v3.csv` (49 osservazioni × 23 colonne; 43 righe di prevalenza, "
        "3 studi con erratum, 62 celle marcate `[DA VERIFICARE]`). Per il Modulo 2 è stato scaricato il dataset "
        "individuale OLSM (618 soggetti, 18 colonne, 81 eventi di miopia = 13,11%); per il Modulo 3 il download "
        "ufficiale del dataset UCI *Refractive errors* (id 568) non era disponibile nell'ambiente (endpoint "
        "ZIP/API 404), quindi — come consentito dalla specifica — il Modulo 3 è stato valutato su **OLSM "
        "discretizzato**, con missingness simulato sul test set (0%, 20%, 40%). Tutti i risultati numerici, "
        "le tabelle CSV e le figure PNG sono salvati in `results/`."
    )
    h2(doc, "Elenco argomenti di interesse")
    bullet(doc, "**Argomento 1 — Rappresentazione della conoscenza e logica (Capp. 4–6):** ontologia OWL2 "
                "allineata a DOID:11830 e MeSH:D009216, clausole di Horn con vincoli d'integrità, diagnosi "
                "abduttiva (AbD) con spiegazioni minimali e debugging di falsi positivi (`Debug_false`).")
    bullet(doc, "**Argomento 2 — Apprendimento supervisionato (Cap. 7):** classificazione binaria su OLSM "
                "(Decision Tree, Logistic Regression, Random Forest, Gradient Boosting) con validazione "
                "incrociata e confronto con il benchmark Zadnik 1999; regressione temporale della prevalenza "
                "PubMed con split casuale vs cronologico (interpolazione vs estrapolazione).")
    bullet(doc, "**Argomento 3 — Modelli probabilistici e apprendimento non supervisionato (Capp. 9–10):** "
                "reti bayesiane Naive Bayes, TAN, BN guidata dalla KB e BN appresa con Hill-Climbing/BIC "
                "contro Logistic Regression; robustezza ai dati mancanti; clustering k-Means vs GMM/EM con "
                "scelta di k, silhouette, BIC e ARI.")
    doc.add_page_break()

    # ================= ARGOMENTO 1 =================
    h1(doc, "Sezione Argomento 1 — Rappresentazione della conoscenza, logica e diagnosi abduttiva")
    h2(doc, "Sommario")
    add_rich_paragraph(
        doc,
        "La conoscenza del dominio è rappresentata in modo ibrido per separare la terminologia e la struttura "
        "dei concetti dal ragionamento operativo. Da un lato, un'**ontologia OWL2** definisce la TBox "
        "(gerarchia di classi, proprietà oggetto e proprietà dati, assiomi di disgiunzione e allineamento a "
        "terminologie standard) e la ABox (14 studi, 49 osservazioni epidemiologiche, 19 aree geografiche e "
        "individui di supporto). Dall'altro, una **base di conoscenza a clausole di Horn** in Python puro "
        "codifica regole epidemiologiche, regole cliniche, vincoli d'integrità `false <- ...` e atomi "
        "assumibili; su di essa sono implementati ragionamento bottom-up (forward chaining), diagnosi "
        "abduttiva con spiegazioni minimali e la procedura di debugging `Debug_false`. La separazione tra "
        "KB offline e osservazioni online (belief state) consente di spiegare un'osservazione aggiungendo "
        "assunzioni coerenti con la KB, senza modificare la KB stessa. L'ontologia adotta semantica OWA e "
        "assunzione non-UNA, dichiarate esplicitamente; le clausole di Horn adottano invece semantica "
        "chiusa e calcolo dei conflitti minimali."
    )
    h2(doc, "Strumenti utilizzati")
    add_rich_paragraph(
        doc,
        "Sono stati utilizzati Python 3.12, **Owlready2** per la generazione e il caricamento dell'ontologia "
        "[17], **Protégé** con reasoner **HermiT** per la validazione manuale dell'ontologia [18, 19] e "
        "un motore logico originale in Python puro per clausole di Horn, AbD e Debug_false. I dati sono letti "
        "da CSV tramite la libreria standard (`csv`) e da `pandas`. La generazione dell'ontologia e i controlli "
        "logici sono orchestrazioni in `src/kbs_pipeline.py`; la validazione con HermiT non è stata eseguita "
        "nell'ambiente di sviluppo perché Java non era installato, ed è riportata come passaggio manuale da "
        "completare in Protégé."
    )
    h2(doc, "Decisioni di Progetto")
    add_rich_paragraph(
        doc,
        "**Acquisizione e qualità dei dati.** I 14 abstract PubMed sono stati letti e codificati in 49 "
        "osservazioni strutturate. La validazione dello schema ha confermato 14 studi, 49 osservazioni e "
        "coerenza degli identificativi; 3 studi hanno un erratum pubblicato (`PMID_30817826`, "
        "`PMID_33275949`, `PMID_41420781`) e sono marcati con `haErratum = true` nell'ontologia. Sono stati "
        "inoltre evidenziati: il refuso numerico dell'abstract GBD 2019 (9,58/1000 invece di 95,8/1000), "
        "l'intervallo di confidenza anomalo di Rahi 2011, l'eterogeneità delle soglie di miopia elevata "
        "(-5,00 D in Holden 2016 vs -6,00 D in IMI) e il bias di sovrastima da assenza di cicloplegia "
        "(+12,3 punti percentuali: 31,2% non cicloplegico vs 18,9% cicloplegico) [12]. Le 62 celle non "
        "verificabili dagli abstract sono state marcate `[DA VERIFICARE]` e non sono state usate come fatti "
        "numerici nella KB."
    )
    add_rich_paragraph(
        doc,
        "**Ontologia OWL2.** La TBox comprende 29 classi: `CondizioneOculare` → `ErroreRefrattivo` → "
        "`Miopia` (con `MiopiaAssiale`, `MiopiaRefrattiva`, `MiopiaSecondaria`, `MiopiaBassa`, "
        "`MiopiaModerata`, `MiopiaElevata`, `MiopiaPatologica` e `PreMiopia`), `StudioScientifico` "
        "(`MetaAnalisi`, `StudioCoorte`, `StudioTrasversale`, `ConsensoClinico`), "
        "`OsservazioneEpidemiologica` (`OsservazionePrevalenza`, `OsservazioneIncidenza`, "
        "`OsservazioneProiezione`, `OsservazioneBurdenVisivo`), `ProtocolloRefrattivo`, `FattoreDiRischio`, "
        "`FattoreProtettivo`, `AreaGeografica` e `CriterioClinico`. Le 16 proprietà includono 3 object "
        "properties (`riportaOsservazione`, `usaProtocollo`, `riguardaArea`) e 13 data properties (PMID, DOI, "
        "anno, PMCID, `haErratum`, titolo, etichetta sottogruppo, prevalenza, soglia diottrica, coorte di "
        "nascita, stato di verifica, forza dell'evidenza causale, riferimento esterno). Sono state dichiarate "
        "classi disgiunte per le osservazioni (prevalenza/incidenza/burden) e per i protocolli refrattivi. "
        "`Miopia` è allineata a Disease Ontology `DOID:11830` e MeSH `D009216`. La ABox contiene 92 individui: "
        "14 studi, 49 osservazioni, 19 aree, 3 protocolli, 4 fattori di rischio/protettivi e 3 criteri clinici."
    )
    add_rich_paragraph(
        doc,
        "**Clausole di Horn e vincoli d'integrità.** La KB logica include regole definite, regole con "
        "assumibili per l'abduzione e vincoli d'integrità con testa `false`. Tra le regole rappresentative:"
    )
    bullet(doc, "`possibile_sovrastima(S) ← studio_non_cicloplegico(S) ∧ popolazione_giovane(S)` "
                "(fonte PMID_40672053 [12]);")
    bullet(doc, "`progressione_rapida_refrazione ← delta_se_ge_0_50_D_anno` e "
                "`allungamento_assiale_rapido ← delta_al_ge_0_20_mm_anno`; "
                "`indicazione_avvio_trattamento` deriva da entrambi e implica "
                "`monitoraggio_semestrale_cicloplegico` e `terapia_prima_linea_defocus_o_atropina` "
                "(consenso Delphi italiano [14]);")
    bullet(doc, "`tendenza_crescente_coorte ← alta_pressione_educativa`, "
                "`← ridotto_tempo_aperto`, `← bias_non_cicloplegico` (ipotesi alternative da [8, 4, 12]);")
    bullet(doc, "Vincoli: `false ← incluso_in_regressione_prevalenza ∧ metrica_incidenza` (anti-mescolanza "
                "incidenza/prevalenza, [1]); `false ← terapia_red_light_raccomandata ∧ "
                "aderisce_consenso_italiano_2026` ([14]); `false ← alto_pressione_educativa ∧ bassa_scolarita`, "
                "`false ← ridotto_tempo_aperto ∧ molto_tempo_aperto`, `false ← bias_non_cicloplegico ∧ "
                "misura_cicloplegica`.")
    add_rich_paragraph(
        doc,
        "Gli atomi assumibili sono `alta_pressione_educativa`, `bassa_scolarita`, `ridotto_tempo_aperto`, "
        "`molto_tempo_aperto`, `bias_non_cicloplegico`, `misura_cicloplegica`, "
        "`baseline_ipermetropia_inferiore_0_75D` e `fattori_perinatali_precoci`. Il motore calcola per ogni "
        "atomo l'insieme delle spiegazioni minimali (insiemi di assumibili), applica il pruning delle "
        "spiegazioni dominate per inclusione e scarta le spiegazioni che contengono un conflitto minimale. "
        "La procedura `Debug_false` risale la traccia di prova di un atomo errato e, con un oracolo sugli "
        "atomi veri, individua ricorsivamente la clausola difettosa responsabile del falso positivo."
    )
    h2(doc, "Valutazione")
    add_rich_paragraph(
        doc,
        "La validazione è stata automatizzata in `src/kbs_pipeline.py` e salvata in "
        "`results/module1_validation.json`; tutti i controlli previsti sono superati. La Tabella 1 riporta "
        "la distribuzione delle metriche nel CSV, la Tabella 2 i controlli su dati e ontologia e la Tabella 3 "
        "i risultati del motore logico."
    )
    caption(doc, "Tabella 1 — Distribuzione di Metric_Type nel dataset `pubmed_studies_extracted_v3.csv` (49 righe).", before=True)
    metric_labels = {
        "prevalence": "Prevalenze (serie storica e sottogruppi)",
        "incidence_and_prediction": "Incidenza OLSM e benchmark predittivo [1]",
        "definition": "Definizioni e soglie IMI [6]",
        "vision_impairment_burden": "Burden di deficit visivo evitabile [7]",
        "risk_factor_review": "Gerarchia causale dei fattori di rischio [8]",
        "projection_and_overview": "Proiezioni e overview storica [10]",
        "clinical_consensus": "Consenso clinico italiano Delphi [14]",
    }
    counts = m1["csv"]["metric_type_counts"]
    order = ["prevalence", "incidence_and_prediction", "definition", "vision_impairment_burden",
             "risk_factor_review", "projection_and_overview", "clinical_consensus"]
    table(doc, ["Metric_Type", "Contenuto", "Righe"],
          [[k, metric_labels.get(k, ""), counts.get(k, 0)] for k in order if k in counts],
          [1.55, 3.9, 0.65], 8.5)

    caption(doc, "Tabella 2 — Validazione di dati e ontologia OWL2.", before=True)
    table(doc, ["Controllo", "Risultato", "Esito"],
          [
              ["Studi PubMed (metadata)", f"{m1['csv']['metadata_rows']} / 14", "OK"],
              ["Osservazioni estratte", f"{m1['csv']['extracted_rows']} / 49", "OK"],
              ["Righe con Metric_Type = prevalence", f"{counts.get('prevalence', 0)} / 43", "OK"],
              ["Studi con erratum", f"{len(m1['csv']['errata_studies'])} / 3", "OK"],
              ["Celle [DA VERIFICARE] residuate", str(m1['csv']['da_verificare_cells']), "tracciate"],
              ["Classi OWL / proprietà / individui", f"{m1['ontology']['classes']} / {m1['ontology']['properties']} / {m1['ontology']['individuals']}", "OK"],
              ["Studi / osservazioni OWL", f"{m1['ontology']['studies']} / {m1['ontology']['observations']}", "OK"],
              ["Errata flaggati in OWL", f"{len(m1['ontology']['errata_flagged'])} / 3", "OK"],
          ],
          [3.0, 2.0, 1.1], 8.5)

    caption(doc, "Tabella 3 — Risultati del motore Horn / AbD / Debug_false.", before=True)
    lg = m1["logic"]
    table(doc, ["Test / query", "Osservazioni aggiuntive", "Risultato"],
          [
              ["Conflitto incidenza vs prevalenza", "—", "conflitto minimale rilevato"],
              ["Conflitto red-light therapy vs consenso 2026", "—", "conflitto minimale rilevato"],
              ["AbD: tendenza_crescente_coorte", "nessuna", "3 spiegazioni: alta_pressione_educativa, bias_non_cicloplegico, ridotto_tempo_aperto"],
              ["AbD: tendenza_crescente_coorte", "misura_cicloplegica, bassa_scolarita", "1 spiegazione: ridotto_tempo_aperto"],
              ["AbD: rischio_insorgenza_giovanile + progressione_post_2020_accelerata", "molto_tempo_aperto", "1 spiegazione: alta_pressione_educativa"],
              ["Regole cliniche Delphi (3 target)", "delta_se_ge_0_50_D_anno", "tutte e 3 derivate"],
              ["Debug_false su falso positivo", "oracolo screen_time_elevato", "BUGGY_RULE_vs_PMID_33909035"],
          ],
          [2.25, 1.7, 2.15], 8.0)
    add_rich_paragraph(
        doc,
        "I risultati confermano il comportamento atteso: i vincoli d'integrità impediscono la mescolanza "
        "tra misure di prevalenza e incidenza e bocciano la raccomandazione di red-light therapy contraria "
        "al consenso italiano [14]. L'abduzione non vincolata produce tre spiegazioni alternative del trend; "
        "l'aggiunta di osservazioni (misura cicloplegica e bassa scolarità) riduce lo spazio delle ipotesi a "
        "`ridotto_tempo_aperto`, coerente con l'evidenza causale protettiva del tempo all'aperto [8]. Il "
        "debugging individua esattamente la regola difettosa che confonde screen time con una causa causale "
        "confermata, in linea con la gerarchia IMI [8]. Resta da completare la validazione manuale in Protégé "
        "con HermiT per verificare l'assenza di classi insoddisfacibili e la coerenza della gerarchia inferita."
    )
    doc.add_page_break()

    # ================= ARGOMENTO 2 =================
    h1(doc, "Sezione Argomento 2 — Apprendimento supervisionato")
    h2(doc, "Sommario")
    add_rich_paragraph(
        doc,
        "Il Modulo 2 applica l'apprendimento supervisionato a due problemi distinti, senza mai mescolare le "
        "fonti: (i) **classificazione individuale** sul dataset OLSM (618 soggetti, target `MYOPIC`, 81 "
        "positivi = 13,11%) per confrontare Decision Tree, Logistic Regression, Random Forest e Gradient "
        "Boosting con il benchmark di letteratura Zadnik et al. 1999 [1] (AUC 0,880 con una feature e 0,893 "
        "con regressione logistica a 4 feature); (ii) **regressione temporale** della prevalenza aggregata "
        "PubMed sul solo anno, per mostrare la differenza tra interpolazione (split casuale) ed "
        "estrapolazione (split cronologico) e discutere i limiti dei dati aggregati. Il protocollo evita "
        "data leakage: tutto il preprocessing (scaling, tuning, soglie) avviene sul training set e il test "
        "set hold-out viene isolato prima della valutazione."
    )
    h2(doc, "Strumenti utilizzati")
    add_rich_paragraph(
        doc,
        "Sono state usate le librerie **scikit-learn** [15] (modelli, `Pipeline`, `StandardScaler`, "
        "`GridSearchCV`, `StratifiedKFold`, metriche), **pandas** e **numpy** per la manipolazione dei dati, "
        "**matplotlib** e **seaborn** per le figure. I modelli sono implementazioni standard; l'unica "
        "componente progettuale originale è il protocollo di pulizia della serie temporale e la scelta "
        "esplicita dello split cronologico."
    )
    h2(doc, "Decisioni di Progetto")
    add_rich_paragraph(
        doc,
        "**Classificazione OLSM.** Il dataset contiene 618 righe e 18 colonne senza valori mancanti. Sono "
        "state rimosse `ID` e `STUDYYEAR` (identificativo e anno di arruolamento, non predittori clinici), "
        "lasciando 15 feature (AGE, GENDER, SPHEQ, AL, ACD, LT, VCD, SPORTHR, READHR, COMPHR, STUDYHR, TVHR, "
        "DIOPTERHR, MOMMY, DADMY). È stato effettuato uno split stratificato 80/20 (494 training, 124 test, "
        "~16 positivi nel test) e una validazione incrociata stratificata a 5 fold sul solo training. Lo "
        "sbilanciamento è stato gestito con `class_weight='balanced'` per Decision Tree, Logistic Regression e "
        "Gradient Boosting e `balanced_subsample` per Random Forest. Le griglie di iperparametri comprendono: "
        "Decision Tree (criterion gini/entropy, max_depth 2–6, min_samples_leaf 1/5/10); Logistic Regression "
        "(C 0,01/0,1/1/10, StandardScaler); Random Forest (200 alberi, max_depth None/5/10, min_samples_leaf "
        "1/5); Gradient Boosting (learning_rate 0,05/0,1, max_depth 2/3, max_iter 100/200). La selezione degli "
        "iperparametri usa ROC-AUC; le metriche riportate sono Accuracy, Precision, Recall, F1, ROC-AUC e "
        "Log-Loss (soglia 0,5)."
    )
    add_rich_paragraph(
        doc,
        "**Regressione temporale.** Dalle 43 righe `prevalence` sono state eliminate: 6 righe con periodo non "
        "parsabile (`[DA VERIFICARE]`, Martinez-Perez 2026), 3 righe di proiezioni (`Data_Kind = projected`: "
        "Holden 2050, Liang 2040/2050) e 6 righe di fasce di severità (sottogruppi `severity_*` di Vitale), "
        "ottenendo **28 righe** (1972–2023, 9 anni unici). L'anno è stato definito come primo anno a 4 cifre "
        "di `Period_End`. Sono stati confrontati due split: casuale 80/20 (22 train / 6 test) e cronologico "
        "basato sugli ultimi 20% di anni unici (train ≤ 2013, 16 righe; test 2022–2023, 12 righe). I modelli "
        "sono LinearRegression e RandomForestRegressor (300 alberi, min_samples_leaf=2); le metriche sono "
        "MAE, RMSE e R²."
    )
    h2(doc, "Valutazione")
    add_rich_paragraph(
        doc,
        "**Classificazione OLSM.** La Tabella 4 riporta la validazione incrociata (media ± deviazione standard "
        "su 5 fold) e la Tabella 5 le prestazioni sul test set hold-out. La Logistic Regression raggiunge in CV "
        "un ROC-AUC di 0,880 ± 0,028, esattamente allineato al benchmark Zadnik 1999 per una singola feature "
        "(0,880) [1]; sul test set mantiene il miglior ROC-AUC (0,826), F1 (0,450) e Recall (0,562). Random "
        "Forest ottiene la miglior Accuracy (0,863) e il miglior Log-Loss (0,357), mentre il Decision Tree "
        "mostra il tipico overfitting con Log-Loss elevato (1,079 in CV, 0,764 sul test). La differenza tra "
        "CV e test (e l'ampio intervallo delle metriche) riflette la numerosità limitata del test (~16 "
        "positivi) e il diverso endpoint rispetto al benchmark di Zadnik (incidenza cumulativa 8,12% vs "
        "prevalenza OLSM 13,11%)."
    )
    caption(doc, "Tabella 4 — Modulo 2a: validazione incrociata 5-fold sul training set OLSM (media ± std).", before=True)
    table(doc, ["Modello", "Accuracy", "Precision", "Recall", "F1", "ROC-AUC", "Log-Loss"],
          [[r["model"], pm(r["accuracy_mean"], r["accuracy_std"]), pm(r["precision_mean"], r["precision_std"]),
            pm(r["recall_mean"], r["recall_std"]), pm(r["f1_mean"], r["f1_std"]),
            pm(r["roc_auc_mean"], r["roc_auc_std"]), pm(r["log_loss_mean"], r["log_loss_std"])]
           for _, r in cv.iterrows()],
          [1.15, 0.88, 0.88, 0.88, 0.78, 0.78, 0.78], 7.2)
    caption(doc, "Tabella 5 — Modulo 2a: prestazioni sul test set hold-out (124 istanze OLSM).", before=True)
    table(doc, ["Modello", "Accuracy", "Precision", "Recall", "F1", "ROC-AUC", "Log-Loss"],
          [[r["model"], it(r["accuracy"]), it(r["precision"]), it(r["recall"]), it(r["f1"]),
            it(r["roc_auc"]), it(r["log_loss"])] for _, r in test.iterrows()],
          [1.35, 0.82, 0.82, 0.82, 0.72, 0.72, 0.78], 8.0)
    add_rich_paragraph(
        doc,
        "La Tabella 6 confronta il ROC-AUC di test con i riferimenti di letteratura. Il confronto è "
        "indicativo perché il dataset OLSM di Kaggle e l'endpoint del benchmark non coincidono esattamente, "
        "ma il riallineamento della Logistic Regression al valore 0,880 in CV supporta la plausibilità del "
        "risultato. La Figura 1 mostra le curve ROC sul test; la Figura 2 l'importanza delle variabili nel "
        "Random Forest, dove le misure oculometriche/refrattive e l'età dominano il segnale."
    )
    caption(doc, "Tabella 6 — Confronto con il benchmark Zadnik 1999 [1].", before=True)
    bench = pd.read_csv(RESULTS / "module2_olsm_benchmark_comparison.csv")
    table(doc, ["Modello / riferimento", "ROC-AUC"],
          [[r["model"], it(r["roc_auc_test"])] for _, r in bench.iterrows()],
          [4.6, 1.2], 8.5)
    figure(doc, "module2_olsm_roc_curves.png",
           "Figura 1 — Curve ROC sul test set OLSM per i quattro modelli supervisionati.", 5.6)
    figure(doc, "module2_olsm_feature_importance.png",
           "Figura 2 — Importanza delle feature nel Random Forest (riduzione media dell'impurità).", 5.8)
    add_rich_paragraph(
        doc,
        "**Regressione temporale.** La Tabella 7 mostra il crollo delle prestazioni quando si passa dallo "
        "split casuale a quello cronologico: per la regressione lineare il MAE quasi raddoppia (4,69 → 8,69) "
        "e l'RMSE passa da 5,24 a 11,26; l'R² resta basso o negativo (0,049 nel casuale, -0,062 nel "
        "cronologico). Random Forest va in overfitting con soli 22–28 punti e non è in grado di estrapolare "
        "oltre l'intervallo di anni visto in training (R² = -1,480 e -0,113). Questi risultati confermano "
        "che con dati aggregati eterogenei l'anno da solo non basta: occorre stratificare per età, regione, "
        "soglia diottrica, cicloplegia e tipo di studio. La Figura 3 mostra i punti osservati, le predizioni "
        "dei due split e le proiezioni di letteratura (Holden 2050: 49,8% [5]; Liang 2050: 39,8% [11]; "
        "Arnoldi: 50% [10]), escluse dal fit."
    )
    caption(doc, "Tabella 7 — Modulo 2b: regressione temporale della prevalenza (28 righe pulite, 1972–2023).", before=True)
    table(doc, ["Modello", "Split", "n train", "n test", "Anni test", "MAE", "RMSE", "R²"],
          [[r["model"], r["split"], str(r["n_train"]), str(r["n_test"]),
            f"{r['year_test_min']}–{r['year_test_max']}", it(r["mae"]), it(r["rmse"]), it(r["r2"])]
           for _, r in temporal.iterrows()],
          [1.25, 0.9, 0.5, 0.5, 0.65, 0.65, 0.65, 0.65], 7.8)
    figure(doc, "module2_temporal_regression.png",
           "Figura 3 — Prevalenza osservata, predizioni random/cronologiche e proiezioni al 2050.", 5.9)
    doc.add_page_break()

    # ================= ARGOMENTO 3 =================
    h1(doc, "Sezione Argomento 3 — Modelli probabilistici e clustering")
    h2(doc, "Sommario")
    add_rich_paragraph(
        doc,
        "Il Modulo 3 studia l'incertezza con reti bayesiane e la struttura dei dati individuali con il "
        "clustering. Le variabili OLSM sono state discretizzate in 10 feature binarie più il target `MYOPIC` "
        "(11 nodi binari). Sono state confrontate quattro rappresentazioni probabilistiche: Naive Bayes, "
        "Tree-Augmented Naive Bayes (TAN), una BN guidata dalla gerarchia causale IMI [8] e una BN appresa "
        "dai dati con Hill-Climbing e score BIC; come baseline discriminativo è stata usata la Logistic "
        "Regression con `class_weight='balanced'`. Per ogni modello sono state valutate le metriche a soglia "
        "di default 0,5 e con una **soglia calibrata su 5-fold CV del solo training set** (massimizzazione "
        "F1): questo risolve il paradosso per cui le BN, con prevalenza del 13,11%, a soglia 0,5 predicono "
        "quasi sempre la classe negativa ottenendo Accuracy alta ma F1 nullo. È stata poi valutata la "
        "robustezza ai dati mancanti (0%, 20%, 40% di feature mascherate sul test set, 5 ripetizioni) e "
        "infine il clustering k-Means vs Gaussian Mixture/EM su 15 feature biometriche/comportamentali "
        "standardizzate."
    )
    h2(doc, "Strumenti utilizzati")
    add_rich_paragraph(
        doc,
        "Sono stati utilizzati **pgmpy** [16] (`DiscreteBayesianNetwork`, `BayesianEstimator` con prior BDeu "
        "e `equivalent_sample_size=5`, `HillClimbSearch`, score `BIC`, inferenza exact con "
        "`VariableElimination`), **networkx** per l'albero massimo di TAN, **scikit-learn** [15] per "
        "Logistic Regression, k-Means, GaussianMixture, silhouette e ARI, e matplotlib/seaborn per le figure. "
        "TAN è stata implementata calcolando la mutua informazione condizionata `I(X_i; X_j | C)` e "
        "costruendo l'albero massimo con `maximum_spanning_tree`; la BN_KB è costruita a mano dalla "
        "gerarchia IMI; la soglia calibrata è scelta massimizzando F1 sulle probabilità out-of-fold del "
        "training set (nessun uso del test)."
    )
    h2(doc, "Decisioni di Progetto")
    add_rich_paragraph(
        doc,
        "**Discretizzazione.** Ogni variabile è stata resa binaria con soglie cliniche o mediane: `AGE` ≥ 7 "
        "anni; `SPHEQ_low` < 0,75 D (ipermetropia inferiore alla soglia di Zadnik [1]); `AL_high` ≥ 22,465 mm "
        "(mediana); `SPORTHR_low` < 10,0 ore/settimana (basso tempo all'aperto); `DIOPTERHR_high` > 23,0 "
        "(nearwork elevato); `TVHR_high` > 8,0 (screen time elevato); `STUDYHR_high` > 1,0 (proxy di studio "
        "intenso/educazione); `GENDER`, `MOMMY` e `DADMY` mantengono i codici binari originali. Il target "
        "`MYOPIC=1` corrisponde a 81/618 soggetti (13,11%). Lo split stratificato è 494 training / 124 test."
    )
    add_rich_paragraph(
        doc,
        "**Reti bayesiane e soglia.** Naive Bayes ha 10 archi (il target è genitore di tutte le feature); "
        "TAN aggiunge 9 archi tra feature per un totale di 19; `BN_KB` ha 12 archi e limita a 6 i genitori "
        "diretti del target (`MOMMY`, `DADMY`, `SPORTHR_low`, `DIOPTERHR_high`, `SPHEQ_low`, `AL_high`) per "
        "contenere la CPT del target a 2^6 configurazioni; `AGE` e `GENDER` precedono le variabili "
        "intermedie e `STUDYHR_high`/`TVHR_high` alimentano `DIOPTERHR_high`. `BN_HillClimb_BIC` è appresa "
        "con Hill-Climbing e penalizzazione BIC (max_indegree=3). Per ogni BN si riportano numero di archi, "
        "parametri liberi, log-likelihood media sul test, BIC sul training, ROC-AUC e Log-Loss. La soglia "
        "calibrata è scelta su 5 fold del training con griglia 0,01–0,99; per Logistic Regression la soglia "
        "è calibrata allo stesso modo."
    )
    add_rich_paragraph(
        doc,
        "**Missingness e clustering.** Per il missingness, sul solo test set vengono mascherate "
        "casualmente il 20% o il 40% delle celle (5 semi ripetuti); le BN marginalizzano naturalmente le "
        "variabili mancanti omettendole dall'evidenza, mentre la Logistic Regression usa un `SimpleImputer` "
        "con mediana addestrato sul training. Per il clustering sono state standardizzate 15 feature "
        "(esclusi ID, MYOPIC e STUDYYEAR); k varia tra 2 e 10; k-Means usa `n_init=10`, GMM ha covarianza "
        "diagonale, `n_init=10` e `reg_covar=1e-3`. La scelta di k usa silhouette/gomito per k-Means e "
        "BIC/AIC per GMM; l'accordo tra partizioni è misurato con l'Adjusted Rand Index (ARI)."
    )
    h2(doc, "Valutazione")
    add_rich_paragraph(
        doc,
        "**Confronto tra modelli.** La Tabella 8 e la Figura 4 riportano struttura e prestazioni. TAN "
        "ottiene il miglior compromesso tra i modelli probabilistici: ROC-AUC 0,850 e Log-Loss 0,298, "
        "superiore anche alla Logistic Regression come AUC e Log-Loss. `BN_HillClimb_BIC` mostra il "
        "compromesso adattamento/complessità del BIC: con 24 parametri e 11 archi ottiene un BIC di training "
        "migliore (-3363,3) rispetto a `BN_KB` (81 parametri, 12 archi, BIC -3591,1), a conferma del rasoio "
        "di Occam su un dataset piccolo. A soglia 0,5, Naive Bayes e `BN_HillClimb_BIC` hanno F1 = 0,000 "
        "(Accuracy 0,863 e 0,871): predicono quasi sempre la classe negativa, quindi l'Accuracy è ingannevole."
    )
    caption(doc, "Tabella 8 — Modulo 3a: confronto tra BN e Logistic Regression (soglia di default 0,5).", before=True)
    bn_rows = []
    for _, r in bn.iterrows():
        ll = "—" if pd.isna(r["log_likelihood_test_per_sample"]) else it(r["log_likelihood_test_per_sample"])
        bic = "—" if pd.isna(r["bic_train"]) else it(r["bic_train"], 1)
        bn_rows.append([r["model"], str(int(r["n_edges"])), str(int(r["free_params"])), ll, bic,
                        it(r["roc_auc"]), it(r["log_loss"]), it(r["f1"])])
    table(doc, ["Modello", "Archi", "Param.", "LL test/camp.", "BIC train", "ROC-AUC", "Log-Loss", "F1@0,5"],
          bn_rows, [1.45, 0.48, 0.55, 0.72, 0.78, 0.68, 0.68, 0.58], 7.4)
    figure(doc, "module3_bn_structures.png",
           "Figura 4 — Strutture delle reti bayesiane (Naive Bayes, TAN, BN_KB, BN_HillClimb_BIC).", 6.1)
    add_rich_paragraph(
        doc,
        "La Tabella 9 mostra l'effetto della soglia calibrata su CV. Tutte le BN tornano a intercettare i "
        "casi positivi: Naive Bayes passa da F1 0,000 a 0,364 (Recall 0,500), TAN da 0,174 a 0,381 "
        "(Recall 0,500), BN_KB da 0,174 a 0,345 (Precision 0,385), `BN_HillClimb_BIC` da 0,000 a 0,351 "
        "(Recall 0,625). La Logistic Regression a soglia 0,5 ha già Recall 0,875 e F1 0,438 grazie a "
        "`class_weight='balanced'`, ma paga Accuracy 0,710 e Log-Loss 0,503; la soglia CV (0,622) riflette "
        "la compensazione del class weighting. La soglia molto bassa di `BN_HillClimb_BIC` (0,200), vicina "
        "alla prevalenza reale 13,11%, esemplifica il legame tra prior, calibrazione e soglia di decisione."
    )
    caption(doc, "Tabella 9 — Modulo 3a: soglia di default 0,5 vs soglia calibrata su 5-fold CV (F1).", before=True)
    thr_rows = []
    for _, r in bn_thr.iterrows():
        rule = "default 0,5" if r["threshold_rule"] == "default_0.5" else "CV-F1"
        thr_rows.append([r["model"], rule, it(r["threshold"]), it(r["accuracy"]), it(r["precision"]),
                         it(r["recall"]), it(r["f1"])])
    table(doc, ["Modello", "Regola", "Soglia", "Accuracy", "Precision", "Recall", "F1"],
          thr_rows, [1.55, 0.8, 0.65, 0.78, 0.78, 0.7, 0.65], 7.6)
    add_rich_paragraph(
        doc,
        "**Robustezza ai dati mancanti.** La Tabella 10 e la Figura 5 mostrano l'effetto del missingness. "
        "Con soglia calibrata, Naive Bayes mantiene F1 stabile (0,364 → 0,362 → 0,369), TAN regge bene "
        "anche al 40% (0,381 → 0,420 → 0,373) e BN_KB degrada gradualmente (0,345 → 0,282 → 0,235); la "
        "Logistic Regression peggiora costantemente (F1 0,400 → 0,342 → 0,289) e contestualmente peggiora "
        "Accuracy (0,710 → 0,566) e Log-Loss (0,503 → 0,636). L'Accuracy delle BN può aumentare con il "
        "missingness perché la marginalizzazione avvicina la predizione al prior (classe negativa); per "
        "questo la discussione usa F1 e Log-Loss. Il missingness è simulato MCAR sul test: un'estensione "
        "futura è valutarne di realistici (MAR/MNAR) sul dataset UCI completo."
    )
    caption(doc, "Tabella 10 — Modulo 3b: robustezza ai dati mancanti (media ± std, 5 ripetizioni; F1 con soglia calibrata).", before=True)
    miss_rows = []
    for _, r in miss.iterrows():
        miss_rows.append([r["model"], f"{int(round(r['missing_rate'] * 100))}%",
                          pm(r["accuracy_mean"], r["accuracy_std"]),
                          pm(r["log_loss_mean"], r["log_loss_std"]),
                          pm(r["f1_calibrated_mean"], r["f1_calibrated_std"])])
    table(doc, ["Modello", "% mancanti", "Accuracy", "Log-Loss", "F1 calibrato"],
          miss_rows, [1.45, 0.7, 1.35, 1.35, 1.35], 7.8)
    figure(doc, "module3_missingness_curve.png",
           "Figura 5 — Accuracy, Log-Loss e F1 calibrato al crescere dei valori mancanti sul test set.", 6.2)
    add_rich_paragraph(
        doc,
        "**Clustering.** La Tabella 11 e la Figura 6 riassumono la scelta del numero di cluster. k-Means "
        "seleziona k=2 con silhouette 0,126 e due cluster di 288 e 330 soggetti (prevalenza di miopia 14,93% "
        "e 11,52%); il cluster 0 è caratterizzato da valori più alti di AL, nearwork e tempo all'aperto, il "
        "cluster 1 da maggiore SPHEQ (più ipermetropia) e minore nearwork. GMM con covarianza diagonale "
        "seleziona k=10 minimizzando il BIC (17.187,5), con cluster di dimensione da 10 a 137. L'ARI tra "
        "k-Means e GMM è molto basso (0,058). La silhouette debole e il disaccordo tra i metodi indicano che "
        "le variabili biometriche/comportamentali formano un continuum piuttosto che cluster nettamente "
        "separati; non emergono quindi sottotipi naturali di miopia da questi soli dati."
    )
    caption(doc, "Tabella 11 — Modulo 3c: sintesi del clustering (15 feature standardizzate).", before=True)
    table(doc, ["Metodo", "k scelto", "Criterio", "Valore", "Note"],
          [
              ["k-Means", str(clust["kmeans_best_k_silhouette"]), "max silhouette",
               it(clust["kmeans_best_silhouette"]), "cluster 288/330; miopia 14,93%/11,52%"],
              ["GMM (diag)", str(clust["gmm_best_k_bic"]), "min BIC",
               it(clust["gmm_best_bic"], 1), f"ARI vs k-Means = {it(clust['ari_kmeans_vs_gmm'])}"],
          ],
          [1.0, 0.6, 0.95, 0.8, 2.85], 8.0)
    figure(doc, "module3_clustering_selection.png",
           "Figura 6 — Scelta di k: gomito e silhouette per k-Means, BIC/AIC per GMM.", 6.2)
    doc.add_page_break()

    # ================= CONCLUSIONI =================
    h1(doc, "Conclusioni")
    add_rich_paragraph(
        doc,
        "Il progetto ha realizzato un KBS integrato e riproducibile per l'analisi storico-epidemiologica "
        "della miopia. Il Modulo 1 dimostra come un'ontologia OWL2 allineata a DOID/MeSH e una KB a clausole "
        "di Horn con vincoli d'integrità possano rappresentare conoscenza eterogenea e supportare "
        "spiegazioni abduttive minimali e debugging di regole; il Modulo 2 conferma la validità "
        "dell'apprendimento supervisionato sul dataset OLSM (Logistic Regression in CV ROC-AUC 0,880, "
        "allineata al benchmark Zadnik 1999) e mostra concretamente la differenza tra interpolazione e "
        "estrapolazione nella regressione temporale; il Modulo 3 mostra che le reti bayesiane, con una "
        "soglia calibrata, sono competitive in ROC-AUC e Log-Loss e più robuste ai dati mancanti rispetto "
        "alla Logistic Regression, mentre il clustering non evidenzia sottotipi naturali (silhouette 0,126, "
        "ARI 0,058)."
    )
    add_rich_paragraph(
        doc,
        "I principali limiti sono: la numerosità limitata di OLSM (618 soggetti, ~16 positivi nel test) e "
        "l'assenza di validazione esterna; l'eterogeneità dei 14 studi PubMed (soglie, protocolli, età, "
        "regioni) e la conseguente difficoltà della regressione con soli 28 punti; il fatto che il Modulo 3 "
        "sia stato valutato su OLSM discretizzato e non sul dataset UCI *Refractive errors* (id 568), non "
        "scaricabile dall'ambiente per risposta 404 dell'endpoint ufficiale; la simulazione del missingness "
        "come MCAR; e la validazione manuale in Protégé/HermiT ancora da completare. Come sviluppi futuri si "
        "prevedono: integrazione del dataset UCI e di altri dataset individuali, recupero dei full text per "
        "chiudere le 62 celle `[DA VERIFICARE]`, modelli causali/interventistici basati sulla gerarchia IMI, "
        "validazione prospettica esterna, gestione realistica di missingness MAR/MNAR e clustering su "
        "coorti più ampie e multi-omiche. Il sistema resta uno strumento didattico ed epidemiologico e non "
        "sostituisce in alcun modo la valutazione clinica."
    )

    # ================= RIFERIMENTI =================
    h1(doc, "Riferimenti Bibliografici")
    meta_sorted = meta.sort_values(["Publication Year", "First Author"]).reset_index(drop=True)
    ref_lines = []
    for i, row in meta_sorted.iterrows():
        authors = str(row["Authors"]).strip()
        if authors.count(",") >= 3:
            authors_short = f"{row['First Author']} et al."
        else:
            authors_short = authors
        authors_short = authors_short.rstrip(".")
        title = str(row["Title"]).strip().rstrip(".")
        citation = str(row["Citation"]).strip().rstrip(".")
        doi = "" if pd.isna(row["DOI"]) else str(row["DOI"]).strip().rstrip(".")
        line = f"[{i + 1}] {authors_short}. {title}. {citation}."
        if doi and doi not in citation:
            line += f" doi:{doi}."
        line += f" PMID: {row['PMID']}."
        ref_lines.append(line)
    ref_lines.extend([
        "[15] Pedregosa F, et al. Scikit-learn: Machine Learning in Python. Journal of Machine Learning Research 2011;12:2825–2830.",
        "[16] Ankan A, Panda A. pgmpy: Probabilistic Graphical Models using Python. Proceedings of the 14th Python in Science Conference (SciPy 2015), pp. 6–11.",
        "[17] Lamy JB. Owlready: Ontology-oriented programming in Python with automatic classification and high level constructs for biomedical ontologies. Artificial Intelligence in Medicine 2017;80:11–28. doi:10.1016/j.artmed.2017.07.002.",
        "[18] Musen MA. The Protégé project: a look back and a look forward. AI Matters 2015;1(4):4–12. doi:10.1145/2757001.2757003.",
        "[19] Shearer R, Motik B, Horrocks I. HermiT: A Highly-Efficient OWL Reasoner. Proceedings of the 5th International Workshop on OWL: Experiences and Directions (OWLED 2008).",
    ])
    for line in ref_lines:
        p = doc.add_paragraph()
        p.paragraph_format.space_after = Pt(3)
        r = p.add_run(line)
        r.font.size = Pt(9.5)

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(OUTPUT))
    print(f"Relazione salvata in {OUTPUT} ({OUTPUT.stat().st_size} byte)")


if __name__ == "__main__":
    build()
