"""Numerically stable log-odds Bayesian probability functions."""

import math

from src.common.errors import SchemaValidationError

_LOG_ODDS_DISPLAY_CAP = 700.0
_EXPERT_OPINION_MIN_LR = 0.5
_EXPERT_OPINION_MAX_LR = 2.0


def validate_probability(p: float, label: str = "probability") -> float:
    """Validate strictly 0 < p < 1 and finite before odds conversion."""
    if not isinstance(p, (int, float)) or isinstance(p, bool) or not math.isfinite(p):
        raise SchemaValidationError(f"Invalid non-finite {label}: {p}")
    val = float(p)
    if val <= 0.0 or val >= 1.0:
        raise SchemaValidationError(
            f"{label} must satisfy 0 < p < 1 for finite odds conversion, got {val}."
        )
    return val


def validate_lr(lr: float, label: str = "likelihood_ratio") -> float:
    """Validate finite strictly positive likelihood ratio (> 0)."""
    if not isinstance(lr, (int, float)) or isinstance(lr, bool) or not math.isfinite(lr):
        raise SchemaValidationError(f"Invalid non-finite {label}: {lr}")
    val = float(lr)
    if val <= 0.0:
        raise SchemaValidationError(f"{label} must be > 0, got {val}.")
    return val


def prob_to_odds(p: float) -> float:
    """Convert probability `p` in (0, 1) to odds `p / (1 - p)`."""
    valid_p = validate_probability(p, "prior_probability")
    return valid_p / (1.0 - valid_p)


def prob_to_log_odds(p: float) -> float:
    """Convert probability `p` in (0, 1) to `ln(p) - ln(1 - p)` accurately near bounds."""
    valid_p = validate_probability(p, "prior_probability")
    return math.log(valid_p) - math.log1p(-valid_p)


def log_odds_to_prob(log_odds: float) -> float:
    """Numerically stable logistic sigmoid mapping real `log_odds` to [0, 1]."""
    if not math.isfinite(log_odds):
        raise SchemaValidationError(f"Non-finite log_odds cannot convert to probability: {log_odds}")
    if log_odds >= 0.0:
        if log_odds > _LOG_ODDS_DISPLAY_CAP:
            return 1.0
        return 1.0 / (1.0 + math.exp(-log_odds))
    if log_odds < -_LOG_ODDS_DISPLAY_CAP:
        return 0.0
    exp_val = math.exp(log_odds)
    return exp_val / (1.0 + exp_val)


def log_odds_to_odds(log_odds: float) -> tuple[float, bool]:
    """Convert `log_odds` to finite odds safely, clamping overflow above exp(700)."""
    if not math.isfinite(log_odds):
        raise SchemaValidationError(f"Non-finite log_odds cannot convert to odds: {log_odds}")
    if log_odds > _LOG_ODDS_DISPLAY_CAP:
        return math.exp(_LOG_ODDS_DISPLAY_CAP), True
    if log_odds < -_LOG_ODDS_DISPLAY_CAP:
        return math.exp(-_LOG_ODDS_DISPLAY_CAP), True
    return math.exp(log_odds), False


def clip_lr(lr: float, quality: str) -> tuple[float, bool]:
    """Clip `expert-opinion` likelihood ratios to [0.5, 2.0] per docs/07 §B4."""
    valid = validate_lr(lr)
    if quality != "expert-opinion":
        return valid, False
    clipped_val = min(max(valid, _EXPERT_OPINION_MIN_LR), _EXPERT_OPINION_MAX_LR)
    return clipped_val, clipped_val != valid


def normalize_posteriors(posteriors: dict[str, float]) -> dict[str, float]:
    """Normalize positive probabilities to sum to 1.0 for mutually-exclusive model views."""
    if not posteriors:
        return {}
    total = math.fsum(posteriors.values())
    if total <= 0.0 or not math.isfinite(total):
        raise SchemaValidationError(
            f"Cannot normalize probabilities with non-positive/non-finite sum: {total}."
        )
    return {cond_id: prob / total for cond_id, prob in posteriors.items()}
