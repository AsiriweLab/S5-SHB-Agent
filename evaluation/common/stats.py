"""
Statistical analysis utilities for evaluation.

Provides standard statistical tests and metrics used across all pillars:
  - Confidence intervals (analytical, t-distribution based)
  - Kruskal-Wallis H test (non-parametric, >2 groups)
  - Mann-Whitney U test (non-parametric, pairwise)
  - Bonferroni correction for multiple comparisons
  - Cohen's d effect size
  - Shapiro-Wilk normality test

All functions return plain dicts for easy serialization to CSV/JSON.
Uses ddof=1 (sample std) explicitly per project convention.
"""

from __future__ import annotations

import math
from typing import Dict, List, Optional, Tuple

import numpy as np
from scipy import stats as sp_stats


# ---------------------------------------------------------------------------
# Confidence Intervals
# ---------------------------------------------------------------------------

def confidence_interval(
    data: List[float],
    confidence: float = 0.95,
) -> Dict[str, float]:
    """Compute confidence interval for the mean using t-distribution.

    Parameters
    ----------
    data : list of float
        Sample data (must have len >= 2).
    confidence : float
        Confidence level (default 0.95 for 95% CI).

    Returns
    -------
    dict with keys: mean, std, ci_low, ci_high, n, margin
    """
    arr = np.array(data, dtype=float)
    n = len(arr)
    if n < 2:
        m = float(arr[0]) if n == 1 else 0.0
        return {
            "mean": m, "std": 0.0,
            "ci_low": m, "ci_high": m,
            "n": n, "margin": 0.0,
        }

    mean = float(np.mean(arr))
    std = float(np.std(arr, ddof=1))
    se = std / math.sqrt(n)
    t_crit = float(sp_stats.t.ppf((1 + confidence) / 2, df=n - 1))
    margin = t_crit * se

    return {
        "mean": mean,
        "std": std,
        "ci_low": mean - margin,
        "ci_high": mean + margin,
        "n": n,
        "margin": margin,
    }


# ---------------------------------------------------------------------------
# Normality Test
# ---------------------------------------------------------------------------

def shapiro_wilk(data: List[float]) -> Dict[str, float]:
    """Shapiro-Wilk test for normality.

    Returns
    -------
    dict with keys: statistic, p_value, normal (bool, True if p > 0.05)
    """
    arr = np.array(data, dtype=float)
    if len(arr) < 3:
        return {"statistic": float("nan"), "p_value": float("nan"), "normal": False}

    stat, p = sp_stats.shapiro(arr)
    return {
        "statistic": float(stat),
        "p_value": float(p),
        "normal": bool(p > 0.05),
    }


# ---------------------------------------------------------------------------
# Kruskal-Wallis H Test (non-parametric, >2 groups)
# ---------------------------------------------------------------------------

def kruskal_wallis(*groups: List[float]) -> Dict[str, float]:
    """Kruskal-Wallis H test for comparing >2 independent groups.

    Parameters
    ----------
    *groups : list of float
        Two or more groups of observations.

    Returns
    -------
    dict with keys: H_statistic, p_value, n_groups, significant (bool, p < 0.05)
    """
    arrays = [np.array(g, dtype=float) for g in groups if len(g) > 0]
    if len(arrays) < 2:
        return {
            "H_statistic": float("nan"),
            "p_value": float("nan"),
            "n_groups": len(arrays),
            "significant": False,
        }

    h_stat, p = sp_stats.kruskal(*arrays)
    return {
        "H_statistic": float(h_stat),
        "p_value": float(p),
        "n_groups": len(arrays),
        "significant": bool(p < 0.05),
    }


# ---------------------------------------------------------------------------
# Mann-Whitney U Test (non-parametric, pairwise)
# ---------------------------------------------------------------------------

def mann_whitney_u(
    group_a: List[float],
    group_b: List[float],
    alternative: str = "two-sided",
) -> Dict[str, float]:
    """Mann-Whitney U test for two independent groups.

    Parameters
    ----------
    group_a, group_b : list of float
        Two groups of observations.
    alternative : str
        'two-sided', 'less', or 'greater'.

    Returns
    -------
    dict with keys: U_statistic, p_value, significant (bool, p < 0.05)
    """
    a = np.array(group_a, dtype=float)
    b = np.array(group_b, dtype=float)

    if len(a) < 1 or len(b) < 1:
        return {
            "U_statistic": float("nan"),
            "p_value": float("nan"),
            "significant": False,
        }

    u_stat, p = sp_stats.mannwhitneyu(a, b, alternative=alternative)
    return {
        "U_statistic": float(u_stat),
        "p_value": float(p),
        "significant": bool(p < 0.05),
    }


# ---------------------------------------------------------------------------
# Bonferroni Correction
# ---------------------------------------------------------------------------

def bonferroni_correction(
    p_values: List[float],
    alpha: float = 0.05,
) -> List[Dict[str, float]]:
    """Apply Bonferroni correction to multiple p-values.

    Parameters
    ----------
    p_values : list of float
        Raw p-values from multiple comparisons.
    alpha : float
        Family-wise error rate (default 0.05).

    Returns
    -------
    list of dicts with keys: raw_p, corrected_p, significant
    """
    n = len(p_values)
    corrected_alpha = alpha / n if n > 0 else alpha

    results = []
    for p in p_values:
        corrected_p = min(p * n, 1.0)
        results.append({
            "raw_p": float(p),
            "corrected_p": float(corrected_p),
            "significant": bool(p < corrected_alpha),
        })
    return results


# ---------------------------------------------------------------------------
# Pairwise Comparisons with Bonferroni
# ---------------------------------------------------------------------------

def pairwise_mann_whitney(
    groups: Dict[str, List[float]],
    alpha: float = 0.05,
) -> List[Dict]:
    """Run pairwise Mann-Whitney U tests with Bonferroni correction.

    Parameters
    ----------
    groups : dict mapping label -> list of observations
    alpha : float
        Family-wise error rate.

    Returns
    -------
    list of dicts, each with: group_a, group_b, U_statistic, raw_p,
    corrected_p, significant, cohens_d
    """
    labels = sorted(groups.keys())
    pairs = []
    for i in range(len(labels)):
        for j in range(i + 1, len(labels)):
            pairs.append((labels[i], labels[j]))

    n_comparisons = len(pairs)
    results = []

    for label_a, label_b in pairs:
        mw = mann_whitney_u(groups[label_a], groups[label_b])
        cd = cohens_d(groups[label_a], groups[label_b])
        corrected_p = min(mw["p_value"] * n_comparisons, 1.0)
        corrected_alpha = alpha / n_comparisons if n_comparisons > 0 else alpha

        results.append({
            "group_a": label_a,
            "group_b": label_b,
            "U_statistic": mw["U_statistic"],
            "raw_p": mw["p_value"],
            "corrected_p": corrected_p,
            "significant": bool(mw["p_value"] < corrected_alpha),
            "cohens_d": cd["d"],
            "effect_size": cd["interpretation"],
        })

    return results


# ---------------------------------------------------------------------------
# Cohen's d Effect Size
# ---------------------------------------------------------------------------

def cohens_d(
    group_a: List[float],
    group_b: List[float],
) -> Dict[str, object]:
    """Compute Cohen's d effect size between two groups.

    Uses pooled standard deviation with ddof=1.

    Returns
    -------
    dict with keys: d (float), interpretation (str)
    """
    a = np.array(group_a, dtype=float)
    b = np.array(group_b, dtype=float)

    na, nb = len(a), len(b)
    if na < 2 or nb < 2:
        return {"d": float("nan"), "interpretation": "insufficient_data"}

    mean_a = float(np.mean(a))
    mean_b = float(np.mean(b))
    var_a = float(np.var(a, ddof=1))
    var_b = float(np.var(b, ddof=1))

    # Pooled standard deviation
    pooled_std = math.sqrt(
        ((na - 1) * var_a + (nb - 1) * var_b) / (na + nb - 2)
    )

    if pooled_std == 0:
        return {"d": 0.0, "interpretation": "zero_variance"}

    d = (mean_a - mean_b) / pooled_std

    # Interpretation (Cohen 1988)
    abs_d = abs(d)
    if abs_d < 0.2:
        interp = "negligible"
    elif abs_d < 0.5:
        interp = "small"
    elif abs_d < 0.8:
        interp = "medium"
    else:
        interp = "large"

    return {"d": float(d), "interpretation": interp}


# ---------------------------------------------------------------------------
# Summary Statistics
# ---------------------------------------------------------------------------

def descriptive_stats(data: List[float]) -> Dict[str, float]:
    """Compute descriptive statistics for a sample.

    Returns
    -------
    dict with keys: n, mean, std, median, min, max, q1, q3, iqr
    """
    arr = np.array(data, dtype=float)
    n = len(arr)
    if n == 0:
        return {
            "n": 0, "mean": 0.0, "std": 0.0, "median": 0.0,
            "min": 0.0, "max": 0.0, "q1": 0.0, "q3": 0.0, "iqr": 0.0,
        }

    q1 = float(np.percentile(arr, 25))
    q3 = float(np.percentile(arr, 75))

    return {
        "n": n,
        "mean": float(np.mean(arr)),
        "std": float(np.std(arr, ddof=1)) if n > 1 else 0.0,
        "median": float(np.median(arr)),
        "min": float(np.min(arr)),
        "max": float(np.max(arr)),
        "q1": q1,
        "q3": q3,
        "iqr": q3 - q1,
    }
