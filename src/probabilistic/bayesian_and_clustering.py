"""Modulo 3 - Apprendimento probabilistico e clustering.

Esperimento 3a: reti bayesiane (Naive Bayes, TAN, BN guidata dalla KB,
BN appresa con Hill-Climbing + BIC) vs regressione logistica sul dataset
OLSM discretizzato.

Esperimento 3b: robustezza ai valori mancanti (0%, 20%, 40% delle feature
mascherate sul test set) per NB / BN vs Logistic Regression.

Esperimento 3c: clustering k-Means (scelta k con gomito e silhouette) vs
Gaussian Mixture / EM (scelta k con BIC), profili dei cluster e ARI.

Nota dataset: il download ufficiale UCI "Refractive errors" (id 568) non e'
disponibile nell'ambiente (endpoint ZIP 404). Come consentito dalla specifica
("UCI Refractive errors e/o OLSM discretizzato") si usa OLSM discretizzato e
si simula il missingness sul test set.

Tutti i risultati (tabelle CSV e figure PNG) vengono salvati in results/.
"""
from __future__ import annotations

import json
import warnings
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import networkx as nx
import numpy as np
import pandas as pd
import seaborn as sns
from pgmpy.estimators import BIC, BayesianEstimator, HillClimbSearch
from pgmpy.inference import VariableElimination
from pgmpy.models import DiscreteBayesianNetwork
from sklearn.base import clone
from sklearn.cluster import KMeans
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    adjusted_rand_score,
    f1_score,
    log_loss,
    precision_score,
    recall_score,
    roc_auc_score,
    silhouette_score,
)
from sklearn.mixture import GaussianMixture
from sklearn.model_selection import StratifiedKFold, train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

warnings.filterwarnings("ignore")

ROOT = Path(__file__).resolve().parents[2]
RESULTS = ROOT / "results"
RESULTS.mkdir(exist_ok=True)
OLSM_PATH = ROOT / "data" / "raw" / "olsm_individual.csv"
RANDOM_STATE = 42
TARGET = "MYOPIC"
FEATURES = [
    "AGE",
    "GENDER",
    "SPHEQ_low",
    "AL_high",
    "SPORTHR_low",
    "DIOPTERHR_high",
    "TVHR_high",
    "STUDYHR_high",
    "MOMMY",
    "DADMY",
]


def discretize_olsm() -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    raw = pd.read_csv(OLSM_PATH, sep=";")
    data = pd.DataFrame(index=raw.index)
    data["AGE"] = (raw["AGE"] >= 7).astype(int).astype(str)
    data["GENDER"] = raw["GENDER"].astype(int).astype(str)
    data["SPHEQ_low"] = (raw["SPHEQ"] < 0.75).astype(int).astype(str)
    al_med = float(raw["AL"].median())
    data["AL_high"] = (raw["AL"] >= al_med).astype(int).astype(str)
    sport_med = float(raw["SPORTHR"].median())
    data["SPORTHR_low"] = (raw["SPORTHR"] < sport_med).astype(int).astype(str)
    diopter_med = float(raw["DIOPTERHR"].median())
    data["DIOPTERHR_high"] = (raw["DIOPTERHR"] > diopter_med).astype(int).astype(str)
    tv_med = float(raw["TVHR"].median())
    data["TVHR_high"] = (raw["TVHR"] > tv_med).astype(int).astype(str)
    study_med = float(raw["STUDYHR"].median())
    data["STUDYHR_high"] = (raw["STUDYHR"] > study_med).astype(int).astype(str)
    data["MOMMY"] = raw["MOMMY"].astype(int).astype(str)
    data["DADMY"] = raw["DADMY"].astype(int).astype(str)
    data[TARGET] = raw["MYOPIC"].astype(int).astype(str)

    meta = {
        "source_dataset": "OLSM (Kaggle: mscgeorges/myopia-study)",
        "n_rows": int(len(raw)),
        "features": FEATURES,
        "target": TARGET,
        "target_state_myopic": "1",
        "state_labels": {"0": "no / basso", "1": "si / alto"},
        "thresholds": {
            "AGE": {"rule": ">= 7 anni", "value": 7},
            "SPHEQ_low": {"rule": "< 0.75 D", "value": 0.75},
            "AL_high": {"rule": ">= mediana", "value": al_med},
            "SPORTHR_low": {
                "rule": "< mediana (basso tempo all'aperto)",
                "value": sport_med,
            },
            "DIOPTERHR_high": {
                "rule": "> mediana (elevato nearwork/studio)",
                "value": diopter_med,
            },
            "TVHR_high": {"rule": "> mediana (elevato screen time)", "value": tv_med},
            "STUDYHR_high": {
                "rule": "> mediana (proxy educazione/studio intenso)",
                "value": study_med,
            },
        },
        "myopic_prevalence_pct": round(100 * float((raw["MYOPIC"] == 1).mean()), 2),
    }
    return data, raw, meta


def _kb_edges() -> list[tuple[str, str]]:
    """DAG causale guidato dalla gerarchia IMI (Morgan 2021, PMID 33909035).

    I fattori diretti della miopia sono limitati a 6 (SPHEQ, AL, outdoor,
    nearwork, miopia materna/paterna) per contenere la CPT del target
    (2^6 configurazioni) data la numerosita' di OLSM (n=618).
    """
    return [
        ("AGE", "SPHEQ_low"),
        ("AGE", "AL_high"),
        ("GENDER", "SPORTHR_low"),
        ("GENDER", "TVHR_high"),
        ("TVHR_high", "DIOPTERHR_high"),
        ("STUDYHR_high", "DIOPTERHR_high"),
        ("MOMMY", TARGET),
        ("DADMY", TARGET),
        ("SPORTHR_low", TARGET),
        ("DIOPTERHR_high", TARGET),
        ("SPHEQ_low", TARGET),
        ("AL_high", TARGET),
    ]


def _nb_edges() -> list[tuple[str, str]]:
    return [(TARGET, f) for f in FEATURES]


def _mi(x: pd.Series, y: pd.Series) -> float:
    ct = pd.crosstab(x, y, normalize=True)
    px = ct.sum(axis=1).values[:, None]
    py = ct.sum(axis=0).values[None, :]
    vals = ct.values
    nz = vals > 0
    return float(np.sum(vals[nz] * np.log(vals[nz] / (px * py)[nz])))


def _cmi(x: pd.Series, y: pd.Series, c: pd.Series) -> float:
    df = pd.DataFrame({"x": x.values, "y": y.values, "c": c.values})
    p_c = df["c"].value_counts(normalize=True)
    p_xc = df.groupby(["c", "x"]).size() / len(df)
    p_yc = df.groupby(["c", "y"]).size() / len(df)
    p_xyc = df.groupby(["c", "x", "y"]).size() / len(df)
    total = 0.0
    for (cv, xv, yv), p in p_xyc.items():
        p_cond_xy = p / p_c[cv]
        p_cond_x = p_xc[(cv, xv)] / p_c[cv]
        p_cond_y = p_yc[(cv, yv)] / p_c[cv]
        total += p * np.log(p_cond_xy / (p_cond_x * p_cond_y))
    return float(total)


def _tan_edges(train_df: pd.DataFrame) -> list[tuple[str, str]]:
    graph = nx.Graph()
    for i, a in enumerate(FEATURES):
        for b in FEATURES[i + 1 :]:
            graph.add_edge(a, b, weight=_cmi(train_df[a], train_df[b], train_df[TARGET]))
    tree = nx.maximum_spanning_tree(graph)
    root = max(FEATURES, key=lambda f: _mi(train_df[f], train_df[TARGET]))
    edges = [(TARGET, f) for f in FEATURES]
    edges.extend(tuple(e) for e in nx.bfs_edges(tree, root))
    return edges


def _fit_bn(edges: list[tuple[str, str]], train_df: pd.DataFrame) -> DiscreteBayesianNetwork:
    model = DiscreteBayesianNetwork(edges)
    est = BayesianEstimator(model, train_df)
    cpds = est.get_parameters(prior_type="BDeu", equivalent_sample_size=5)
    model.add_cpds(*cpds)
    if not model.check_model():
        raise RuntimeError(f"Modello BN non valido: {edges}")
    return model


def _free_params(model: DiscreteBayesianNetwork) -> int:
    total = 0
    for cpd in model.get_cpds():
        node_card = len(cpd.state_names[cpd.variable])
        parent_card = int(np.prod([len(cpd.state_names[p]) for p in cpd.variables[1:]]))
        total += parent_card * (node_card - 1)
    return total


def _log_likelihood(model: DiscreteBayesianNetwork, df: pd.DataFrame) -> float:
    prepared = {}
    for cpd in model.get_cpds():
        variables = cpd.variables
        card = [len(cpd.state_names[v]) for v in variables]
        arr = np.asarray(cpd.values).reshape(card)
        maps = [
            {str(s): i for i, s in enumerate(cpd.state_names[v])} for v in variables
        ]
        prepared[cpd.variable] = (variables, arr, maps)
    total = 0.0
    for _, row in df.iterrows():
        for variables, arr, maps in prepared.values():
            idx = tuple(maps[k][str(row[v])] for k, v in enumerate(variables))
            total += np.log(max(float(arr[idx]), 1e-300))
    return float(total)


def _predict_bn_proba(
    model: DiscreteBayesianNetwork, df: pd.DataFrame
) -> np.ndarray:
    infer = VariableElimination(model)
    target_states = [str(s) for s in model.get_cpds(TARGET).state_names[TARGET]]
    idx_one = target_states.index("1")
    probs = []
    for _, row in df.iterrows():
        evidence = {
            f: str(row[f])
            for f in FEATURES
            if pd.notna(row[f])
        }
        q = infer.query([TARGET], evidence=evidence, show_progress=False)
        probs.append(float(q.values[idx_one]))
    return np.clip(np.asarray(probs), 1e-4, 1 - 1e-4)


def _bn_metrics(y_true: np.ndarray, y_prob: np.ndarray, threshold: float = 0.5) -> dict:
    y_pred = (y_prob >= threshold).astype(int)
    return {
        "accuracy": accuracy_score(y_true, y_pred),
        "precision": precision_score(y_true, y_pred, zero_division=0),
        "recall": recall_score(y_true, y_pred, zero_division=0),
        "f1": f1_score(y_true, y_pred, zero_division=0),
        "roc_auc": roc_auc_score(y_true, y_prob),
        "log_loss": log_loss(y_true, np.clip(y_prob, 1e-6, 1 - 1e-6), labels=[0, 1]),
    }


def _best_threshold(y_true: np.ndarray, probs: np.ndarray) -> tuple[float, float]:
    """Soglia che massimizza F1 (tie-break su accuracy), scelta senza test set."""
    grid = np.unique(
        np.concatenate([np.round(np.arange(0.01, 1.0, 0.01), 2), np.round(probs, 4)])
    )
    best_t, best_f1, best_acc = 0.5, -1.0, -1.0
    for t in grid:
        pred = (probs >= t).astype(int)
        f1 = f1_score(y_true, pred, zero_division=0)
        acc = accuracy_score(y_true, pred)
        if f1 > best_f1 + 1e-12 or (abs(f1 - best_f1) <= 1e-12 and acc > best_acc):
            best_t, best_f1, best_acc = float(t), float(f1), float(acc)
    return best_t, best_f1


def _cv_threshold_bn(
    edges: list[tuple[str, str]], train_df: pd.DataFrame, n_splits: int = 5
) -> tuple[float, float]:
    skf = StratifiedKFold(n_splits=n_splits, shuffle=True, random_state=RANDOM_STATE)
    y_train = train_df[TARGET].astype(int).values
    oof = np.zeros(len(train_df))
    for tr_idx, va_idx in skf.split(train_df, y_train):
        fold_train = train_df.iloc[tr_idx].reset_index(drop=True)
        fold_valid = train_df.iloc[va_idx].reset_index(drop=True)
        fold_model = _fit_bn(edges, fold_train)
        oof[va_idx] = _predict_bn_proba(fold_model, fold_valid)
    return _best_threshold(y_train, oof)


def _cv_threshold_lr(
    lr_pipeline: Pipeline, train_num: pd.DataFrame, y_train: np.ndarray, n_splits: int = 5
) -> tuple[float, float]:
    skf = StratifiedKFold(n_splits=n_splits, shuffle=True, random_state=RANDOM_STATE)
    oof = np.zeros(len(train_num))
    for tr_idx, va_idx in skf.split(train_num, y_train):
        fold_model = clone(lr_pipeline)
        fold_model.fit(train_num.iloc[tr_idx], y_train[tr_idx])
        oof[va_idx] = fold_model.predict_proba(train_num.iloc[va_idx])[:, 1]
    return _best_threshold(y_train, oof)


def _draw_dag(edges: list[tuple[str, str]], ax, title: str) -> None:
    g = nx.DiGraph()
    g.add_nodes_from(FEATURES + [TARGET])
    g.add_edges_from(edges)
    pos = nx.spring_layout(g, seed=RANDOM_STATE, k=0.9)
    colors = ["#d62728" if n == TARGET else "#1f77b4" for n in g.nodes()]
    nx.draw_networkx(
        g,
        pos=pos,
        ax=ax,
        node_color=colors,
        node_size=900,
        font_size=6,
        font_color="white",
        arrows=True,
        arrowsize=10,
        width=1.0,
    )
    ax.set_title(title, fontsize=9)
    ax.axis("off")


def experiment_bn() -> dict:
    data, raw, meta = discretize_olsm()
    with open(RESULTS / "module3_discretization.json", "w", encoding="utf-8") as fh:
        json.dump(meta, fh, indent=2, ensure_ascii=False)
    print(
        f"[3a] OLSM discretizzato: {len(data)} righe, {len(FEATURES)} feature binarie, "
        f"prevalenza miopia={meta['myopic_prevalence_pct']}%"
    )

    train_df, test_df = train_test_split(
        data, test_size=0.2, stratify=data[TARGET], random_state=RANDOM_STATE
    )
    train_df = train_df.reset_index(drop=True)
    test_df = test_df.reset_index(drop=True)
    y_test = test_df[TARGET].astype(int).values

    structures = {
        "NaiveBayes": _nb_edges(),
        "TAN": _tan_edges(train_df),
        "BN_KB": _kb_edges(),
    }
    hc = HillClimbSearch(train_df)
    learned_dag = hc.estimate(
        scoring_method=BIC(train_df), max_indegree=3, show_progress=False, max_iter=1000
    )
    structures["BN_HillClimb_BIC"] = list(learned_dag.edges())

    y_train = train_df[TARGET].astype(int).values
    fitted = {}
    rows = []
    threshold_rows = []
    thresholds = {}
    edges_out = {}
    pred_df = pd.DataFrame({"y_true": y_test})

    def _append_threshold_rows(name: str, metrics_default: dict, metrics_cal: dict, thr: float):
        threshold_rows.append(
            {
                "model": name,
                "threshold_rule": "default_0.5",
                "threshold": 0.5,
                "accuracy": metrics_default["accuracy"],
                "precision": metrics_default["precision"],
                "recall": metrics_default["recall"],
                "f1": metrics_default["f1"],
            }
        )
        threshold_rows.append(
            {
                "model": name,
                "threshold_rule": "calibrated_cv_f1",
                "threshold": thr,
                "accuracy": metrics_cal["accuracy"],
                "precision": metrics_cal["precision"],
                "recall": metrics_cal["recall"],
                "f1": metrics_cal["f1"],
            }
        )

    for name, edges in structures.items():
        model = _fit_bn(edges, train_df)
        fitted[name] = model
        edges_out[name] = {
            "n_nodes": len(model.nodes()),
            "n_edges": len(edges),
            "edges": [list(e) for e in edges],
        }
        probs = _predict_bn_proba(model, test_df)
        pred_df[name] = probs
        metrics = _bn_metrics(y_test, probs, threshold=0.5)
        thr, cv_f1 = _cv_threshold_bn(edges, train_df)
        thresholds[name] = thr
        metrics_cal = _bn_metrics(y_test, probs, threshold=thr)
        ll_train = _log_likelihood(model, train_df)
        ll_test = _log_likelihood(model, test_df)
        k_params = _free_params(model)
        bic_train = ll_train - 0.5 * k_params * np.log(len(train_df))
        rows.append(
            {
                "model": name,
                "n_edges": len(edges),
                "free_params": k_params,
                "log_likelihood_train": ll_train,
                "log_likelihood_test_per_sample": ll_test / len(test_df),
                "bic_train": bic_train,
                "accuracy": metrics["accuracy"],
                "precision": metrics["precision"],
                "recall": metrics["recall"],
                "f1": metrics["f1"],
                "roc_auc": metrics["roc_auc"],
                "log_loss": metrics["log_loss"],
                "threshold_cv": thr,
                "cv_f1_at_threshold": cv_f1,
                "accuracy_calibrated": metrics_cal["accuracy"],
                "precision_calibrated": metrics_cal["precision"],
                "recall_calibrated": metrics_cal["recall"],
                "f1_calibrated": metrics_cal["f1"],
            }
        )
        _append_threshold_rows(name, metrics, metrics_cal, thr)
        print(
            f"[3a] {name}: edges={len(edges)}, params={k_params}, "
            f"acc={metrics['accuracy']:.3f}, logloss={metrics['log_loss']:.3f}, "
            f"roc_auc={metrics['roc_auc']:.3f}, BIC_train={bic_train:.1f} | "
            f"thr_cv={thr:.2f} -> F1={metrics_cal['f1']:.3f}, "
            f"recall={metrics_cal['recall']:.3f}"
        )

    train_num = train_df[FEATURES].astype(float)
    test_num = test_df[FEATURES].astype(float)
    lr = Pipeline(
        [
            ("imputer", SimpleImputer(strategy="median")),
            ("scaler", StandardScaler()),
            (
                "clf",
                LogisticRegression(
                    C=1.0, class_weight="balanced", max_iter=2000, random_state=RANDOM_STATE
                ),
            ),
        ]
    )
    lr.fit(train_num, y_train)
    lr_prob = lr.predict_proba(test_num)[:, 1]
    pred_df["LogisticRegression"] = lr_prob
    lr_metrics = _bn_metrics(y_test, lr_prob, threshold=0.5)
    lr_thr, lr_cv_f1 = _cv_threshold_lr(lr, train_num, y_train)
    thresholds["LogisticRegression"] = lr_thr
    lr_metrics_cal = _bn_metrics(y_test, lr_prob, threshold=lr_thr)
    lr_params = int(len(FEATURES) + 1)
    rows.append(
        {
            "model": "LogisticRegression",
            "n_edges": 0,
            "free_params": lr_params,
            "log_likelihood_train": np.nan,
            "log_likelihood_test_per_sample": np.nan,
            "bic_train": np.nan,
            "accuracy": lr_metrics["accuracy"],
            "precision": lr_metrics["precision"],
            "recall": lr_metrics["recall"],
            "f1": lr_metrics["f1"],
            "roc_auc": lr_metrics["roc_auc"],
            "log_loss": lr_metrics["log_loss"],
            "threshold_cv": lr_thr,
            "cv_f1_at_threshold": lr_cv_f1,
            "accuracy_calibrated": lr_metrics_cal["accuracy"],
            "precision_calibrated": lr_metrics_cal["precision"],
            "recall_calibrated": lr_metrics_cal["recall"],
            "f1_calibrated": lr_metrics_cal["f1"],
        }
    )
    _append_threshold_rows("LogisticRegression", lr_metrics, lr_metrics_cal, lr_thr)
    print(
        f"[3a] LogisticRegression: acc={lr_metrics['accuracy']:.3f}, "
        f"logloss={lr_metrics['log_loss']:.3f}, roc_auc={lr_metrics['roc_auc']:.3f} | "
        f"thr_cv={lr_thr:.2f} -> F1={lr_metrics_cal['f1']:.3f}, "
        f"recall={lr_metrics_cal['recall']:.3f}"
    )

    comp_df = pd.DataFrame(rows)
    comp_df.to_csv(RESULTS / "module3_bn_comparison.csv", index=False)
    pd.DataFrame(threshold_rows).to_csv(
        RESULTS / "module3_bn_threshold_comparison.csv", index=False
    )
    pred_df.to_csv(RESULTS / "module3_bn_test_predictions.csv", index=False)
    with open(RESULTS / "module3_bn_structures.json", "w", encoding="utf-8") as fh:
        json.dump(edges_out, fh, indent=2, ensure_ascii=False)

    fig, axes = plt.subplots(2, 2, figsize=(13, 9))
    for ax, (name, edges) in zip(axes.ravel(), structures.items()):
        _draw_dag(edges, ax, f"{name} ({len(edges)} archi)")
    fig.suptitle("Modulo 3a - Strutture delle reti bayesiane (OLSM discretizzato)")
    fig.tight_layout()
    fig.savefig(RESULTS / "module3_bn_structures.png", dpi=150)
    plt.close(fig)

    return {
        "meta": meta,
        "train_df": train_df,
        "test_df": test_df,
        "y_test": y_test,
        "fitted": fitted,
        "lr": lr,
        "thresholds": thresholds,
        "comparison": comp_df,
        "test_num": test_num,
    }


def experiment_missingness(ctx: dict) -> pd.DataFrame:
    y_test = ctx["y_test"]
    test_df = ctx["test_df"]
    test_num = ctx["test_num"]
    models_bn = [m for m in ["NaiveBayes", "TAN", "BN_KB"] if m in ctx["fitted"]]
    thresholds = ctx["thresholds"]
    missing_rates = [0.0, 0.2, 0.4]
    n_repeats = 5
    rows = []

    for rate in missing_rates:
        for rep in range(1 if rate == 0 else n_repeats):
            rng = np.random.default_rng(RANDOM_STATE + rep)
            mask = rng.random(test_df[FEATURES].shape) < rate
            bn_arr = test_df[FEATURES].astype(object).to_numpy(copy=True)
            bn_arr[mask] = np.nan
            bn_df = pd.DataFrame(bn_arr, columns=FEATURES)
            lr_arr = test_num.astype(float).to_numpy(copy=True)
            lr_arr[mask] = np.nan
            lr_df = pd.DataFrame(lr_arr, columns=FEATURES)
            lr_prob = ctx["lr"].predict_proba(lr_df)[:, 1]
            lr_m = _bn_metrics(y_test, lr_prob, threshold=0.5)
            lr_m_cal = _bn_metrics(y_test, lr_prob, threshold=thresholds["LogisticRegression"])
            rows.append(
                {
                    "model": "LogisticRegression",
                    "missing_rate": rate,
                    "accuracy": lr_m["accuracy"],
                    "log_loss": lr_m["log_loss"],
                    "f1": lr_m["f1"],
                    "accuracy_calibrated": lr_m_cal["accuracy"],
                    "recall_calibrated": lr_m_cal["recall"],
                    "f1_calibrated": lr_m_cal["f1"],
                }
            )
            for name in models_bn:
                probs = _predict_bn_proba(ctx["fitted"][name], bn_df)
                m = _bn_metrics(y_test, probs, threshold=0.5)
                m_cal = _bn_metrics(y_test, probs, threshold=thresholds[name])
                rows.append(
                    {
                        "model": name,
                        "missing_rate": rate,
                        "accuracy": m["accuracy"],
                        "log_loss": m["log_loss"],
                        "f1": m["f1"],
                        "accuracy_calibrated": m_cal["accuracy"],
                        "recall_calibrated": m_cal["recall"],
                        "f1_calibrated": m_cal["f1"],
                    }
                )
        print(f"[3b] Missing rate {int(rate * 100)}% completato")

    raw_rows = pd.DataFrame(rows)
    agg = (
        raw_rows.groupby(["model", "missing_rate"], as_index=False)
        .agg(
            accuracy_mean=("accuracy", "mean"),
            accuracy_std=("accuracy", "std"),
            log_loss_mean=("log_loss", "mean"),
            log_loss_std=("log_loss", "std"),
            f1_mean=("f1", "mean"),
            f1_std=("f1", "std"),
            accuracy_calibrated_mean=("accuracy_calibrated", "mean"),
            accuracy_calibrated_std=("accuracy_calibrated", "std"),
            recall_calibrated_mean=("recall_calibrated", "mean"),
            recall_calibrated_std=("recall_calibrated", "std"),
            f1_calibrated_mean=("f1_calibrated", "mean"),
            f1_calibrated_std=("f1_calibrated", "std"),
            n_repeats=("accuracy", "size"),
        )
        .fillna(0.0)
    )
    agg.to_csv(RESULTS / "module3_missingness.csv", index=False)
    print(agg.round(3).to_string(index=False))

    sns.set_style("whitegrid")
    fig, axes = plt.subplots(1, 3, figsize=(16, 4.5))
    for model_name, group in agg.groupby("model"):
        group = group.sort_values("missing_rate")
        axes[0].plot(
            group["missing_rate"] * 100,
            group["accuracy_mean"],
            marker="o",
            label=model_name,
        )
        axes[1].plot(
            group["missing_rate"] * 100,
            group["log_loss_mean"],
            marker="o",
            label=model_name,
        )
        axes[2].plot(
            group["missing_rate"] * 100,
            group["f1_calibrated_mean"],
            marker="o",
            label=model_name,
        )
    axes[0].set_title("Accuracy vs missing rate (soglia 0.5)")
    axes[0].set_xlabel("% feature mancanti sul test set")
    axes[0].set_ylabel("Accuracy")
    axes[1].set_title("Log-Loss vs missing rate")
    axes[1].set_xlabel("% feature mancanti sul test set")
    axes[1].set_ylabel("Log-Loss")
    axes[2].set_title("F1 vs missing rate (soglia calibrata su CV)")
    axes[2].set_xlabel("% feature mancanti sul test set")
    axes[2].set_ylabel("F1")
    for ax in axes:
        ax.set_xticks([0, 20, 40])
        ax.legend(fontsize=8)
    fig.suptitle("Modulo 3b - Robustezza ai valori mancanti (NB/BN vs Logistic Regression)")
    fig.tight_layout()
    fig.savefig(RESULTS / "module3_missingness_curve.png", dpi=150)
    plt.close(fig)
    return agg


def experiment_clustering() -> dict:
    raw = pd.read_csv(OLSM_PATH, sep=";")
    cluster_features = [
        c
        for c in raw.columns
        if c not in ("ID", "MYOPIC", "STUDYYEAR")
    ]
    X = raw[cluster_features].astype(float).values
    scaler = StandardScaler()
    Xs = scaler.fit_transform(X)
    y_myopic = raw["MYOPIC"].astype(int).values

    k_values = list(range(2, 11))
    km_rows = []
    for k in k_values:
        km = KMeans(n_clusters=k, n_init=10, random_state=RANDOM_STATE)
        labels = km.fit_predict(Xs)
        km_rows.append(
            {
                "k": k,
                "inertia": float(km.inertia_),
                "silhouette": float(silhouette_score(Xs, labels)),
            }
        )
    km_df = pd.DataFrame(km_rows)
    km_df.to_csv(RESULTS / "module3_kmeans_selection.csv", index=False)
    best_km_k = int(km_df.loc[km_df["silhouette"].idxmax(), "k"])

    gmm_rows = []
    for k in k_values:
        gmm = GaussianMixture(
            n_components=k,
            covariance_type="diag",
            n_init=10,
            max_iter=500,
            reg_covar=1e-3,
            random_state=RANDOM_STATE,
        )
        labels = gmm.fit_predict(Xs)
        gmm_rows.append(
            {
                "k": k,
                "bic": float(gmm.bic(Xs)),
                "aic": float(gmm.aic(Xs)),
                "silhouette": float(silhouette_score(Xs, labels)),
            }
        )
    gmm_df = pd.DataFrame(gmm_rows)
    gmm_df.to_csv(RESULTS / "module3_gmm_selection.csv", index=False)
    best_gmm_k = int(gmm_df.loc[gmm_df["bic"].idxmin(), "k"])

    km_final = KMeans(n_clusters=best_km_k, n_init=10, random_state=RANDOM_STATE)
    km_labels = km_final.fit_predict(Xs)
    gmm_final = GaussianMixture(
        n_components=best_gmm_k,
        covariance_type="diag",
        n_init=10,
        max_iter=500,
        reg_covar=1e-3,
        random_state=RANDOM_STATE,
    )
    gmm_labels = gmm_final.fit_predict(Xs)
    ari = float(adjusted_rand_score(km_labels, gmm_labels))

    profile_df = raw[cluster_features].copy()
    profile_df["MYOPIC"] = y_myopic
    profile_df["cluster_kmeans"] = km_labels
    profile_df["cluster_gmm"] = gmm_labels
    km_profile = (
        profile_df.groupby("cluster_kmeans")
        .mean(numeric_only=True)
        .round(3)
        .reset_index()
        .rename(columns={"cluster_kmeans": "cluster"})
    )
    km_profile.insert(1, "method", "KMeans")
    km_profile.insert(2, "n_samples", profile_df.groupby("cluster_kmeans").size().values)
    gmm_profile = (
        profile_df.groupby("cluster_gmm")
        .mean(numeric_only=True)
        .round(3)
        .reset_index()
        .rename(columns={"cluster_gmm": "cluster"})
    )
    gmm_profile.insert(1, "method", "GMM")
    gmm_profile.insert(2, "n_samples", profile_df.groupby("cluster_gmm").size().values)
    profile_out = pd.concat([km_profile, gmm_profile], ignore_index=True)
    profile_out.to_csv(RESULTS / "module3_cluster_profiles.csv", index=False)

    summary = {
        "n_samples": int(len(raw)),
        "cluster_features": cluster_features,
        "kmeans_best_k_silhouette": best_km_k,
        "kmeans_best_silhouette": float(km_df["silhouette"].max()),
        "kmeans_inertia_at_best_k": float(km_df.loc[km_df["k"] == best_km_k, "inertia"].iloc[0]),
        "kmeans_cluster_sizes": {
            str(k): int(v) for k, v in pd.Series(km_labels).value_counts().sort_index().items()
        },
        "kmeans_myopic_pct_per_cluster": {
            str(k): round(100 * float(v), 2)
            for k, v in profile_df.groupby("cluster_kmeans")["MYOPIC"].mean().items()
        },
        "gmm_best_k_bic": best_gmm_k,
        "gmm_best_bic": float(gmm_df["bic"].min()),
        "gmm_cluster_sizes": {
            str(k): int(v) for k, v in pd.Series(gmm_labels).value_counts().sort_index().items()
        },
        "ari_kmeans_vs_gmm": ari,
    }
    with open(RESULTS / "module3_clustering_summary.json", "w", encoding="utf-8") as fh:
        json.dump(summary, fh, indent=2, ensure_ascii=False)
    print(
        f"[3c] k-Means best k={best_km_k} (silhouette={summary['kmeans_best_silhouette']:.3f}); "
        f"GMM best k={best_gmm_k} (BIC={summary['gmm_best_bic']:.1f}); ARI={ari:.3f}"
    )

    sns.set_style("whitegrid")
    fig, axes = plt.subplots(1, 3, figsize=(15, 4.5))
    axes[0].plot(km_df["k"], km_df["inertia"], marker="o")
    axes[0].axvline(best_km_k, ls="--", color="gray", lw=1)
    axes[0].set_title("k-Means: gomito (inertia)")
    axes[0].set_xlabel("k")
    axes[0].set_ylabel("Inertia")
    axes[1].plot(km_df["k"], km_df["silhouette"], marker="o", color="#2ca02c")
    axes[1].axvline(best_km_k, ls="--", color="gray", lw=1)
    axes[1].set_title("k-Means: silhouette")
    axes[1].set_xlabel("k")
    axes[1].set_ylabel("Silhouette")
    axes[2].plot(gmm_df["k"], gmm_df["bic"], marker="o", label="BIC", color="#d62728")
    axes[2].plot(gmm_df["k"], gmm_df["aic"], marker="s", label="AIC", color="#9467bd")
    axes[2].axvline(best_gmm_k, ls="--", color="gray", lw=1)
    axes[2].set_title("GMM: BIC / AIC")
    axes[2].set_xlabel("k")
    axes[2].legend()
    fig.suptitle("Modulo 3c - Scelta del numero di cluster (OLSM standardizzato)")
    fig.tight_layout()
    fig.savefig(RESULTS / "module3_clustering_selection.png", dpi=150)
    plt.close(fig)

    heat = (
        profile_df.groupby("cluster_kmeans")[cluster_features]
        .mean()
        .apply(lambda s: (s - raw[cluster_features].mean()) / raw[cluster_features].std(), axis=0)
    )
    fig, ax = plt.subplots(figsize=(12, 5))
    sns.heatmap(heat, annot=True, fmt=".2f", cmap="RdBu_r", center=0, ax=ax)
    ax.set_title(f"Modulo 3c - Profili dei cluster k-Means (k={best_km_k}, z-score)")
    ax.set_xlabel("Feature")
    ax.set_ylabel("Cluster")
    fig.tight_layout()
    fig.savefig(RESULTS / "module3_cluster_profiles.png", dpi=150)
    plt.close(fig)

    return summary


def main() -> None:
    ctx = experiment_bn()
    missing = experiment_missingness(ctx)
    clustering = experiment_clustering()
    summary = {
        "discretization": ctx["meta"],
        "bn_comparison": ctx["comparison"].round(4).to_dict(orient="records"),
        "missingness": missing.round(4).to_dict(orient="records"),
        "clustering": clustering,
    }
    with open(RESULTS / "module3_summary.json", "w", encoding="utf-8") as fh:
        json.dump(summary, fh, indent=2, ensure_ascii=False)
    print("[3] Modulo 3 completato. Output in results/.")


if __name__ == "__main__":
    main()
