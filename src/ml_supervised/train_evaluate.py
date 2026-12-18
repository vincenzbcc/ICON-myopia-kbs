"""Modulo 2 - Apprendimento supervisionato.

Esperimento 2a: classificazione dell'insorgenza di miopia sul dataset
individuale OLSM (Orinda Longitudinal Study of Myopia).
Esperimento 2b: regressione temporale sulla serie aggregata PubMed
(Prevalence_Pct ~ anno), con confronto tra split casuale e cronologico.

Tutti i risultati (tabelle CSV e figure PNG) vengono salvati in results/.
"""
from __future__ import annotations

import json
import re
import warnings
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestRegressor
from sklearn.linear_model import LinearRegression, LogisticRegression
from sklearn.metrics import (
    ConfusionMatrixDisplay,
    accuracy_score,
    f1_score,
    log_loss,
    mean_absolute_error,
    mean_squared_error,
    precision_score,
    r2_score,
    recall_score,
    roc_auc_score,
    roc_curve,
)
from sklearn.model_selection import GridSearchCV, StratifiedKFold, cross_validate, train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.tree import DecisionTreeClassifier
from sklearn.ensemble import RandomForestClassifier

warnings.filterwarnings("ignore")

ROOT = Path(__file__).resolve().parents[2]
RESULTS = ROOT / "results"
RESULTS.mkdir(exist_ok=True)

OLSM_PATH = ROOT / "data" / "raw" / "olsm_individual.csv"
PUBMED_PATH = ROOT / "data" / "processed" / "pubmed_studies_extracted_v3.csv"
EXPECTED_OLSM = [
    "ID", "STUDYYEAR", "MYOPIC", "AGE", "GENDER", "SPHEQ", "AL", "ACD", "LT",
    "VCD", "SPORTHR", "READHR", "COMPHR", "STUDYHR", "TVHR", "DIOPTERHR",
    "MOMMY", "DADMY",
]


def load_olsm() -> pd.DataFrame:
    df = pd.read_csv(OLSM_PATH, sep=";")
    missing = [c for c in EXPECTED_OLSM if c not in df.columns]
    if missing:
        raise ValueError(f"Colonne OLSM mancanti: {missing}")
    return df


def _metric_row(y_true, y_pred, y_prob) -> dict:
    return {
        "accuracy": accuracy_score(y_true, y_pred),
        "precision": precision_score(y_true, y_pred, zero_division=0),
        "recall": recall_score(y_true, y_pred, zero_division=0),
        "f1": f1_score(y_true, y_pred, zero_division=0),
        "roc_auc": roc_auc_score(y_true, y_prob),
        "log_loss": log_loss(y_true, np.clip(y_prob, 1e-6, 1 - 1e-6), labels=[0, 1]),
    }


def experiment_olsm() -> dict:
    df = load_olsm()
    X = df.drop(columns=["ID", "STUDYYEAR", "MYOPIC"])
    y = df["MYOPIC"].astype(int)

    eda = {
        "n_samples": int(len(df)),
        "n_features": int(X.shape[1]),
        "features": list(X.columns),
        "myopic_n": int(y.sum()),
        "myopic_prev_pct": round(100 * y.mean(), 2),
        "missing_cells": int(df.isna().sum().sum()),
    }
    pd.DataFrame([eda]).to_csv(RESULTS / "module2_olsm_eda.csv", index=False)
    print(
        f"[2a] OLSM: n={eda['n_samples']}, feature={eda['n_features']}, "
        f"positivi={eda['myopic_n']} ({eda['myopic_prev_pct']}%), "
        f"celle mancanti={eda['missing_cells']}"
    )

    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.2, stratify=y, random_state=42
    )
    cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)

    models = {
        "DecisionTree": (
            Pipeline([("clf", DecisionTreeClassifier(random_state=42))]),
            {
                "clf__criterion": ["gini", "entropy"],
                "clf__max_depth": [2, 3, 4, 5, 6],
                "clf__min_samples_leaf": [1, 5, 10],
                "clf__class_weight": ["balanced"],
            },
        ),
        "LogisticRegression": (
            Pipeline(
                [
                    ("scaler", StandardScaler()),
                    (
                        "clf",
                        LogisticRegression(
                            class_weight="balanced", max_iter=2000, random_state=42
                        ),
                    ),
                ]
            ),
            {
                "clf__C": [0.01, 0.1, 1.0, 10.0],
            },
        ),
        "RandomForest": (
            Pipeline(
                [
                    (
                        "clf",
                        RandomForestClassifier(
                            n_estimators=200, random_state=42, n_jobs=-1
                        ),
                    )
                ]
            ),
            {
                "clf__max_depth": [None, 5, 10],
                "clf__min_samples_leaf": [1, 5],
                "clf__class_weight": ["balanced_subsample"],
            },
        ),
        "GradientBoosting": (
            Pipeline(
                [
                    (
                        "clf",
                        HistGradientBoostingClassifier(
                            class_weight="balanced", random_state=42
                        ),
                    )
                ]
            ),
            {
                "clf__learning_rate": [0.05, 0.1],
                "clf__max_depth": [2, 3],
                "clf__max_iter": [100, 200],
            },
        ),
    }

    scoring = {
        "accuracy": "accuracy",
        "precision": "precision",
        "recall": "recall",
        "f1": "f1",
        "roc_auc": "roc_auc",
        "neg_log_loss": "neg_log_loss",
    }

    cv_rows = []
    test_rows = []
    best_params = {}
    fitted = {}
    for name, (estimator, grid) in models.items():
        gs = GridSearchCV(
            estimator, grid, scoring="roc_auc", cv=cv, n_jobs=-1, refit=True
        )
        scores = cross_validate(
            gs, X_train, y_train, cv=cv, scoring=scoring, n_jobs=1, error_score="raise"
        )
        row = {"model": name}
        for metric in scoring:
            key = f"test_{metric}"
            name_out = "log_loss" if metric == "neg_log_loss" else metric
            val = float(np.mean(scores[key]))
            if metric == "neg_log_loss":
                val = -val
            row[f"{name_out}_mean"] = val
            row[f"{name_out}_std"] = float(np.std(scores[key]))
        cv_rows.append(row)

        gs.fit(X_train, y_train)
        best = gs.best_estimator_
        fitted[name] = best
        best_params[name] = gs.best_params_
        y_prob = best.predict_proba(X_test)[:, 1]
        y_pred = (y_prob >= 0.5).astype(int)
        test_row = {"model": name, **_metric_row(y_test, y_pred, y_prob)}
        test_row["best_cv_roc_auc"] = float(gs.best_score_)
        test_row["best_params"] = json.dumps(gs.best_params_)
        test_rows.append(test_row)
        print(
            f"[2a] {name}: CV ROC-AUC={row['roc_auc_mean']:.3f}±{row['roc_auc_std']:.3f} | "
            f"test ROC-AUC={test_row['roc_auc']:.3f} | best={gs.best_params_}"
        )

    cv_df = pd.DataFrame(cv_rows).set_index("model")
    cv_df.to_csv(RESULTS / "module2_olsm_cv_results.csv")
    test_df = pd.DataFrame(test_rows).set_index("model")
    test_df.to_csv(RESULTS / "module2_olsm_test_results.csv")
    with open(RESULTS / "module2_olsm_best_params.json", "w", encoding="utf-8") as fh:
        json.dump(best_params, fh, indent=2, ensure_ascii=False)

    baseline = pd.DataFrame(
        [
            {"model": name, "roc_auc_test": test_df.loc[name, "roc_auc"]}
            for name in test_df.index
        ]
        + [
            {"model": "Zadnik_1999_1_feature (benchmark)", "roc_auc_test": 0.880},
            {"model": "Zadnik_1999_4_features_LR (benchmark)", "roc_auc_test": 0.893},
        ]
    )
    baseline.to_csv(RESULTS / "module2_olsm_benchmark_comparison.csv", index=False)

    sns.set_style("whitegrid")
    fig, ax = plt.subplots(figsize=(8, 6))
    for name, model in fitted.items():
        y_prob = model.predict_proba(X_test)[:, 1]
        fpr, tpr, _ = roc_curve(y_test, y_prob)
        auc = roc_auc_score(y_test, y_prob)
        ax.plot(fpr, tpr, lw=2, label=f"{name} (AUC={auc:.3f})")
    ax.plot([0, 1], [0, 1], "k--", lw=1, label="Random (AUC=0.500)")
    ax.set_xlabel("False Positive Rate")
    ax.set_ylabel("True Positive Rate")
    ax.set_title("Modulo 2a - Curve ROC sul test set (OLSM)")
    ax.legend(loc="lower right", fontsize=8)
    ax.text(
        0.02,
        0.98,
        "Benchmark Zadnik 1999: AUC 0.880 (1 feat.) / 0.893 (4 feat., LR)",
        transform=ax.transAxes,
        va="top",
        fontsize=8,
        bbox=dict(boxstyle="round", facecolor="white", alpha=0.8),
    )
    fig.tight_layout()
    fig.savefig(RESULTS / "module2_olsm_roc_curves.png", dpi=150)
    plt.close(fig)

    fig, axes = plt.subplots(2, 2, figsize=(9, 8))
    for ax, (name, model) in zip(axes.ravel(), fitted.items()):
        y_pred = model.predict(X_test)
        ConfusionMatrixDisplay.from_predictions(
            y_test, y_pred, ax=ax, colorbar=False, cmap="Blues"
        )
        ax.set_title(name)
    fig.suptitle("Modulo 2a - Matrici di confusione sul test set (OLSM)")
    fig.tight_layout()
    fig.savefig(RESULTS / "module2_olsm_confusion_matrices.png", dpi=150)
    plt.close(fig)

    rf = fitted["RandomForest"].named_steps["clf"]
    imp = pd.Series(rf.feature_importances_, index=X.columns).sort_values()
    fig, ax = plt.subplots(figsize=(8, 5))
    imp.plot.barh(ax=ax, color="#4C72B0")
    ax.set_title("Modulo 2a - Importanza delle feature (Random Forest)")
    ax.set_xlabel("Importanza media (riduzione impurita)")
    fig.tight_layout()
    fig.savefig(RESULTS / "module2_olsm_feature_importance.png", dpi=150)
    plt.close(fig)

    return {"eda": eda, "cv": cv_df, "test": test_df, "best_params": best_params}


def _extract_year(value) -> float:
    if pd.isna(value):
        return np.nan
    matches = re.findall(r"(?:19|20)\d{2}", str(value))
    return float(matches[0]) if matches else np.nan


def load_prevalence_series() -> tuple[pd.DataFrame, dict]:
    df = pd.read_csv(PUBMED_PATH)
    counts = {"start_rows": int(len(df))}
    prev = df[df["Metric_Type"].astype(str).str.strip().str.lower() == "prevalence"].copy()
    counts["prevalence_rows"] = int(len(prev))

    prev["year_start"] = prev["Period_Start"].apply(_extract_year)
    prev["year_end"] = prev["Period_End"].apply(_extract_year)
    prev["Year"] = prev["year_end"]
    valid_year = prev["Year"].notna() & prev["year_start"].notna()
    counts["dropped_unparseable_period"] = int((~valid_year).sum())
    prev = prev[valid_year].copy()

    is_projected = prev["Data_Kind"].astype(str).str.lower().str.contains("project", na=False)
    counts["dropped_projected"] = int(is_projected.sum())
    prev = prev[~is_projected].copy()

    is_severity = prev["Subgroup_Label"].astype(str).str.startswith("severity_")
    counts["dropped_severity_subgroups"] = int(is_severity.sum())
    prev = prev[~is_severity].copy()

    prev["Prevalence_Pct"] = pd.to_numeric(prev["Prevalence_Pct"], errors="coerce")
    counts["dropped_missing_prevalence"] = int(prev["Prevalence_Pct"].isna().sum())
    prev = prev[prev["Prevalence_Pct"].notna()].copy()
    counts["final_rows"] = int(len(prev))
    counts["unique_years"] = int(prev["Year"].nunique())
    counts["year_min"] = int(prev["Year"].min())
    counts["year_max"] = int(prev["Year"].max())
    return prev, counts


def experiment_temporal() -> dict:
    prev, counts = load_prevalence_series()
    prev_clean = prev[
        [
            "Study_ID", "Subgroup_Label", "Data_Kind", "Period_Start", "Period_End",
            "Year", "Region", "Age_Group", "Prevalence_Pct", "Cycloplegia",
        ]
    ].sort_values(["Year", "Study_ID"])
    prev_clean.to_csv(RESULTS / "module2_temporal_prevalence_clean.csv", index=False)
    with open(RESULTS / "module2_temporal_cleaning.json", "w", encoding="utf-8") as fh:
        json.dump(counts, fh, indent=2, ensure_ascii=False)
    print(
        f"[2b] Righe prevalence={counts['prevalence_rows']} -> pulite={counts['final_rows']} "
        f"(anni {counts['year_min']}-{counts['year_max']}, {counts['unique_years']} anni unici); "
        f"scartate: periodo non parsabile={counts['dropped_unparseable_period']}, "
        f"proiezioni={counts['dropped_projected']}, severita={counts['dropped_severity_subgroups']}"
    )

    feature_cols = ["Year"]
    X = prev[feature_cols].astype(float).values
    y = prev["Prevalence_Pct"].astype(float).values

    models = {
        "LinearRegression": Pipeline(
            [("scaler", StandardScaler()), ("reg", LinearRegression())]
        ),
        "RandomForestRegressor": RandomForestRegressor(
            n_estimators=300, min_samples_leaf=2, random_state=42, n_jobs=-1
        ),
    }

    rows = []
    preds = {}
    X_train_r, X_test_r, y_train_r, y_test_r = train_test_split(
        X, y, test_size=0.2, random_state=42
    )
    unique_years = np.sort(prev["Year"].unique())
    n_test_years = max(1, int(np.ceil(0.2 * len(unique_years))))
    chrono_test_years = unique_years[-n_test_years:]
    chrono_test_mask = prev["Year"].isin(chrono_test_years).values
    chrono_test_idx = np.where(chrono_test_mask)[0]
    chrono_train_idx = np.where(~chrono_test_mask)[0]
    print(
        f"[2b] Split cronologico: train={int((~chrono_test_mask).sum())} righe "
        f"(anni <= {int(prev.loc[~chrono_test_mask, 'Year'].max())}), "
        f"test={int(chrono_test_mask.sum())} righe "
        f"(anni {int(chrono_test_years.min())}-{int(chrono_test_years.max())})"
    )
    splits = {
        "random": (X_train_r, X_test_r, y_train_r, y_test_r, None),
        "chronological": (
            X[chrono_train_idx], X[chrono_test_idx], y[chrono_train_idx], y[chrono_test_idx],
            chrono_test_idx,
        ),
    }

    for split_name, (Xtr, Xte, ytr, yte, te_idx) in splits.items():
        for model_name, model in models.items():
            model.fit(Xtr, ytr)
            y_pred = model.predict(Xte)
            rows.append(
                {
                    "model": model_name,
                    "split": split_name,
                    "n_train": int(len(ytr)),
                    "n_test": int(len(yte)),
                    "year_train_max": int(Xtr[:, 0].max()),
                    "year_test_min": int(Xte[:, 0].min()),
                    "year_test_max": int(Xte[:, 0].max()),
                    "mae": mean_absolute_error(yte, y_pred),
                    "rmse": float(np.sqrt(mean_squared_error(yte, y_pred))),
                    "r2": float(r2_score(yte, y_pred)) if len(yte) > 1 else np.nan,
                }
            )
            if split_name == "chronological":
                preds[(model_name, split_name)] = (prev["Year"].values[te_idx], yte, y_pred)
            else:
                preds[(model_name, split_name)] = (Xte[:, 0], yte, y_pred)
            print(
                f"[2b] {model_name} split={split_name}: n_train={len(ytr)} n_test={len(yte)} "
                f"MAE={rows[-1]['mae']:.2f} RMSE={rows[-1]['rmse']:.2f} R2={rows[-1]['r2']:.3f}"
            )

    res_df = pd.DataFrame(rows)
    res_df.to_csv(RESULTS / "module2_temporal_results.csv", index=False)

    sns.set_style("whitegrid")
    fig, ax = plt.subplots(figsize=(9, 6))
    overall_mask = prev["Subgroup_Label"].astype(str).str.startswith("overall")
    ax.scatter(
        prev.loc[overall_mask, "Year"],
        prev.loc[overall_mask, "Prevalence_Pct"],
        s=70,
        marker="o",
        label="Osservati (overall)",
        color="#1f77b4",
        zorder=4,
    )
    ax.scatter(
        prev.loc[~overall_mask, "Year"],
        prev.loc[~overall_mask, "Prevalence_Pct"],
        s=45,
        marker="^",
        label="Osservati (sottogruppi)",
        color="#7f7f7f",
        alpha=0.7,
        zorder=3,
    )

    grid_years = np.linspace(1950, 2050, 101).reshape(-1, 1)
    lin = LinearRegression().fit(X, y)
    ax.plot(
        grid_years[:, 0],
        lin.predict(grid_years),
        "r--",
        lw=2,
        label=f"Trend lineare (fit su tutti i {len(y)} punti)",
    )

    for split_name, color, marker in [("random", "#2ca02c", "s"), ("chronological", "#d62728", "D")]:
        xs, yt, yp = preds[("LinearRegression", split_name)]
        ax.scatter(xs, yp, marker=marker, s=55, facecolors="none", edgecolors=color, lw=1.8,
                   label=f"Predizioni LR - split {split_name}", zorder=5)

    raw = pd.read_csv(PUBMED_PATH)
    proj = raw[
        raw["Metric_Type"].astype(str).str.lower().eq("prevalence")
        & raw["Data_Kind"].astype(str).str.lower().str.contains("project", na=False)
    ].copy()
    proj["Year"] = proj["Period_End"].apply(_extract_year)
    proj["Prevalence_Pct"] = pd.to_numeric(proj["Prevalence_Pct"], errors="coerce")
    for _, r in proj.dropna(subset=["Year", "Prevalence_Pct"]).iterrows():
        ax.scatter(r["Year"], r["Prevalence_Pct"], marker="*", s=180, color="purple", zorder=6)
        ax.annotate(
            f"{r['Study_ID']}: {r['Prevalence_Pct']:.1f}%",
            (r["Year"], r["Prevalence_Pct"]),
            textcoords="offset points",
            xytext=(-10, 8),
            fontsize=7,
            color="purple",
        )
    ax.scatter([], [], marker="*", s=120, color="purple", label="Proiezioni PubMed (escluse dal fit)")
    ax.set_xlim(1950, 2055)
    ax.set_xlabel("Anno (Period_End)")
    ax.set_ylabel("Prevalenza miopia (%)")
    ax.set_title("Modulo 2b - Regressione temporale della prevalenza di miopia")
    ax.legend(fontsize=7, loc="upper left")
    fig.tight_layout()
    fig.savefig(RESULTS / "module2_temporal_regression.png", dpi=150)
    plt.close(fig)

    return {"cleaning": counts, "results": res_df}


def main() -> None:
    olsm_res = experiment_olsm()
    temporal_res = experiment_temporal()
    summary = {
        "olsm_eda": olsm_res["eda"],
        "olsm_test": olsm_res["test"][
            ["accuracy", "precision", "recall", "f1", "roc_auc", "log_loss"]
        ].round(4).to_dict(orient="index"),
        "temporal_cleaning": temporal_res["cleaning"],
        "temporal_results": temporal_res["results"].round(4).to_dict(orient="records"),
    }
    with open(RESULTS / "module2_summary.json", "w", encoding="utf-8") as fh:
        json.dump(summary, fh, indent=2, ensure_ascii=False)
    print("[2] Modulo 2 completato. Output in results/.")


if __name__ == "__main__":
    main()
