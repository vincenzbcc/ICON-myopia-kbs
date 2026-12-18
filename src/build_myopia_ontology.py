"""
build_myopia_ontology.py
------------------------
Costruisce l'ontologia OWL2 del KBS sulla Miopia (1950-2026) usando Owlready2
a partire da `pubmed_metadata_v2.csv` e `pubmed_studies_extracted_v3.csv`.

Allineamento semantico standard:
- Disease Ontology: DOID:11830 (myopia) -> http://purl.obolibrary.org/obo/DOID_11830
- MeSH: D009216 (Myopia)
- Convenzioni Cap. 6 dispense ICon:
  * Classi al singolare, gerarchia genus-differentia
  * Separazione TBox (schema) e ABox (individui reali estratti dai CSV)
  * Semantica di mondo aperto (OWA) e non-UNA dichiarata esplicitamente

Requisiti:
    pip install owlready2 pandas
Uso:
    python src/build_myopia_ontology.py
Output:
    kb/myopia_ontology.owl  (apribile e verificabile in Protege con HermiT / Pellet)
"""

import re
from pathlib import Path

import pandas as pd
from owlready2 import (
    get_ontology,
    Thing,
    ObjectProperty,
    DataProperty,
    FunctionalProperty,
    AllDisjoint,
    sync_reasoner_hermit,
)

PROJECT_ROOT = Path(__file__).resolve().parent.parent
BASE_IRI = "http://uniba.icon.org/myopia-kbs.owl#"
DOID_MYOPIA_IRI = "http://purl.obolibrary.org/obo/DOID_11830"
MESH_MYOPIA_IRI = "http://id.nlm.nih.gov/mesh/D009216"


def safe_id(text: str) -> str:
    return re.sub(r"[^A-Za-z0-9_]+", "_", str(text)).strip("_")


def build_ontology(
    meta_csv: str = None,
    extracted_csv: str = None,
    output_owl: str = None,
    run_reasoner: bool = False,
) -> None:
    if meta_csv is None:
        meta_csv = PROJECT_ROOT / "data" / "processed" / "pubmed_metadata_v2.csv"
    if extracted_csv is None:
        extracted_csv = PROJECT_ROOT / "data" / "processed" / "pubmed_studies_extracted_v3.csv"
    if output_owl is None:
        output_owl = PROJECT_ROOT / "kb" / "myopia_ontology.owl"
    Path(output_owl).parent.mkdir(parents=True, exist_ok=True)

    onto = get_ontology(BASE_IRI)

    with onto:
        # =========================
        # TBox: Gerarchia di Classi
        # =========================
        class CondizioneOculare(Thing):
            pass

        class ErroreRefrattivo(CondizioneOculare):
            pass

        class Miopia(ErroreRefrattivo):
            comment = [
                f"Allineata a Disease Ontology {DOID_MYOPIA_IRI} (DOID:11830) e MeSH {MESH_MYOPIA_IRI} (D009216)."
            ]

        class PreMiopia(ErroreRefrattivo):
            pass

        class MiopiaAssiale(Miopia):
            pass

        class MiopiaRefrattiva(Miopia):
            pass

        class MiopiaSecondaria(Miopia):
            pass

        class MiopiaBassa(Miopia):
            pass

        class MiopiaModerata(Miopia):
            pass

        class MiopiaElevata(Miopia):
            comment = ["Soglia consenso IMI <= -6.00 D (Holden 2016 usa <= -5.00 D)."]

        class MiopiaPatologica(Miopia):
            comment = ["Definita da alterazioni strutturali retiniche/coroideali (Flitcroft 2019), non solo da diottrie."]

        # Studi e Osservazioni
        class StudioScientifico(Thing):
            pass

        class MetaAnalisi(StudioScientifico):
            pass

        class StudioCoorte(StudioScientifico):
            pass

        class StudioTrasversale(StudioScientifico):
            pass

        class ConsensoClinico(StudioScientifico):
            pass

        class OsservazioneEpidemiologica(Thing):
            pass

        class OsservazionePrevalenza(OsservazioneEpidemiologica):
            pass

        class OsservazioneIncidenza(OsservazioneEpidemiologica):
            pass

        class OsservazioneProiezione(OsservazioneEpidemiologica):
            pass

        class OsservazioneBurdenVisivo(OsservazioneEpidemiologica):
            pass

        # Protocolli di misurazione
        class ProtocolloRefrattivo(Thing):
            pass

        class RefrazioneCicloplegica(ProtocolloRefrattivo):
            pass

        class RefrazioneNonCicloplegica(ProtocolloRefrattivo):
            pass

        class AlgoritmoLensometriaVA(ProtocolloRefrattivo):
            pass

        # Fattori di rischio e livello evidenza causale (Morgan 2021 IMI)
        class FattoreDiRischio(Thing):
            pass

        class FattoreProtettivo(FattoreDiRischio):
            pass

        class AreaGeografica(Thing):
            pass

        class CriterioClinico(Thing):
            pass

        # Disgiunzioni esplicite (utili al reasoner per controlli di consistenza!)
        AllDisjoint([OsservazionePrevalenza, OsservazioneIncidenza, OsservazioneBurdenVisivo])
        AllDisjoint([RefrazioneCicloplegica, RefrazioneNonCicloplegica, AlgoritmoLensometriaVA])

        # =========================
        # Object Properties
        # =========================
        class riportaOsservazione(ObjectProperty):
            domain = [StudioScientifico]
            range = [OsservazioneEpidemiologica]

        class usaProtocollo(ObjectProperty):
            domain = [OsservazioneEpidemiologica]
            range = [ProtocolloRefrattivo]

        class riguardaArea(ObjectProperty):
            domain = [OsservazioneEpidemiologica]
            range = [AreaGeografica]

        # =========================
        # Data Properties
        # =========================
        class haPMID(DataProperty, FunctionalProperty):
            domain = [StudioScientifico]
            range = [int]

        class haDOI(DataProperty):
            domain = [StudioScientifico]
            range = [str]

        class haAnnoPubblicazione(DataProperty, FunctionalProperty):
            domain = [StudioScientifico]
            range = [int]

        class haPMCID(DataProperty):
            domain = [StudioScientifico]
            range = [str]

        class haErratum(DataProperty, FunctionalProperty):
            domain = [StudioScientifico]
            range = [bool]

        class haTitolo(DataProperty):
            domain = [StudioScientifico]
            range = [str]

        class haEtichettaSottogruppo(DataProperty):
            domain = [OsservazioneEpidemiologica]
            range = [str]

        class haPrevalenzaPct(DataProperty, FunctionalProperty):
            domain = [OsservazioneEpidemiologica]
            range = [float]

        class haSogliaDiottrica(DataProperty):
            domain = [OsservazioneEpidemiologica]
            range = [str]

        class haCoorteNascita(DataProperty):
            domain = [OsservazioneEpidemiologica]
            range = [str]

        class haStatoVerifica(DataProperty):
            domain = [OsservazioneEpidemiologica]
            range = [str]

        class haForzaEvidenzaCausale(DataProperty):
            domain = [FattoreDiRischio]
            range = [str]

        class haRiferimentoEsterno(DataProperty):
            domain = [Thing]
            range = [str]

        # Annotazione di allineamento verso DOID e MeSH
        Miopia.haRiferimentoEsterno = [DOID_MYOPIA_IRI, MESH_MYOPIA_IRI]

        # Individui fissi per i protocolli
        p_cyc = RefrazioneCicloplegica("Protocollo_Cicloplegico")
        p_non = RefrazioneNonCicloplegica("Protocollo_NonCicloplegico")
        p_alg = AlgoritmoLensometriaVA("Protocollo_Algoritmo_Lensometria_VA")

        # Fattori di rischio canonici (Morgan 2021 IMI + Rahi 2011)
        f_edu = FattoreDiRischio("Alta_Pressione_Educativa")
        f_edu.haForzaEvidenzaCausale = ["STRONG_CAUSAL_MENDELIAN_RANDOMIZATION (PMID:33909035)"]
        f_out = FattoreProtettivo("Tempo_All_Aperto")
        f_out.haForzaEvidenzaCausale = ["STRONG_PROTECTIVE_CAUSAL_RCT (PMID:33909035)"]
        f_near = FattoreDiRischio("Near_Work")
        f_near.haForzaEvidenzaCausale = ["WEAK_INCONSISTENT_META_ANALYSIS (PMID:33909035)"]
        f_scr = FattoreDiRischio("Screen_Time")
        f_scr.haForzaEvidenzaCausale = ["WEAK_INCONSISTENT (PMID:33909035)"]

        # Criteri clinici Delphi Italiano 2026 (Schiavetti 2026)
        c_se = CriterioClinico("Soglia_Progressione_Refrattiva_0_50_D_Anno")
        c_al = CriterioClinico("Soglia_Allungamento_Assiale_0_20_mm_Anno")
        c_mon = CriterioClinico("Monitoraggio_Cicloplegico_6_Mesi")

        # =========================
        # ABox: Popolamento da CSV
        # =========================
        meta_df = pd.read_csv(meta_csv)
        ext_df = pd.read_csv(extracted_csv)

        study_map = {}
        topic_to_cls = {
            "meta_analysis_global": MetaAnalisi,
            "meta_analysis_europe": MetaAnalisi,
            "historical_cohort_europe": MetaAnalisi,
            "historical_cohort_1958_uk": StudioCoorte,
            "historical_cohort_1939_1970_uk": StudioCoorte,
            "clinical_predictors_olsm": StudioCoorte,
            "historical_trend_usa": StudioTrasversale,
            "classification_standard": ConsensoClinico,
            "risk_factors_standard": ConsensoClinico,
            "clinical_consensus_italy": ConsensoClinico,
        }

        for _, r in meta_df.iterrows():
            sid = str(r["Study_ID"])
            cls = topic_to_cls.get(str(r["Topic_Tag"]), StudioScientifico)
            inst = cls(sid)
            inst.haPMID = int(r["PMID"])
            inst.haAnnoPubblicazione = int(r["Publication Year"])
            inst.haTitolo = [str(r["Title"])]
            inst.haErratum = bool(r["Has_Erratum"])
            if pd.notna(r["DOI"]) and str(r["DOI"]).strip():
                inst.haDOI = [str(r["DOI"])]
            if pd.notna(r["PMCID"]) and str(r["PMCID"]).strip():
                inst.haPMCID = [str(r["PMCID"])]
            study_map[sid] = inst

        area_cache = {}
        for idx, r in ext_df.iterrows():
            sid = str(r["Study_ID"])
            study = study_map.get(sid)
            if not study:
                continue
            mtype = str(r["Metric_Type"])
            dkind = str(r["Data_Kind"])

            if mtype == "incidence_and_prediction":
                ocls = OsservazioneIncidenza
            elif mtype == "vision_impairment_burden":
                ocls = OsservazioneBurdenVisivo
            elif dkind == "projected" or mtype == "projection_and_overview":
                ocls = OsservazioneProiezione
            elif mtype == "prevalence":
                ocls = OsservazionePrevalenza
            else:
                ocls = OsservazioneEpidemiologica

            obs_name = f"Obs_{idx:02d}_{sid}_{safe_id(r['Subgroup_Label'])}"
            obs = ocls(obs_name)
            obs.haEtichettaSottogruppo = [str(r["Subgroup_Label"])]
            obs.haStatoVerifica = [str(r["Verification_Status"])]
            if pd.notna(r["Myopia_Threshold_D"]):
                obs.haSogliaDiottrica = [str(r["Myopia_Threshold_D"])]
            if pd.notna(r["Birth_Cohort"]) and str(r["Birth_Cohort"]) != "N/A":
                obs.haCoorteNascita = [str(r["Birth_Cohort"])]

            prev_num = pd.to_numeric(r["Prevalence_Pct"], errors="coerce")
            if pd.notna(prev_num):
                obs.haPrevalenzaPct = float(prev_num)

            study.riportaOsservazione.append(obs)

            # Collegamento protocollo
            cyc = str(r["Cycloplegia"]).lower()
            if "algorithm" in str(r["Myopia_Threshold_D"]).lower():
                obs.usaProtocollo.append(p_alg)
            elif cyc == "yes":
                obs.usaProtocollo.append(p_cyc)
            elif cyc == "no":
                obs.usaProtocollo.append(p_non)

            # Collegamento area geografica
            reg = str(r["Region"])
            reg_id = "Area_" + safe_id(reg)
            if reg_id not in area_cache:
                area_cache[reg_id] = AreaGeografica(reg_id, label=[reg])
            obs.riguardaArea.append(area_cache[reg_id])

    if run_reasoner:
        with onto:
            sync_reasoner_hermit(infer_property_values=True)

    onto.save(file=str(output_owl), format="rdfxml")
    print(f"Ontologia salvata in {output_owl} (studi={len(study_map)}, osservazioni={len(ext_df)}, aree={len(area_cache)})")


if __name__ == "__main__":
    build_ontology()
