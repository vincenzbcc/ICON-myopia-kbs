# Myopia-KBS — Knowledge-Based System per l'analisi storico-epidemiologica della miopia (1950–2026)

KBS integrato per il corso di **Ingegneria della Conoscenza** (UniBA).
Scopo esclusivamente didattico ed epidemiologico: **non sostituisce la diagnosi clinica**.

## Architettura (offline KB/BK vs online inferenza)

| Modulo | Argomento (programma) | Contenuto |
|---|---|---|
| M1 | Capp. 4–6 — Logica e KR | Ontologia OWL2 (`DOID:11830`, `MESH:D009216`), clausole di Horn con vincoli d'integrità, diagnosi abduttiva (`AbD`) con spiegazioni minimali, debugging KB (`Debug_false`) |
| M2 | Cap. 7 — Apprendimento supervisionato | Classificazione individuale su OLSM (Decision Tree, Logistic Regression, Random Forest, Gradient Boosting; baseline Zadnik 1999 `AUC 0.880/0.893`) + regressione temporale PubMed (split casuale vs cronologico) |
| M3 | Capp. 9–10 — Modelli probabilistici | Naive Bayes / TAN / Rete Bayesiana (BK-guidata vs appresa con Hill-Climbing + BIC) vs Logistic Regression, robustezza dati mancanti (0/20/40%), clustering k-Means vs GMM/EM |

## Struttura del repository

```text
myopia-kbs/
├── README.md
├── requirements.txt
├── data/
│   ├── raw/                 # dataset originali (OLSM, UCI Refractive Errors, export PubMed)
│   └── processed/           # pubmed_metadata_v2.csv, pubmed_studies_extracted_v3.csv
├── kb/
│   └── myopia_ontology.owl  # ontologia generata da src/build_myopia_ontology.py
├── src/
│   ├── build_myopia_ontology.py
│   ├── kb_horn_abd_engine.py
│   ├── kbs_pipeline.py      # integrazione end-to-end dei moduli
│   ├── ml_supervised/
│   │   └── train_evaluate.py          # Modulo 2: OLSM + regressione temporale
│   └── probabilistic/
│       └── bayesian_and_clustering.py # Modulo 3: BN, missingness, clustering
├── experiments/             # notebook/script dei singoli esperimenti (M2, M3)
├── results/                 # tabelle, figure, metriche prodotte
└── docs/
    ├── data_dictionary_v3.md
    └── Template_Doc_Progetto.docx (compilato)
```

## Setup

Prerequisiti: Python ≥ 3.10, **Java ≥ 11** (richiesto da HermiT via Owlready2), Protégé 5.5+ (validazione manuale).

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

## Esecuzione

I percorsi sono risolti automaticamente rispetto alla root del repository, quindi gli script funzionano da qualsiasi directory.

```bash
# Pipeline integrata: Modulo 1 + (opzionale) Moduli 2 e 3
python src/kbs_pipeline.py                 # solo Modulo 1 (offline KB -> online Horn/AbD)
python src/kbs_pipeline.py --skip-ontology
python src/kbs_pipeline.py --reasoner      # richiede Java per HermiT
python src/kbs_pipeline.py --ml            # Modulo 1 + Modulo 2
python src/kbs_pipeline.py --prob          # Modulo 1 + Modulo 3
python src/kbs_pipeline.py --all           # Modulo 1 + Modulo 2 + Modulo 3

# Singoli script
python src/build_myopia_ontology.py             # -> kb/myopia_ontology.owl
python src/kb_horn_abd_engine.py                # demo Horn + AbD + Debug_false
python src/ml_supervised/train_evaluate.py      # Modulo 2 -> results/module2_*
python src/probabilistic/bayesian_and_clustering.py  # Modulo 3 -> results/module3_*
```

Output atteso: `kb/myopia_ontology.owl` (14 studi, 49 osservazioni, 19 aree), `results/module1_validation.json`,
`results/module2_*` (EDA, CV/test, ROC, matrici di confusione, regressione temporale) e
`results/module3_*` (confronto BN, strutture, missingness, clustering e profili).

Nel Modulo 3 le metriche delle BN sono riportate sia con soglia di default `0.5` sia con
**soglia calibrata su 5-fold CV sul training set** (massimizzazione F1, senza usare il test set):
vedere `results/module3_bn_threshold_comparison.csv` e le colonne `*_calibrated` di
`results/module3_bn_comparison.csv` e `results/module3_missingness.csv`.

### Nota dataset
- OLSM individuale: scaricato via Kaggle API in `data/raw/olsm_individual.csv` (618 righe, 18 colonne).
- UCI "Refractive errors" (id 568): il download ufficiale non è disponibile in questo ambiente
  (endpoint ZIP/API `archive.ics.uci.edu` restituisce 404). Come consentito dalla specifica
  ("UCI Refractive errors e/o OLSM discretizzato"), il Modulo 3 usa OLSM discretizzato e simula
  il missingness sul test set (0/20/40%, 5 ripetizioni).

## Validazione ontologia in Protégé + HermiT

1. Aprire `kb/myopia_ontology.owl` in Protégé.
2. `Reasoner → HermiT → Start reasoner`.
3. Verificare che non compaiano classi insoddisfacibili (in rosso) e che la gerarchia inferita sia coerente con `DOID:11830` / `MESH:D009216`.
4. Salvare eventuali screenshot in `results/`.

## Riferimenti

Vedere `docs/` per il documento di progetto e la bibliografia numerata.
