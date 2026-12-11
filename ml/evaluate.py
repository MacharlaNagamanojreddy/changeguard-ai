"""Train and compare bug-introducing-commit models on the built datasets.

    cd backend && uv run python -I ../ml/evaluate.py ../ml/datasets ../ml/results.md

Within a project the split is by time. A training label may use fixes up to
WINDOW_DAYS later, so training stops that long before the first test commit.
Thresholds are chosen on the newest part of the training data, never on test data.
No hyperparameters were searched.
"""

import argparse
import csv
import sys
from pathlib import Path

import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, brier_score_loss, roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import FunctionTransformer, StandardScaler
from xgboost import XGBClassifier

sys.path.insert(0, str(Path(__file__).resolve().parent))

from build_dataset import DAY, FEATURES, WINDOW_DAYS

PROJECTS = ["flask", "requests"]
TEST_SHARE = 0.3
BOOTSTRAPS = 2000
SIZE = "Baseline: lines changed"
RULE = "Baseline: rule score (3 of 6 factors)"
PRIOR = "Baseline: training prevalence"


def load(path: Path) -> list[dict]:
    with path.open() as handle:
        return [{k: v if k == "sha" else float(v or 0) for k, v in row.items()}
                for row in csv.DictReader(handle)]  # fmt: skip


def matrix(rows):
    x = np.array([[row[name] for name in FEATURES] for row in rows], dtype=float)
    return x, np.array([int(row["label"]) for row in rows])


def models():
    return {
        "Logistic regression": make_pipeline(
            FunctionTransformer(np.log1p), StandardScaler(), LogisticRegression(max_iter=2000)
        ),
        "Random forest": RandomForestClassifier(
            n_estimators=500, min_samples_leaf=10, random_state=0, n_jobs=-1
        ),
        "Gradient boosting": HistGradientBoostingClassifier(
            max_depth=3, learning_rate=0.03, max_iter=150, min_samples_leaf=30,
            early_stopping=False, random_state=0,
        ),
        "XGBoost": XGBClassifier(
            max_depth=3, learning_rate=0.03, n_estimators=150, min_child_weight=5,
            random_state=0, n_jobs=4, eval_metric="logloss",
        ),
    }  # fmt: skip


def split_by_time(rows, share):
    """(older rows whose labels were settled before the newer part began, newer part)."""
    start = rows[int(len(rows) * (1 - share))]["time"]
    return (
        [r for r in rows if r["time"] < start - WINDOW_DAYS * DAY],
        [r for r in rows if r["time"] >= start],
    )


def predict(train, test):
    """Return {name: (scores for test, is a probability)} from models fitted on train."""
    x, y = matrix(train)
    x_test, _ = matrix(test)
    out = {
        PRIOR: (np.full(len(test), y.mean()), True),
        SIZE: (np.array([r["lines_added"] + r["lines_deleted"] for r in test]), False),
        RULE: (np.array([r["rule_score"] for r in test]), False),
    }
    for name, model in models().items():
        out[name] = (model.fit(x, y).predict_proba(x_test)[:, 1], True)
    return out


def best_threshold(y, scores) -> float:
    def f1(threshold):
        flagged = scores >= threshold
        hits = (flagged & (y == 1)).sum()
        return 2 * hits / (flagged.sum() + y.sum()) if hits else 0.0

    return max(np.unique(scores), key=f1)


def measure(y, scores, probability, threshold):
    flagged = scores >= threshold
    tp, fp = (flagged & (y == 1)).sum(), (flagged & (y == 0)).sum()
    precision = tp / flagged.sum() if flagged.sum() else 0.0
    recall = tp / y.sum()
    return {
        "PR-AUC": average_precision_score(y, scores),
        "ROC-AUC": roc_auc_score(y, scores),
        "Precision": precision,
        "Recall": recall,
        "F1": 2 * precision * recall / (precision + recall) if tp else 0.0,
        "FPR": fp / (y == 0).sum(),
        "Brier": brier_score_loss(y, scores) if probability else None,
    }


def interval(y, scores, other=None):
    """95% bootstrap interval of PR-AUC, or of its difference from `other`."""
    rng = np.random.default_rng(0)
    values = []
    for _ in range(BOOTSTRAPS):
        index = rng.integers(0, len(y), len(y))
        if not y[index].sum():
            continue
        value = average_precision_score(y[index], scores[index])
        if other is not None:
            value -= average_precision_score(y[index], other[index])
        values.append(value)
    return np.percentile(values, [2.5, 97.5])


def report(title, train, validation_train, validation, test):
    chosen = predict(validation_train, validation)
    _, y_validation = matrix(validation)
    _, y = matrix(test)
    predictions = predict(train, test)
    lines = [
        f"### {title}", "",
        (f"Training: {len(train)} commits. Test: {len(test)} commits, "
         f"{y.sum()} bug-introducing ({100 * y.mean():.1f}%)."), "",
        "| Model | PR-AUC (95% interval) | ROC-AUC | Precision | Recall | F1 | FPR | Brier |",
        "|---|---|---|---|---|---|---|---|",
    ]  # fmt: skip
    for name, (scores, probability) in predictions.items():
        # A constant prediction has no useful threshold: it flags nothing.
        threshold = np.inf if name == PRIOR else best_threshold(y_validation, chosen[name][0])
        m = measure(y, scores, probability, threshold)
        low, high = interval(y, scores)
        brier = "n/a" if m["Brier"] is None else f"{m['Brier']:.3f}"
        lines.append(
            f"| {name} | {m['PR-AUC']:.3f} ({low:.3f} to {high:.3f}) | {m['ROC-AUC']:.3f} | "
            f"{m['Precision']:.2f} | {m['Recall']:.2f} | {m['F1']:.2f} | {m['FPR']:.2f} | {brier} |"
        )
    lines += ["", "PR-AUC difference from the lines-changed baseline (positive is better):", ""]
    for name in [RULE, *models()]:
        low, high = interval(y, predictions[name][0], predictions[SIZE][0])
        verdict = "better" if low > 0 else "worse" if high < 0 else "not distinguishable"
        lines.append(f"- {name}: {low:+.3f} to {high:+.3f} ({verdict})")
    return lines, predictions, y


def calibration(scores, y, bins=5):
    order = np.argsort(scores, kind="stable")
    lines = ["| Fifth of test commits | Mean predicted | Observed rate |", "|---|---|---|"]
    for i, part in enumerate(np.array_split(order, bins), 1):
        lines.append(f"| {i} | {scores[part].mean():.3f} | {y[part].mean():.3f} |")
    return lines


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("datasets", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    data = {name: load(args.datasets / f"{name}.csv") for name in PROJECTS}
    out = ["## Results", ""]

    for name, rows in data.items():
        train, test = split_by_time(rows, TEST_SHARE)
        lines, predictions, y = report(
            f"{name}: older commits predict newer ones", train, *split_by_time(train, 0.2), test
        )
        out += lines + ["", f"Calibration of logistic regression on {name}:", ""]
        out += calibration(predictions["Logistic regression"][0], y) + [""]

    for source, target in [PROJECTS, PROJECTS[::-1]]:
        train = data[source]
        lines, _, _ = report(
            f"Trained on {source}, tested on {target}",
            train, *split_by_time(train, 0.2), data[target],
        )  # fmt: skip
        out += lines + [""]

    args.output.write_text("\n".join(out))


if __name__ == "__main__":
    main()
