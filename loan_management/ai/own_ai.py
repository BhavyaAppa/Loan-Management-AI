"""
own_ai.py – **This project's own AI.** No external LLM required.

`LoanManagementAI` is a self-contained AI engine for loan management:

- implements the full `AIEngine` interface (explanations, document AI, fraud
  narrative, compliance, chat, agentic planning) using the transparent local
  scoring + deterministic logic — nothing leaves the box;
- adds an **optional, self-trained `OwnCreditModel`**: a pure-Python logistic-
  regression credit model you can `fit(...)` on your own book and `save()` /
  `load()` (`data/own_ai_model.json`). If it isn't trained, it cleanly falls
  back to the transparent additive scorer in `scoring.py`. **It can only refine
  *natural-language* outputs + an optional blended PD; it can NEVER override
  policy/fraud/hard-decline rules, fabricate numbers, or remove audit.**

Still **honest**: this is a transparent heuristic + lightly-trainable model, not
a production-grade bureau model. `LLM_PROVIDER` can still layer a generative LLM
on top for prose; numeric integrity is unchanged. Not legal/financial advice.

One command: `python run_own_ai.py`  ·  `python run_loan_ai.py own-ai`  ·
`python -m loan_management.ai.own_ai`.
"""

from __future__ import annotations

import json
import math
import os
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

from .._util import clamp, safe_float, safe_int
from ..scoring import score_application
from .local_engine import LocalAIEngine

# ─────────────────────────────────────────────────────────────────────────────
# Optional self-trained credit model (pure Python, no numpy)
# ─────────────────────────────────────────────────────────────────────────────
FEATURE_NAMES = [
    "bias", "credit_score", "payment_history", "derogatory", "dti", "ltv",
    "loan_to_income", "employment_years", "income", "net_worth", "fraud", "amount_ratio",
]

def _sigmoid(x: float) -> float:
    if x >= 0:
        z = math.exp(-x); return 1.0 / (1.0 + z)
    z = math.exp(x); return z / (1.0 + z)

def extract_features(app: Dict[str, Any], context: Optional[Dict[str, Any]] = None) -> List[float]:
    context = context or {}
    income = safe_float(app.get("monthly_gross_income")) or 1.0
    amount = safe_float(app.get("requested_amount"))
    existing = safe_float(app.get("existing_monthly_debt"))
    credit = safe_int(app.get("credit_score") or context.get("bureau_score"), 650)
    ph = safe_float(context.get("payment_history_pct"), 95.0)
    derog = safe_int(context.get("derogatory_marks"), 0)
    collateral = safe_float(app.get("collateral_value"))
    ltv = (amount / collateral) if collateral > 0 else 0.0
    dti = (existing + amount / max(safe_int(app.get("loan_term_months"), 36), 1)) / income
    emp_years = safe_float(app.get("employment_years"))
    net = safe_float(app.get("assets")) - safe_float(app.get("liabilities"))
    fraud = safe_float(context.get("fraud_score", app.get("fraud_score")), 0.0)
    annual_income = income * 12.0
    return [
        1.0,
        (credit - 650.0) / 100.0,
        (ph - 95.0) / 10.0,
        float(derog),
        dti,
        ltv,
        amount / max(annual_income, 1.0),
        min(emp_years, 20.0) / 10.0,
        min(income / 10000.0, 5.0),
        clamp(net / max(annual_income, 1.0), -5.0, 5.0),
        fraud / 100.0,
        amount / max(annual_income, 1.0),
    ]

@dataclass
class OwnCreditModel:
    weights: List[float]
    trained_on: int = 0
    means: Optional[List[float]] = None
    stds: Optional[List[float]] = None

    def __init__(self, weights: Optional[List[float]] = None, trained_on: int = 0,
                 means: Optional[List[float]] = None, stds: Optional[List[float]] = None):
        self.weights = weights or [0.0] * len(FEATURE_NAMES)
        self.trained_on = trained_on
        self.means = means
        self.stds = stds

    def _standardize(self, x: List[float]) -> List[float]:
        if not self.means or not self.stds:
            return x
        out = [x[0]]  # keep bias
        for i in range(1, len(x)):
            sd = self.stds[i] or 1.0
            out.append((x[i] - self.means[i]) / sd)
        return out

    def predict_pd(self, app: Dict[str, Any], context: Optional[Dict[str, Any]] = None) -> float:
        x = self._standardize(extract_features(app, context))
        w = self.weights
        if len(w) != len(x):
            w = (w + [0.0] * len(x))[:len(x)]
        z = sum(wi * xi for wi, xi in zip(w, x))
        pd = 1.0 - _sigmoid(z)  # model predicts P(repay); PD = 1 - that
        return round(clamp(pd, 0.001, 0.60), 4)

    def predict_repay_probability(self, app: Dict[str, Any], context: Optional[Dict[str, Any]] = None) -> float:
        return round(1.0 - self.predict_pd(app, context), 4)

    # ── training ──────────────────────────────────────────
    @classmethod
    def fit(cls, samples: List[Tuple[List[float], int]], *, epochs: int = 400, lr: float = 0.1, l2: float = 1e-4) -> "OwnCreditModel":
        """samples: (feature_vector, label=1 if repaid/no-default else 0)."""
        if not samples:
            return cls()
        n = len(FEATURE_NAMES)
        X = [(_x + [0.0] * n)[:n] for _x, _ in samples]
        y = [int(lbl) for _, lbl in samples]
        # standardize non-bias
        means = [0.0] * n; stds = [1.0] * n
        for j in range(1, n):
            col = [row[j] for row in X]
            m = sum(col) / len(col); means[j] = m
            var = sum((v - m) ** 2 for v in col) / len(col); stds[j] = math.sqrt(var) or 1.0
        Xs = [[X[i][0]] + [(X[i][j] - means[j]) / stds[j] for j in range(1, n)] for i in range(len(X))]
        w = [0.0] * n
        for _ in range(epochs):
            grad = [0.0] * n
            for xi, yi in zip(Xs, y):
                p = _sigmoid(sum(wi * xi_i for wi, xi_i in zip(w, xi)))
                err = p - yi
                for j in range(n):
                    grad[j] += err * xi[j]
            for j in range(n):
                reg = l2 * w[j] if j else 0.0
                w[j] -= lr * (grad[j] / len(Xs) + reg)
        return cls(weights=w, trained_on=len(X), means=means, stds=stds)

    def save(self, path: os.PathLike | str) -> None:
        p = str(path); os.makedirs(os.path.dirname(p) or ".", exist_ok=True)
        with open(p, "w", encoding="utf-8") as f:
            json.dump({"weights": self.weights, "trained_on": self.trained_on, "means": self.means, "stds": self.stds,
                       "feature_names": FEATURE_NAMES}, f, indent=2)

    @classmethod
    def load(cls, path: os.PathLike | str) -> Optional["OwnCreditModel"]:
        try:
            with open(path, encoding="utf-8") as f:
                d = json.load(f)
            return cls(weights=d["weights"], trained_on=d.get("trained_on", 0), means=d.get("means"), stds=d.get("stds"))
        except (OSError, ValueError, KeyError):
            return None

# ─────────────────────────────────────────────────────────────────────────────
# The project's own AI engine
# ─────────────────────────────────────────────────────────────────────────────
class LoanManagementAI(LocalAIEngine):
    """Self-contained AI for this project. No external LLM needed."""

    name = "loan-management-ai"

    def __init__(self, model_path: Optional[str] = None):
        super().__init__()
        self.model_path = model_path
        self.model = OwnCreditModel.load(model_path) if model_path else None

    # transparent score + optional self-trained blend
    def score_application(self, app: Dict[str, Any], context: Optional[Dict[str, Any]] = None, policy: Optional[Dict[str, Any]] = None):
        result = score_application(app, context or {}, policy or {})
        if self.model is not None and self.model.trained_on > 0:
            own_pd = self.model.predict_pd(app, context)
            # conservative blend; NEVER overrides policy. Keep score from transparent scorer.
            result.probability_of_default = round(clamp(0.5 * result.probability_of_default + 0.5 * own_pd, 0.001, 0.60), 4)
            result.notes = list(result.notes) + [f"Blended with self-trained OwnCreditModel (n={self.model.trained_on}); policy/fraud still override."]
        return result

    def train(self, samples: List[Tuple[List[float], int]], save_path: Optional[str] = None) -> OwnCreditModel:
        self.model = OwnCreditModel.fit(samples)
        if save_path:
            self.model.save(save_path); self.model_path = save_path
        return self.model

# convenience `python -m loan_management.ai.own_ai`
def main(argv=None) -> int:
    import sys
    from ..cli import main as loan_main
    args = list(sys.argv[1:] if argv is None else argv)
    return loan_main(args or ["own-ai"])

if __name__ == "__main__":
    raise SystemExit(main())
