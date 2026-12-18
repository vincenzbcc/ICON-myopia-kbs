#!/usr/bin/env python3
"""
kbs_pipeline.py
---------------
Pipeline integrata del KBS Miopia (Modulo 1 - Fase 2).

Esegue in sequenza:
1. Validazione dei CSV in data/processed/ (schema, conteggi, Metric_Type, errata).
2. Generazione dell'ontologia OWL2 in kb/myopia_ontology.owl (Owlready2).
3. Verifica dell'ontologia ricaricata (classi, individui, osservazioni, errata).
4. Esecuzione dei controlli del motore Horn/AbD (vincoli, spiegazioni, Debug_false).
5. Salvataggio del report in results/module1_validation.json.
6. Opzionale: esecuzione Modulo 2 (ML supervisionato) e Modulo 3 (probabilistico)
   mantenendo il flusso offline (KB) -> online (inferenza/predizione).

Uso:
    python src/kbs_pipeline.py
    python src/kbs_pipeline.py --skip-ontology
    python src/kbs_pipeline.py --reasoner   # richiede Java per HermiT
    python src/kbs_pipeline.py --ml         # esegue anche il Modulo 2
    python src/kbs_pipeline.py --prob       # esegue anche il Modulo 3
    python src/kbs_pipeline.py --all        # esegue Moduli 2 e 3
"""

from __future__ import annotations

import argparse
import csv
import json
import subprocess
import sys
from collections import Counter
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
SRC_DIR = Path(__file__).resolve().parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

META_CSV = PROJECT_ROOT / "data" / "processed" / "pubmed_metadata_v2.csv"
EXTRACTED_CSV = PROJECT_ROOT / "data" / "processed" / "pubmed_studies_extracted_v3.csv"
ONTOLOGY_OWL = PROJECT_ROOT / "kb" / "myopia_ontology.owl"
REPORT_JSON = PROJECT_ROOT / "results" / "module1_validation.json"
MODULE2_SCRIPT = SRC_DIR / "ml_supervised" / "train_evaluate.py"
MODULE3_SCRIPT = SRC_DIR / "probabilistic" / "bayesian_and_clustering.py"


def read_csv(path: Path):
    with open(path, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    return rows


def validate_csvs():
    meta = read_csv(META_CSV)
    ext = read_csv(EXTRACTED_CSV)
    checks = {
        "metadata_rows": len(meta),
        "extracted_rows": len(ext),
        "metadata_rows_ok": len(meta) == 14,
        "extracted_rows_ok": len(ext) == 49,
    }
    meta_ids = {r["Study_ID"] for r in meta}
    ext_ids = {r["Study_ID"] for r in ext}
    checks["study_ids_consistent"] = ext_ids.issubset(meta_ids)
    checks["metric_type_counts"] = dict(Counter(r["Metric_Type"] for r in ext))
    checks["errata_studies"] = sorted({r["Study_ID"] for r in meta if r["Has_Erratum"].strip().lower() == "true"})
    checks["errata_studies_ok"] = len(checks["errata_studies"]) == 3
    checks["prevalence_rows_ok"] = checks["metric_type_counts"].get("prevalence", 0) == 43
    checks["da_verificare_cells"] = sum(1 for r in ext for v in r.values() if "DA VERIFICARE" in str(v))
    return checks


def build_and_check_ontology(run_reasoner: bool):
    from build_myopia_ontology import build_ontology

    build_ontology(run_reasoner=run_reasoner)

    from owlready2 import get_ontology

    onto = get_ontology(str(ONTOLOGY_OWL)).load()
    individuals = list(onto.individuals())
    studies = [i for i in individuals if i.name.startswith("PMID_")]
    observations = [i for i in individuals if i.name.startswith("Obs_")]
    errata = sorted(s.name for s in studies if getattr(s, "haErratum", False))
    out = {
        "owl_bytes": ONTOLOGY_OWL.stat().st_size,
        "classes": len(list(onto.classes())),
        "properties": len(list(onto.properties())),
        "individuals": len(individuals),
        "studies": len(studies),
        "observations": len(observations),
        "errata_flagged": errata,
        "studies_ok": len(studies) == 14,
        "observations_ok": len(observations) == 49,
        "errata_ok": len(errata) == 3,
    }
    return out


def run_logic_checks():
    from kb_horn_abd_engine import HornAbductiveKB, build_myopia_domain_kb

    kb = build_myopia_domain_kb(str(EXTRACTED_CSV))

    conflict_incidence = kb.minimal_conflicts(["incluso_in_regressione_prevalenza", "metrica_incidenza"])
    conflict_red_light = kb.minimal_conflicts(["terapia_red_light_raccomandata", "aderisce_consenso_italiano_2026"])

    trend_all = sorted(sorted(h) for h in kb.abductive_explanations(["tendenza_crescente_coorte"]))
    trend_constrained = sorted(
        sorted(h)
        for h in kb.abductive_explanations(
            ["tendenza_crescente_coorte"],
            extra_observations=["misura_cicloplegica", "bassa_scolarita"],
        )
    )
    pediatric = sorted(
        sorted(h)
        for h in kb.abductive_explanations(
            ["rischio_insorgenza_giovanile", "progressione_post_2020_accelerata"],
            extra_observations=["molto_tempo_aperto"],
        )
    )
    clinical = kb.derive_bottom_up_explanations(["delta_se_ge_0_50_D_anno"])
    clinical_targets = [
        "indicazione_avvio_trattamento",
        "monitoraggio_semestrale_cicloplegico",
        "terapia_prima_linea_defocus_o_atropina",
    ]
    clinical_derived = {t: t in clinical for t in clinical_targets}

    buggy = HornAbductiveKB()
    buggy.add_fact("screen_time_elevato", source="observation")
    buggy.add_rule("rischio_causale_confermato", ["screen_time_elevato"], source="BUGGY_RULE_vs_PMID_33909035")
    buggy.add_rule("raccomanda_blocco_assoluto_schermi", ["rischio_causale_confermato"], source="policy")
    faulty = buggy.debug_false_positive(
        false_goal="raccomanda_blocco_assoluto_schermi",
        oracle_true={"screen_time_elevato"},
    )
    faulty_source = faulty.source if faulty else None

    out = {
        "conflict_incidence_detected": bool(conflict_incidence),
        "conflict_red_light_detected": bool(conflict_red_light),
        "abduction_trend_unconstrained": trend_all,
        "abduction_trend_constrained": trend_constrained,
        "abduction_pediatric_constrained": pediatric,
        "clinical_rules_derived": clinical_derived,
        "debug_false_positive_source": faulty_source,
        "debug_false_positive_ok": faulty_source == "BUGGY_RULE_vs_PMID_33909035",
        "abduction_ok": len(trend_all) == 3 and trend_constrained == [["ridotto_tempo_aperto"]] and pediatric == [["alta_pressione_educativa"]],
        "conflicts_ok": bool(conflict_incidence) and bool(conflict_red_light),
        "clinical_ok": all(clinical_derived.values()),
    }
    return out


def run_module_script(script_path: Path, label: str):
    if not script_path.exists():
        print(f"[{label}] Script non trovato: {script_path}")
        return {"script": str(script_path.relative_to(PROJECT_ROOT)), "ok": False, "returncode": None}
    print(f"\n=== [{label}] Esecuzione {script_path.relative_to(PROJECT_ROOT)} ===")
    proc = subprocess.run([sys.executable, str(script_path)], cwd=PROJECT_ROOT)
    return {
        "script": str(script_path.relative_to(PROJECT_ROOT)),
        "returncode": proc.returncode,
        "ok": proc.returncode == 0,
    }


def main():
    ap = argparse.ArgumentParser(description="Pipeline integrata KBS Miopia (Moduli 1-3)")
    ap.add_argument("--skip-ontology", action="store_true", help="Salta generazione/verifica ontologia")
    ap.add_argument("--reasoner", action="store_true", help="Avvia HermiT (richiede Java)")
    ap.add_argument("--ml", action="store_true", help="Esegue il Modulo 2 (ML supervisionato)")
    ap.add_argument("--prob", action="store_true", help="Esegue il Modulo 3 (BN e clustering)")
    ap.add_argument("--all", action="store_true", help="Esegue Modulo 2 e Modulo 3")
    args = ap.parse_args()

    print("=== [1/4] Validazione CSV ===")
    csv_checks = validate_csvs()
    print(json.dumps(csv_checks, indent=2, ensure_ascii=False))

    report = {"csv": csv_checks}

    if not args.skip_ontology:
        print("\n=== [2/4] Generazione e verifica ontologia OWL ===")
        ont_checks = build_and_check_ontology(args.reasoner)
        print(json.dumps(ont_checks, indent=2, ensure_ascii=False))
        report["ontology"] = ont_checks

    print("\n=== [3/4] Controlli motore Horn / AbD / Debug_false ===")
    logic_checks = run_logic_checks()
    print(json.dumps(logic_checks, indent=2, ensure_ascii=False))
    report["logic"] = logic_checks

    if args.all or args.ml:
        report["module2"] = run_module_script(MODULE2_SCRIPT, "Modulo 2")
    if args.all or args.prob:
        report["module3"] = run_module_script(MODULE3_SCRIPT, "Modulo 3")

    print("\n=== Report ===")
    REPORT_JSON.parent.mkdir(parents=True, exist_ok=True)
    REPORT_JSON.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Report salvato in {REPORT_JSON}")

    failures = []
    for key in ("metadata_rows_ok", "extracted_rows_ok", "study_ids_consistent", "errata_studies_ok", "prevalence_rows_ok"):
        if not csv_checks.get(key):
            failures.append(f"csv.{key}")
    if "ontology" in report:
        for key in ("studies_ok", "observations_ok", "errata_ok"):
            if not report["ontology"].get(key):
                failures.append(f"ontology.{key}")
    for key in ("conflicts_ok", "abduction_ok", "clinical_ok", "debug_false_positive_ok"):
        if not logic_checks.get(key):
            failures.append(f"logic.{key}")
    for module_key in ("module2", "module3"):
        if module_key in report and not report[module_key].get("ok"):
            failures.append(f"{module_key}.execution")

    if failures:
        print("VALIDAZIONE FALLITA:", ", ".join(failures))
        sys.exit(1)
    modules_run = [m for m in ("module2", "module3") if m in report]
    if modules_run:
        print(
            "VALIDAZIONE MODULO 1 SUPERATA (senza reasoner OWL; validare HermiT in Protege). "
            f"Moduli eseguiti: {', '.join(modules_run)}."
        )
    else:
        print("VALIDAZIONE MODULO 1 SUPERATA (senza reasoner OWL; validare HermiT in Protege).")


if __name__ == "__main__":
    main()
