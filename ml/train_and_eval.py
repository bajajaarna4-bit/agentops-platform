from __future__ import annotations

import csv
import json
import sys
import time
from pathlib import Path
from typing import Any

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ml.anomaly_models import (
    AutoencoderNumPy,
    IsolationForestNumPy,
    SequenceDriftScorer,
    extract_features,
)


def compute_metrics(y_true: np.ndarray, y_pred: np.ndarray) -> dict[str, float]:
    tp = int(np.sum((y_true == 1) & (y_pred == 1)))
    fp = int(np.sum((y_true == 0) & (y_pred == 1)))
    fn = int(np.sum((y_true == 1) & (y_pred == 0)))
    tn = int(np.sum((y_true == 0) & (y_pred == 0)))

    precision = tp / max(1, tp + fp)
    recall = tp / max(1, tp + fn)
    f1 = (2 * precision * recall) / max(1e-9, precision + recall)
    fpr = fp / max(1, fp + tn)
    return {
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1": round(f1, 4),
        "false_positive_rate": round(fpr, 4),
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "tn": tn,
    }


def evaluate_models(csv_path: Path, out_json: Path) -> dict[str, Any]:
    rows: list[dict[str, Any]] = []
    with csv_path.open("r", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            rows.append(r)

    # Split strictly by tenant_id (70% train tenants, 30% test tenants)
    tenants = sorted({r["tenant_id"] for r in rows})
    split_idx = max(1, int(len(tenants) * 0.7))
    train_tenants = set(tenants[:split_idx])
    test_tenants = set(tenants[split_idx:]) or set(tenants[:1])

    train_rows = [r for r in rows if r["tenant_id"] in train_tenants]
    test_rows = [r for r in rows if r["tenant_id"] in test_tenants]

    X_train_all = extract_features(train_rows)
    y_train = np.array([1 if str(r.get("is_attack", "")).lower() == "true" else 0 for r in train_rows])
    X_train_benign = X_train_all[y_train == 0]

    X_test = extract_features(test_rows)
    y_test = np.array([1 if str(r.get("is_attack", "")).lower() == "true" else 0 for r in test_rows])

    models = {
        "isolation_forest": (IsolationForestNumPy(n_trees=40, sample_size=256), 0.54),
        "autoencoder": (AutoencoderNumPy(epochs=35), 0.55),
        "gru_sequence_baseline": (SequenceDriftScorer(alpha=0.35), 0.45),
    }

    results: dict[str, Any] = {}
    for name, (model, thresh) in models.items():
        model.fit(X_train_benign)
        t0 = time.perf_counter()
        scores = model.score_samples(X_test)
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        preds = (scores >= thresh).astype(int)
        metrics = compute_metrics(y_test, preds)
        metrics["threshold"] = thresh
        metrics["detection_latency_ms_total"] = round(elapsed_ms, 2)
        metrics["detection_latency_ms_per_event"] = round(elapsed_ms / max(1, len(test_rows)), 4)
        results[name] = metrics

    report = {
        "split_strategy": "strict_by_tenant_id",
        "train_tenants": len(train_tenants),
        "test_tenants": len(test_tenants),
        "train_samples": len(train_rows),
        "test_samples": len(test_rows),
        "advisory_only": True,
        "models": results,
    }
    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


if __name__ == "__main__":
    csv_file = Path("data/generated/tool_calls.csv")
    out_file = Path("ml/evaluation_report.json")
    rep = evaluate_models(csv_file, out_file)
    print(json.dumps(rep, indent=2))
