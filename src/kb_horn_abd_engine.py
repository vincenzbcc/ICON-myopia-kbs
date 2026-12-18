"""
kb_horn_abd_engine.py
---------------------
Motore logico in Python puro per il Modulo 1 (ICon - Capitolo 4) del KBS sulla Miopia (1950-2026).

Implementa:
1. Clausole definite e ragionamento Bottom-Up (forward chaining, Alg. 4.1).
2. Clausole di Horn con vincoli d'integrita' (testa "false", par. 4.6.1).
3. Ragionamento con assumibili e calcolo dei conflitti / spiegazioni abduttive minimali
   (Abductive Diagnosis, AbD, stile Es. 4.27 delle dispense, par. 4.6.4).
4. Procedura interattiva/guidata di debugging di falsi positivi (Debug_false, Alg. 4.3).
5. Caricamento automatico di fatti ground da pubmed_studies_extracted_v3.csv.

NOTA: Uso esclusivamente didattico ed epidemiologico, non diagnostico clinico.
"""

from __future__ import annotations
import csv
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Set, Tuple, FrozenSet, Optional

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CSV = PROJECT_ROOT / "data" / "processed" / "pubmed_studies_extracted_v3.csv"


@dataclass(frozen=True)
class Clause:
    """Clausola di Horn: head <- body[0] & body[1] & ..."""
    head: str
    body: Tuple[str, ...] = ()
    source: str = "BK"

    def __str__(self) -> str:
        if not self.body:
            return f"{self.head}.  [{self.source}]"
        return f"{self.head} <- " + " & ".join(self.body) + f".  [{self.source}]"


def _prune_dominated(sets_list: Set[FrozenSet[str]]) -> Set[FrozenSet[str]]:
    """Mantiene solo gli insiemi minimali rispetto all'inclusione insiemistica."""
    minimal = set()
    ordered = sorted(sets_list, key=len)
    for s in ordered:
        if not any(m.issubset(s) for m in minimal):
            minimal.add(s)
    return minimal


class HornAbductiveKB:
    def __init__(self) -> None:
        self.clauses: List[Clause] = []
        self.assumables: Set[str] = set()

    def add_fact(self, atom: str, source: str = "fact") -> None:
        self.clauses.append(Clause(head=atom, body=(), source=source))

    def add_rule(self, head: str, body: List[str], source: str = "BK") -> None:
        self.clauses.append(Clause(head=head, body=tuple(body), source=source))

    def add_integrity_constraint(self, body: List[str], source: str = "IC") -> None:
        self.clauses.append(Clause(head="false", body=tuple(body), source=source))

    def add_assumable(self, atom: str) -> None:
        self.assumables.add(atom)

    def derive_bottom_up_explanations(
        self, extra_observations: Optional[List[str]] = None
    ) -> Dict[str, Set[FrozenSet[str]]]:
        """
        Estensione bottom-up per clausole di Horn con assumibili (par. 4.6.4):
        mappa ogni atomo derivabile nell'insieme delle spiegazioni minimali
        (frozenset di assumibili) che lo implicano.
        """
        # exp[atom] = insieme di frozenset di assumibili minimali che implicano atom
        exp: Dict[str, Set[FrozenSet[str]]] = {}

        def add_exp(atom: str, assump_set: FrozenSet[str]) -> bool:
            if atom not in exp:
                exp[atom] = {assump_set}
                return True
            if any(existing.issubset(assump_set) for existing in exp[atom]):
                return False
            exp[atom] = _prune_dominated(exp[atom] | {assump_set})
            return True

        # Inizializza gli assumibili con <a, {a}>
        for a in self.assumables:
            add_exp(a, frozenset([a]))

        # Fatti diretti e osservazioni contingenti (belief state online)
        all_clauses = list(self.clauses)
        if extra_observations:
            for obs in extra_observations:
                all_clauses.append(Clause(head=obs, body=(), source="observation"))

        for cl in all_clauses:
            if not cl.body:
                add_exp(cl.head, frozenset())

        # Punto fisso forward chaining con pruning delle spiegazioni dominate
        changed = True
        while changed:
            changed = False
            for cl in all_clauses:
                if not cl.body:
                    continue
                if all(b in exp for b in cl.body):
                    # Prodotto cartesiano delle spiegazioni degli atomi nel corpo
                    combined: Set[FrozenSet[str]] = {frozenset()}
                    for b in cl.body:
                        next_combined: Set[FrozenSet[str]] = set()
                        for acc in combined:
                            for e in exp[b]:
                                next_combined.add(acc | e)
                        combined = _prune_dominated(next_combined)
                    for s in combined:
                        if add_exp(cl.head, s):
                            changed = True
        return exp

    def minimal_conflicts(self, extra_observations: Optional[List[str]] = None) -> Set[FrozenSet[str]]:
        """Restituisce i conflitti minimali (spiegazioni minimali di 'false')."""
        exp = self.derive_bottom_up_explanations(extra_observations)
        return exp.get("false", set())

    def abductive_explanations(
        self, goals: List[str], extra_observations: Optional[List[str]] = None
    ) -> Set[FrozenSet[str]]:
        """
        Trova tutte le spiegazioni minimali H <= assumables tali che:
        1) KB u obs u H |= g per ogni g in goals
        2) KB u obs u H non e' inconsistente (nessun conflitto minimale e' sottoinsieme di H)
        """
        obs = extra_observations or []
        exp = self.derive_bottom_up_explanations(obs)
        conflicts = exp.get("false", set())

        # Verifica che la KB + osservazioni non sia gia' inconsistente (conflitto vuoto)
        if frozenset() in conflicts:
            return set()

        combined: Set[FrozenSet[str]] = {frozenset()}
        for g in goals:
            if g not in exp:
                return set()
            next_combined: Set[FrozenSet[str]] = set()
            for acc in combined:
                for e in exp[g]:
                    cand = acc | e
                    # Scarta scenari inconsistenti (contengono un conflitto minimale)
                    if not any(c.issubset(cand) for c in conflicts):
                        next_combined.add(cand)
            combined = _prune_dominated(next_combined)
            if not combined:
                return set()
        return combined

    def prove_with_trace(self, goal: str, known_facts: Optional[Set[str]] = None) -> Optional[Clause]:
        """Ritorna la prima clausola usata per dimostrare 'goal' in forward chaining deterministico."""
        proven: Dict[str, Clause] = {}
        facts = known_facts or set()
        for f in facts:
            proven[f] = Clause(head=f, body=(), source="observation")
        for cl in self.clauses:
            if not cl.body:
                proven.setdefault(cl.head, cl)

        changed = True
        while changed and goal not in proven:
            changed = False
            for cl in self.clauses:
                if cl.head not in proven and all(b in proven for b in cl.body):
                    proven[cl.head] = cl
                    changed = True
        return proven.get(goal)

    def debug_false_positive(self, false_goal: str, oracle_true: Set[str]) -> Optional[Clause]:
        """
        Simulazione non interattiva di Debug_false (Alg. 4.3):
        dato un atomo dimostrato erroneamente e un oracolo (insieme degli atomi veri
        nell'interpretazione intesa), individua la clausola difettosa in KB.
        """
        cl = self.prove_with_trace(false_goal)
        if cl is None:
            return None
        for atom in cl.body:
            if atom not in oracle_true:
                return self.debug_false_positive(atom, oracle_true)
        return cl


def build_myopia_domain_kb(csv_path: str = None) -> HornAbductiveKB:
    """Costruisce la KB logica del dominio Miopia a partire dai 14 studi PubMed verificati."""
    if csv_path is None:
        csv_path = DEFAULT_CSV
    kb = HornAbductiveKB()

    # ------------------------------------------------------------------
    # A. Regole epidemiologiche e metodologiche (da IMI + meta-analisi)
    # ------------------------------------------------------------------
    # Bias di sovrastima da mancata cicloplegia (Moreira-Rosario 2025: 31.2% vs 18.9%)
    kb.add_rule(
        "possibile_sovrastima(S)",
        ["studio_non_cicloplegico(S)", "popolazione_giovane(S)"],
        source="PMID_40672053",
    )
    # Vincolo d'integrita': impossibile combinare cicloplegico e non cicloplegico sullo stesso record
    kb.add_integrity_constraint(
        ["protocollo_cicloplegico_yes", "protocollo_cicloplegico_no"],
        source="IC_protocollo",
    )
    # Vincolo d'integrita' anti-mescolanza dataset: incidenza != prevalenza (Zadnik 1999 OLSM)
    kb.add_integrity_constraint(
        ["incluso_in_regressione_prevalenza", "metrica_incidenza"],
        source="IC_metrica_zadnik",
    )

    # ------------------------------------------------------------------
    # B. Regole cliniche di gestione (da Schiavetti 2026, Delphi italiano
    #    & Flitcroft 2019, IMI)
    # ------------------------------------------------------------------
    kb.add_rule(
        "indicazione_avvio_trattamento",
        ["progressione_rapida_refrazione"],
        source="PMID_42059905_Delphi_IT",
    )
    kb.add_rule(
        "indicazione_avvio_trattamento",
        ["allungamento_assiale_rapido"],
        source="PMID_42059905_Delphi_IT",
    )
    kb.add_rule(
        "progressione_rapida_refrazione",
        ["delta_se_ge_0_50_D_anno"],
        source="PMID_42059905_Delphi_IT",
    )
    kb.add_rule(
        "allungamento_assiale_rapido",
        ["delta_al_ge_0_20_mm_anno"],
        source="PMID_42059905_Delphi_IT",
    )
    kb.add_rule(
        "monitoraggio_semestrale_cicloplegico",
        ["indicazione_avvio_trattamento"],
        source="PMID_42059905_Delphi_IT",
    )
    kb.add_rule(
        "terapia_prima_linea_defocus_o_atropina",
        ["indicazione_avvio_trattamento"],
        source="PMID_42059905_Delphi_IT",
    )
    kb.add_rule(
        "rischio_miopia_patologica",
        ["miopia_elevata_le_meno6D", "eta_avanzata"],
        source="PMID_30817826_PMID_39882636",
    )
    # Vincolo di sicurezza clinica dal consenso italiano 2026
    kb.add_integrity_constraint(
        ["terapia_red_light_raccomandata", "aderisce_consenso_italiano_2026"],
        source="IC_sicurezza_PMID_42059905",
    )

    # ------------------------------------------------------------------
    # C. Regole abduttive per spiegare rischio / insorgenza / trend
    #    (Morgan 2021 IMI, Rahi 2011, Williams 2015, Cumberland 2022)
    # ------------------------------------------------------------------
    kb.add_rule("tendenza_crescente_coorte", ["alta_pressione_educativa"], source="PMID_33909035_PMID_25983215_PMID_35045072")
    kb.add_rule("tendenza_crescente_coorte", ["ridotto_tempo_aperto"], source="PMID_33909035")
    kb.add_rule("tendenza_crescente_coorte", ["bias_non_cicloplegico"], source="PMID_40672053")
    kb.add_rule("rischio_insorgenza_giovanile", ["baseline_ipermetropia_inferiore_0_75D"], source="PMID_10440246")
    kb.add_rule("rischio_insorgenza_giovanile", ["alta_pressione_educativa"], source="PMID_33909035")
    kb.add_rule("rischio_insorgenza_giovanile", ["ridotto_tempo_aperto"], source="PMID_33909035")
    kb.add_rule("rischio_insorgenza_giovanile", ["fattori_perinatali_precoci"], source="PMID_21185080")

    kb.add_rule("progressione_post_2020_accelerata", ["ridotto_tempo_aperto"], source="PMID_39882636_PMID_33909035")
    kb.add_rule("progressione_post_2020_accelerata", ["alta_pressione_educativa"], source="PMID_33909035")

    # Incompatibilita' logiche per potare ipotesi inconsistenti
    kb.add_integrity_constraint(["alta_pressione_educativa", "bassa_scolarita"], source="IC_edu")
    kb.add_integrity_constraint(["ridotto_tempo_aperto", "molto_tempo_aperto"], source="IC_outdoor")
    kb.add_integrity_constraint(["bias_non_cicloplegico", "misura_cicloplegica"], source="IC_cyc")

    for a in [
        "alta_pressione_educativa",
        "bassa_scolarita",
        "ridotto_tempo_aperto",
        "molto_tempo_aperto",
        "bias_non_cicloplegico",
        "misura_cicloplegica",
        "baseline_ipermetropia_inferiore_0_75D",
        "fattori_perinatali_precoci",
    ]:
        kb.add_assumable(a)

    # ------------------------------------------------------------------
    # D. Verifica automatica dei vincoli d'integrita' sulle righe del CSV
    # ------------------------------------------------------------------
    try:
        with open(csv_path, encoding="utf-8") as f:
            reader = csv.DictReader(f)
            valid_prevalence_records = 0
            flagged_non_prevalence = 0
            flagged_errata_studies: Set[str] = set()
            for row in reader:
                sid = row["Study_ID"]
                mtype = row["Metric_Type"]
                cyc = row["Cycloplegia"]
                if mtype == "prevalence":
                    kb.add_fact(f"record_prevalenza({sid})", source="CSV_v3")
                    valid_prevalence_records += 1
                else:
                    flagged_non_prevalence += 1
                if cyc == "no":
                    kb.add_fact(f"usa_non_cicloplegia({sid})", source="CSV_v3")
                elif cyc == "yes":
                    kb.add_fact(f"usa_cicloplegia({sid})", source="CSV_v3")
                if "erratum" in row["Verification_Status"].lower():
                    flagged_errata_studies.add(sid)
            kb.add_fact(f"meta_stats(prev={valid_prevalence_records},non_prev={flagged_non_prevalence},errata={len(flagged_errata_studies)})", source="CSV_v3")
    except FileNotFoundError:
        pass

    return kb


def run_demo() -> None:
    kb = build_myopia_domain_kb()
    print("=== DEMO 1: Vincoli d'integrita' (anti-mescolanza e sicurezza clinica) ===")
    c1 = kb.minimal_conflicts(["incluso_in_regressione_prevalenza", "metrica_incidenza"])
    print("Test OLSM (Zadnik 1999) in regressione prevalenza -> conflitto?", bool(c1), c1)

    c2 = kb.minimal_conflicts(["terapia_red_light_raccomandata", "aderisce_consenso_italiano_2026"])
    print("Test red-light therapy vs consenso italiano 2026 -> conflitto?", bool(c2), c2)

    print("\n=== DEMO 2: Diagnosi Abduttiva (AbD) su trend crescente di coorte ===")
    expl_1 = kb.abductive_explanations(["tendenza_crescente_coorte"])
    print("Osservando solo 'tendenza_crescente_coorte':")
    for h in sorted(expl_1, key=lambda s: sorted(s)):
        print("  - Spiegazione minimale:", sorted(h))

    expl_2 = kb.abductive_explanations(
        ["tendenza_crescente_coorte"],
        extra_observations=["misura_cicloplegica", "bassa_scolarita"],
    )
    print("Osservando anche 'misura_cicloplegica' e 'bassa_scolarita':")
    for h in sorted(expl_2, key=lambda s: sorted(s)):
        print("  - Spiegazione minimale:", sorted(h))

    print("\n=== DEMO 3: Diagnosi Abduttiva (AbD) con osservazioni multiple pediatriche ===")
    expl_3 = kb.abductive_explanations(
        ["rischio_insorgenza_giovanile", "progressione_post_2020_accelerata"],
        extra_observations=["molto_tempo_aperto"],
    )
    print("Goal: rischio_insorgenza_giovanile & progressione_post_2020_accelerata | obs: molto_tempo_aperto")
    for h in sorted(expl_3, key=lambda s: sorted(s)):
        print("  - Spiegazione minimale:", sorted(h))

    print("\n=== DEMO 4: Derivazione regole cliniche Delphi Italiano 2026 ===")
    exp_clin = kb.derive_bottom_up_explanations(["delta_se_ge_0_50_D_anno"])
    for target in ["indicazione_avvio_trattamento", "monitoraggio_semestrale_cicloplegico", "terapia_prima_linea_defocus_o_atropina"]:
        print(f"  - Derivato '{target}':", target in exp_clin, "da", [sorted(s) for s in exp_clin.get(target, set())])

    print("\n=== DEMO 5: Debugging di un falso positivo (Debug_false, Alg. 4.3) ===")
    buggy_kb = HornAbductiveKB()
    # Regola erronea intenzionale: confonde 'screen_time_elevato' con causa forte autonoma
    buggy_kb.add_fact("screen_time_elevato", source="observation")
    buggy_kb.add_rule("rischio_causale_confermato", ["screen_time_elevato"], source="BUGGY_RULE_vs_PMID_33909035")
    buggy_kb.add_rule("raccomanda_blocco_assoluto_schermi", ["rischio_causale_confermato"], source="policy")
    faulty = buggy_kb.debug_false_positive(
        false_goal="raccomanda_blocco_assoluto_schermi",
        oracle_true={"screen_time_elevato"},  # l'esperto conferma che screen_time_elevato e' vero, ma rischio_causale_confermato NO
    )
    print("Clausola difettosa individuata:", faulty)


if __name__ == "__main__":
    run_demo()
