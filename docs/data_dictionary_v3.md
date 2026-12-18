# Data Dictionary v3 — Archivio PubMed Miopia (1950–2026) — Fase 1 Completata (Abstract)

Tutti i **14 abstract** del nucleo iniziale PubMed (`pubmed_metadata_v2.csv`) sono stati letti direttamente dai file esportati (`abstract-21185080pm-set.txt` e `abstract-33275949pm-set.txt`). Questo file documenta la versione **v3**, pronta per la **Fase 2 (Costruzione KB: OWL + Clausole di Horn / AbD)**.

## 1. File dell'archivio Fase 1
- **`pubmed_metadata_v2.csv`** (14 righe × 16 colonne): anagrafica bibliografica pulita, deduplicata e arricchita con `Erratum_Ref`, `Has_Erratum` (`3/14` studi hanno errata pubblicati!) e `Abstract_Verified` (`14/14 = True`).
- **`pubmed_studies_extracted_v3.csv`** (49 righe × 23 colonne): fatti epidemiologici, sottogruppi demografici/metodologici, standard clinici, criteri di trattamento e note di qualità estratti dai 14 studi. Rispetto alla v2 (`33 × 23`), sono state aggiunte **16 righe di sottogruppo** (`Liang 2025`: 5; `Williams 2015`: 3; `Moreira-Rosário 2025`: 3; `Martinez-Perez 2026`: 5).

## 2. Distribuzione di `Metric_Type` (49 righe)
| `Metric_Type` | Righe | Uso corretto nel KBS |
| :--- | :---: | :--- |
| `prevalence` | 43 | Tutte con `Prevalence_Pct` numerico; per la regressione storica filtrare ulteriormente per `Subgroup_Label`, `Data_Kind` (`observed*` vs `projected` vs `cohort_reconstructed`), `Age_Group`, `Myopia_Threshold_D` e `Cycloplegia`. |
| `incidence_and_prediction` | 1 | `Zadnik 1999` (`OLSM`, `45/554 = 8.12%` incidenza cumulativa; benchmark `AUC=0.880 / 0.893`). **Non** mescolare con la prevalenza! |
| `vision_impairment_burden` | 1 | `GBD 2019` (`PMID 33275949`): deficit visivo evitabile in adulti ≥50 anni (per 1000 abitanti e milioni di casi MSVI/cecità). **Non** mescolare con `%` miopia! |
| `projection_and_overview` | 1 | `Arnoldi 2024` (`PMID 39882636`): stima 2050 citata (`50%` miopia, `~10%` elevata) basata su modelli 2016 pre-COVID. |
| `definition` | 1 | `Flitcroft 2019` (`IMI`): tassonomia e soglie standard (`≤ -0.50 D` miopia, `≤ -6.00 D` elevata, miopia patologica strutturale). |
| `risk_factor_review` | 1 | `Morgan 2021` (`IMI`): gerarchia causale (istruzione: *Mendelian randomization*; tempo all'aperto: *RCT* protettivo; *near work* e *screen time*: deboli/inconsistenti). |
| `clinical_consensus` | 1 | `Schiavetti 2026` (Delphi italiano): regole operative (`≥0.50 D/anno` e/o `≥0.20 mm/anno`, monitoraggio ogni 6 mesi in cicloplegia, screening a 3 anni, lenti defocus e atropina basso dosaggio, **non** raccomandare *red-light therapy*). |

## 3. Anomalie di qualità dati ed Errata Corrige rilevati (ottimi per *Decisioni di Progetto*)
1. **3 studi con Erratum/Correction pubblicato su PubMed (`Has_Erratum == True`):**
   - `PMID 33275949` (`GBD 2019`): *Lancet Glob Health.* 2021 Apr;9(4):e408 (`doi:10.1016/S2214-109X(21)00050-4`).
   - `PMID 30817826` (`Flitcroft 2019`): *Invest Ophthalmol Vis Sci.* 2024 Nov 4;65(13):19 (`doi:10.1167/iovs.65.13.19`).
   - `PMID 41420781` (`Martinez-Perez 2026`): *Graefes Arch Clin Exp Ophthalmol.* 2026 Oct;264(10):3269-3270 (`doi:10.1007/s00417-026-07236-x`).
2. **Refuso numerico nell'abstract di `GBD 2019` (`PMID 33275949`):** l'abstract stampa *"2019 prevalence 9·58 cases per 1000 people [95% IU 8·51 to 10·8], 2010 prevalence 96·0 cases per 1000 people"* con variazione `-0.2%`. Matematicamente `96.0 × (1 - 0.002) = 95.81`: si tratta quasi certamente di uno slittamento di virgola per **95.8/1000** (e `"9% IU"` per `"95% UI"`). Verificare sull'erratum/full text `PMC7820391`.
3. **Anomalia nell'IC di `Rahi 2011` (`PMID 21185080`):** l'abstract stampa `49%; 95% CI, 48.8-50.8`, ma l'estremo inferiore `48.8` coincide con la stima puntuale `1214/2487 = 48.81%` (Wald non pesato ≈ `46.85-50.78%`). Verificare sul full text.
4. **Confrontabilità di soglie e protocolli:**
   - `Holden 2016` definisce miopia elevata `≤ -5.00 D`, mentre `Flitcroft 2019 (IMI)`, `Rahi 2011`, `Cumberland 2022` e `Martinez-Perez 2026` usano `≤ -6.00 D`.
   - `Moreira-Rosário 2025` dimostra uno scarto di `+12.3 pp` (`31.2%` non cicloplegico vs `18.9%` cicloplegico, rapporto `1.65×`).
5. **Celle `[DA VERIFICARE]` residue:** **62 celle** (su **8 PMID**; **11/49 righe** già completamente chiuse). Quasi tutte riguardano metadati presenti *solo* nei full text o nelle tabelle supplementari (es. `Sample_Size` di `Vitale 2009`, soglia esatta e periodo degli studi inclusi in `Liang 2025`, `Moreira-Rosário 2025` e `Martinez-Perez 2026`, bande quinquennali `1939–1970` in `PMC8769366`, serie storica dal 1950 in `Arnoldi 2024`, `High_Myopia_Pct` di `Rahi 2011` e `Cumberland 2022`).

## 4. Prontezza per Fase 2 (KB) e Fase 3 (ML / Reti Bayesiane)
- **Fase 2 (Subito eseguibile):**
  - `build_myopia_ontology.py` (Owlready2 -> `myopia_ontology.owl`) e `myopia_ontology_snapshot.ttl` (OWL2/Turtle apribile direttamente in Protégé).
  - `kb_horn_abd_engine.py` (Python puro: clausole definite, vincoli d'integrità `false <- ...`, diagnosi abduttiva `AbD` con spiegazioni minimali e debugging `Debug_false`).
- **Fase 3 (Da collegare ai dataset individuali esterni):**
  - **Kaggle `OLSM`** (`mscgeorges/myopia-study`) → Modulo 2 (confronto classificatori vs baseline `Zadnik 1999`: `AUC = 0.880 / 0.893`).
  - **UCI `Refractive errors`** (`doi:10.24432/C59C8H`) → Modulo 3 (NB / TAN / BN guidata dalla BK di `Morgan 2021` + test dati mancanti + k-Means/EM).
