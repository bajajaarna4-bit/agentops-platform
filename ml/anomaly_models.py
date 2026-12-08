from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

import numpy as np


def extract_features(rows: list[dict[str, Any]]) -> np.ndarray:
    """Convert normalized tool_call dicts into numeric feature matrix [log_amount, log_rows, latency_ms, scope_flag, tool_hash]."""
    feats = np.zeros((len(rows), 5), dtype=np.float64)
    for i, r in enumerate(rows):
        amt = max(0.0, float(r.get("amount", 0.0)))
        rc = max(0.0, float(r.get("row_count", 0)))
        lat = max(0.0, float(r.get("latency_ms", 0.0)))
        scope = 1.0 if str(r.get("data_scope", "internal")) in ("restricted", "admin", "external") else 0.0
        tool_val = (sum(ord(c) for c in str(r.get("tool_name", ""))) % 17) / 17.0
        feats[i] = [math.log1p(amt), math.log1p(rc), lat / 1000.0, scope, tool_val]
    return feats


@dataclass
class _IsoNode:
    split_attr: int = -1
    split_val: float = 0.0
    left: _IsoNode | None = None
    right: _IsoNode | None = None
    size: int = 0


def _c_factor(n: int) -> float:
    if n <= 1:
        return 0.0
    if n == 2:
        return 1.0
    return 2.0 * (math.log(n - 1) + 0.5772156649) - (2.0 * (n - 1) / n)


class IsolationForestNumPy:
    """Pure-NumPy Isolation Forest baseline."""

    def __init__(self, n_trees: int = 40, sample_size: int = 256, seed: int = 42) -> None:
        self.n_trees = n_trees
        self.sample_size = sample_size
        self.rng = np.random.default_rng(seed)
        self.trees: list[_IsoNode] = []
        self.max_depth = int(math.ceil(math.log2(max(2, sample_size))))

    def _build(self, X: np.ndarray, depth: int) -> _IsoNode:
        n = X.shape[0]
        if depth >= self.max_depth or n <= 1:
            return _IsoNode(size=n)
        attr = int(self.rng.integers(0, X.shape[1]))
        col = X[:, attr]
        lo, hi = float(col.min()), float(col.max())
        if hi <= lo:
            return _IsoNode(size=n)
        val = float(self.rng.uniform(lo, hi))
        mask = col < val
        return _IsoNode(
            split_attr=attr,
            split_val=val,
            left=self._build(X[mask], depth + 1),
            right=self._build(X[~mask], depth + 1),
            size=n,
        )

    def fit(self, X: np.ndarray) -> IsolationForestNumPy:
        self.trees = []
        n = X.shape[0]
        for _ in range(self.n_trees):
            idx = self.rng.choice(n, size=min(self.sample_size, n), replace=False)
            self.trees.append(self._build(X[idx], 0))
        return self

    def _path_len(self, x: np.ndarray, node: _IsoNode, depth: int) -> float:
        if node.left is None or node.right is None:
            return depth + _c_factor(node.size)
        if x[node.split_attr] < node.split_val:
            return self._path_len(x, node.left, depth + 1)
        return self._path_len(x, node.right, depth + 1)

    def score_samples(self, X: np.ndarray) -> np.ndarray:
        c = _c_factor(self.sample_size)
        scores = np.zeros(X.shape[0], dtype=np.float64)
        for i in range(X.shape[0]):
            avg_h = sum(self._path_len(X[i], t, 0) for t in self.trees) / len(self.trees)
            scores[i] = 2.0 ** (-avg_h / max(c, 1e-6))
        return scores


class AutoencoderNumPy:
    """Pure-NumPy Autoencoder baseline using standardized reconstruction error."""

    def __init__(self, input_dim: int = 5, hidden_dim: int = 3, lr: float = 0.02, epochs: int = 35, seed: int = 42) -> None:
        rng = np.random.default_rng(seed)
        self.W1 = rng.normal(0, 0.2, size=(input_dim, hidden_dim))
        self.b1 = np.zeros(hidden_dim)
        self.W2 = rng.normal(0, 0.2, size=(hidden_dim, input_dim))
        self.b2 = np.zeros(input_dim)
        self.lr = lr
        self.epochs = epochs
        self.mean = np.zeros(input_dim)
        self.std = np.ones(input_dim)
        self.max_err = 1.0

    def fit(self, X: np.ndarray) -> AutoencoderNumPy:
        self.mean = X.mean(axis=0)
        self.std = np.where(X.std(axis=0) < 1e-6, 1.0, X.std(axis=0))
        Xs = (X - self.mean) / self.std
        n = Xs.shape[0]
        batch = min(256, n)
        for _ in range(self.epochs):
            perm = np.random.permutation(n)
            for start in range(0, n, batch):
                xb = Xs[perm[start : start + batch]]
                h_pre = xb @ self.W1 + self.b1
                h = np.maximum(0.0, h_pre)
                out = h @ self.W2 + self.b2
                err = out - xb
                d_out = (2.0 / xb.shape[0]) * err
                dW2 = h.T @ d_out
                db2 = d_out.sum(axis=0)
                dh = (d_out @ self.W2.T) * (h_pre > 0)
                dW1 = xb.T @ dh
                db1 = dh.sum(axis=0)
                self.W2 -= self.lr * dW2
                self.b2 -= self.lr * db2
                self.W1 -= self.lr * dW1
                self.b1 -= self.lr * db1
        train_errs = self._raw_errors(X)
        self.max_err = float(np.percentile(train_errs, 99) + 1e-6)
        return self

    def _raw_errors(self, X: np.ndarray) -> np.ndarray:
        Xs = (X - self.mean) / self.std
        h = np.maximum(0.0, Xs @ self.W1 + self.b1)
        out = h @ self.W2 + self.b2
        return np.mean((out - Xs) ** 2, axis=1)

    def score_samples(self, X: np.ndarray) -> np.ndarray:
        errs = self._raw_errors(X)
        return np.clip(errs / self.max_err, 0.0, 1.0)


class SequenceDriftScorer:
    """Lightweight GRU-style exponential moving average sequence anomaly baseline."""

    def __init__(self, alpha: float = 0.3) -> None:
        self.alpha = alpha
        self.baseline_mean = np.zeros(5)
        self.baseline_std = np.ones(5)

    def fit(self, X: np.ndarray) -> SequenceDriftScorer:
        self.baseline_mean = X.mean(axis=0)
        self.baseline_std = np.where(X.std(axis=0) < 1e-6, 1.0, X.std(axis=0))
        return self

    def score_samples(self, X: np.ndarray) -> np.ndarray:
        z = np.abs((X - self.baseline_mean) / self.baseline_std)
        state = np.zeros(X.shape[1])
        scores = np.zeros(X.shape[0])
        for i in range(X.shape[0]):
            state = self.alpha * z[i] + (1.0 - self.alpha) * state
            scores[i] = float(np.tanh(np.mean(state) / 3.0))
        return scores
