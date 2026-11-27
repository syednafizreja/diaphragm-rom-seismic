"""Closed-form diaphragm-error law against the 11-record median NLTHA errors.

Two elastic predictions are scored on the same points. The reported law is the
one with the higher one-to-one R^2. Both scores are kept.

Appendage. The wall motion is prescribed. The diaphragm is a 5% oscillator at
Td/Tw. A stiffness factor s changes that ratio by 1/sqrt(s). A rigid diaphragm
is the ratio going to zero.

Two-DOF. Uncoupled definitions Mw = 1, Kw = 1, Kd = alpha, Md = alpha (Td/Tw)^2,
so both alpha and Td/Tw are matched when s = 1. A wrong diaphragm uses Kd = s * alpha
and the same masses. The rigid case puts both masses on Kw. Modal SRSS uses the
EN 1998-1 Type 1 soil-B spectrum. Because that spectrum scales with ag, the
percent error does not.
"""
from __future__ import annotations

import csv
import json
import math
from pathlib import Path

import numpy as np
from scipy.linalg import eigh

from partC_building.coupling_regime import WLOCK, XSTRUT
from partC_building.ground_motions import ec8_se

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results"
FIT = RESULTS / "error_law_fit.json"
ZETA = 0.05
G = 9.81


def _transmissibility(ratio: float, zeta: float = ZETA) -> float:
    if ratio <= 0.0:
        return 1.0
    num = math.sqrt(1.0 + (2.0 * zeta * ratio) ** 2)
    den = math.sqrt((1.0 - ratio ** 2) ** 2 + (2.0 * zeta * ratio) ** 2)
    return num / den


def appendage_error(rho: float, scale: float) -> float:
    """Percent error in mid-span displacement against the uncracked diaphragm."""
    truth = _transmissibility(rho)
    if math.isinf(scale):
        trial = 1.0
    else:
        trial = _transmissibility(rho / math.sqrt(scale))
    return (trial - truth) / truth * 100.0


def _srss(mw: float, md: float, kw: float, kd: float, ag: float) -> tuple[float, float]:
    mass = np.diag([mw, md])
    stiff = np.array([[kw + kd, -kd], [-kd, kd]], dtype=float)
    vals, vecs = eigh(stiff, mass)
    order = np.argsort(vals)
    ud2 = 0.0
    uw2 = 0.0
    ones = np.array([1.0, 1.0])
    for index in order:
        lam = float(vals[index])
        if lam <= 0.0:
            continue
        phi = vecs[:, index]
        modal_mass = float(phi @ mass @ phi)
        gamma = float(phi @ mass @ ones) / modal_mass
        omega = math.sqrt(lam)
        period = 2.0 * math.pi / omega
        sa = float(np.asarray(ec8_se(period, ag)).reshape(-1)[0]) * G
        sd = sa / (omega * omega)
        amp = gamma * sd
        uw2 += (amp * float(phi[0])) ** 2
        ud2 += (amp * float(phi[1])) ** 2
    return math.sqrt(uw2), math.sqrt(ud2)


def two_dof_error(alpha: float, rho: float, scale: float, ag: float = 0.25) -> float:
    """Percent error in mid-span spectral displacement. alpha and Td/Tw are uncoupled."""
    if alpha <= 0.0 or rho <= 0.0:
        return float("nan")
    md = alpha * rho * rho
    truth_w, truth_d = _srss(1.0, md, 1.0, alpha, ag)
    if math.isinf(scale):
        total = 1.0 + md
        omega = math.sqrt(1.0 / total)
        period = 2.0 * math.pi / omega
        sa = float(np.asarray(ec8_se(period, ag)).reshape(-1)[0]) * G
        trial_d = sa / (omega * omega)
    else:
        _w, trial_d = _srss(1.0, md, 1.0, alpha * scale, ag)
    if truth_d == 0.0:
        return float("nan")
    return (trial_d - truth_d) / truth_d * 100.0


def _r2(predicted: np.ndarray, observed: np.ndarray) -> dict:
    residual = observed - predicted
    ss_res = float(np.sum(residual ** 2))
    centre = observed - float(np.mean(observed))
    ss_tot = float(np.sum(centre ** 2))
    r2 = float("nan") if ss_tot == 0.0 else 1.0 - ss_res / ss_tot
    return {
        "n": int(observed.size),
        "r2": r2,
        "rmse": float(math.sqrt(ss_res / observed.size)),
        "max_abs_residual": float(np.max(np.abs(residual))),
        "mean_residual": float(np.mean(residual)),
    }


def _crossing(x: np.ndarray, y: np.ndarray, level: float) -> float | None:
    """First x where y crosses level, interpolating between samples."""
    for i in range(1, x.size):
        y0, y1 = float(y[i - 1]), float(y[i])
        if (y0 - level) * (y1 - level) <= 0.0 and y0 != y1:
            frac = (level - y0) / (y1 - y0)
            return float(x[i - 1] + frac * (x[i] - x[i - 1]))
    return None


def _empirical_crossing(points: list[tuple[float, float]], level: float) -> float | None:
    ordered = sorted(points, key=lambda item: item[0])
    xs = np.array([item[0] for item in ordered], dtype=float)
    ys = np.array([item[1] for item in ordered], dtype=float)
    return _crossing(xs, ys, level)


def _curve(kind: str, scale: float, alpha: float) -> tuple[np.ndarray, np.ndarray]:
    rho = np.linspace(0.05, 2.4, 471)
    if kind == "appendage":
        values = np.array([appendage_error(float(r), scale) for r in rho])
    else:
        values = np.array([two_dof_error(alpha, float(r), scale) for r in rho])
    return rho, values


def _read_rows(name: str) -> list[dict]:
    path = RESULTS / name
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def _thresholds(kind: str, alpha_ref: float) -> dict:
    scales = {
        "rigid": math.inf,
        "xstrut": 1.0 + XSTRUT,
        "wlock": 1.0 + WLOCK,
        "cracked": 0.5,
    }
    out = {"alpha_ref": alpha_ref, "kind": kind}
    for name, scale in scales.items():
        rho, values = _curve(kind, scale, alpha_ref)
        out[name] = {
            "rho_at_minus_5": _crossing(rho, values, -5.0),
            "rho_at_minus_10": _crossing(rho, values, -10.0),
            "rho_at_minus_20": _crossing(rho, values, -20.0),
            "rho_at_plus_5": _crossing(rho, values, 5.0),
            "rho_at_plus_10": _crossing(rho, values, 10.0),
        }
    # Alpha sweep at the median tested Td/Tw is stored by the caller.
    return out


def _alpha_thresholds(kind: str, rho_ref: float) -> dict:
    alpha = np.geomspace(0.01, 300.0, 400)
    out = {}
    scales = {
        "rigid": math.inf,
        "xstrut": 1.0 + XSTRUT,
        "wlock": 1.0 + WLOCK,
        "cracked": 0.5,
    }
    for name, scale in scales.items():
        if kind == "appendage":
            value = appendage_error(rho_ref, scale)
            out[name] = {"note": "appendage error does not depend on alpha", "error_pct": value}
            continue
        values = np.array([two_dof_error(float(a), rho_ref, scale) for a in alpha])
        out[name] = {
            "alpha_at_minus_5": _crossing(alpha, values, -5.0),
            "alpha_at_minus_10": _crossing(alpha, values, -10.0),
            "alpha_at_minus_20": _crossing(alpha, values, -20.0),
            "alpha_at_plus_5": _crossing(alpha, values, 5.0),
            "alpha_at_plus_10": _crossing(alpha, values, 10.0),
        }
    return out


def fit() -> dict:
    errors = _read_rows("nltha_rom_errors.csv")
    modal = _read_rows("archetype_modal.csv")
    by_arch = {row["archetype"]: row for row in modal}
    points = []
    for row in errors:
        if row["reference"] != "s8r_uncracked" or row["edp"] != "midspan_drift":
            continue
        arch = by_arch[row["archetype"]]
        alpha = float(arch["alpha"])
        rho = float(arch["Td_over_Tw"])
        observed = float(row["median_pct"])
        scale = {
            "rigid": math.inf,
            "rom_xstrut": 1.0 + XSTRUT,
            "rom_wlock": 1.0 + WLOCK,
            "s8r_cracked": 0.5,
        }[row["diaphragm_model"]]
        points.append({
            "archetype": row["archetype"],
            "intensity_ag": float(row["intensity_ag"]),
            "diaphragm_model": row["diaphragm_model"],
            "alpha": alpha,
            "Td_over_Tw": rho,
            "observed_median_pct": observed,
            "appendage_pct": appendage_error(rho, scale),
            "two_dof_pct": two_dof_error(alpha, rho, scale),
        })
    observed = np.array([row["observed_median_pct"] for row in points], dtype=float)
    scores = {
        "appendage": _r2(np.array([row["appendage_pct"] for row in points]), observed),
        "two_dof": _r2(np.array([row["two_dof_pct"] for row in points]), observed),
    }
    chosen = max(scores, key=lambda name: scores[name]["r2"])
    alphas = sorted({row["alpha"] for row in points})
    rhos = sorted({row["Td_over_Tw"] for row in points})
    alpha_ref = float(np.median(alphas))
    rho_ref = float(np.median(rhos))
    empirical = {}
    for model in ("rigid", "s8r_cracked", "rom_xstrut", "rom_wlock"):
        empirical[model] = {}
        for intensity in sorted({row["intensity_ag"] for row in points}):
            subset = [
                row for row in points
                if row["diaphragm_model"] == model and row["intensity_ag"] == intensity
            ]
            empirical[model][str(intensity)] = {
                "Td_over_Tw_at_minus_10": _empirical_crossing(
                    [(row["Td_over_Tw"], row["observed_median_pct"]) for row in subset], -10.0,
                ),
                "Td_over_Tw_at_minus_20": _empirical_crossing(
                    [(row["Td_over_Tw"], row["observed_median_pct"]) for row in subset], -20.0,
                ),
                "Td_over_Tw_at_plus_5": _empirical_crossing(
                    [(row["Td_over_Tw"], row["observed_median_pct"]) for row in subset], 5.0,
                ),
                "Td_over_Tw_at_plus_10": _empirical_crossing(
                    [(row["Td_over_Tw"], row["observed_median_pct"]) for row in subset], 10.0,
                ),
                "alpha_at_minus_10": _empirical_crossing(
                    [(row["alpha"], row["observed_median_pct"]) for row in subset], -10.0,
                ),
                "alpha_at_minus_20": _empirical_crossing(
                    [(row["alpha"], row["observed_median_pct"]) for row in subset], -20.0,
                ),
                "alpha_at_plus_5": _empirical_crossing(
                    [(row["alpha"], row["observed_median_pct"]) for row in subset], 5.0,
                ),
                "alpha_at_plus_10": _empirical_crossing(
                    [(row["alpha"], row["observed_median_pct"]) for row in subset], 10.0,
                ),
                "points": [
                    {
                        "archetype": row["archetype"],
                        "alpha": row["alpha"],
                        "Td_over_Tw": row["Td_over_Tw"],
                        "observed_median_pct": row["observed_median_pct"],
                    }
                    for row in subset
                ],
            }
    document = {
        "chosen_law": chosen,
        "selection_rule": "higher one-to-one R^2 of median mid-span drift percent error",
        "scores": scores,
        "stiffness_factors": {
            "rigid": "infinite",
            "s8r_cracked": 0.5,
            "rom_xstrut": 1.0 + XSTRUT,
            "rom_wlock": 1.0 + WLOCK,
        },
        "zeta": ZETA,
        "spectrum": "EN 1998-1 Type 1 soil B, used by the two-DOF SRSS prediction",
        "analytical_thresholds_vs_Td_over_Tw": _thresholds(chosen, alpha_ref),
        "analytical_thresholds_vs_alpha": _alpha_thresholds(chosen, rho_ref),
        "empirical_thresholds": empirical,
        "points": points,
    }
    FIT.write_text(json.dumps(document, indent=2), encoding="utf-8")
    print(
        f"error law {chosen} R2 {scores[chosen]['r2']:.4f} "
        f"RMSE {scores[chosen]['rmse']:.3f} n {scores[chosen]['n']}",
        flush=True,
    )
    return document


if __name__ == "__main__":
    fit()
