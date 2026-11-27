"""Closed-form diaphragm-error law against the 11-record median NLTHA errors.

Appendage. The wall motion is prescribed. The diaphragm is a 5% oscillator at
Td/Tw. A stiffness factor s changes that ratio by 1/sqrt(s). A rigid diaphragm
is the ratio going to zero.

Two-DOF. Perimeter wall (u_w, K_w, m_w) coupled to mid-span (u_d, K_d, m_d).
m_w = 1 and K_w = omega_w^2, with omega_w = 2 pi / Tw, so the uncoupled wall
period is the archetype period. m_d = alpha (Td/Tw)^2 keeps the uncoupled
diaphragm period. A wrong diaphragm uses K_d = s * alpha * K_w and the same
masses. The rigid case puts both masses on K_w. Modal mid-span displacement
is CQC at 5% damping on the 11-record mean spectrum. The code spectrum is
scored as a second elastic predictor. An MCE point can also use a longer
wall period Tw * sqrt(mu) when the reference run has yielded.
"""
from __future__ import annotations

import csv
import json
import math
from pathlib import Path

import numpy as np
from scipy.linalg import eigh

from partC_building.coupling_regime import WLOCK, XSTRUT
from partC_building.ground_motions import ec8_se, load_suite, response_spectrum

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results"
FIT = RESULTS / "error_law_fit.json"
ZETA = 0.05
G = 9.81
EPS_Y = 500.0e3 / 200.0e6
_SA_PERIODS = None
_SA_SUITE = None
_SA_CODE = None
_TW_REF = None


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


def _rho_cqc(wi: float, wj: float, zeta: float = ZETA) -> float:
    """Der Kiureghian cross-modal correlation. r = omega_i / omega_j."""
    if wi <= 0.0 or wj <= 0.0:
        return 0.0
    ratio = wi / wj
    num = 8.0 * zeta * zeta * (1.0 + ratio) * ratio ** 1.5
    den = (1.0 - ratio * ratio) ** 2 + 4.0 * zeta * zeta * ratio * (1.0 + ratio) ** 2
    return num / den


def _load_spectra() -> None:
    global _SA_PERIODS, _SA_SUITE, _SA_CODE, _TW_REF
    if _SA_SUITE is not None:
        return
    periods = np.geomspace(0.02, 3.0, 240)
    suite = load_suite()
    spectra = [response_spectrum(row["accel_g"], float(row["dt"]), periods) for row in suite]
    _SA_PERIODS = periods
    _SA_SUITE = np.mean(np.vstack(spectra), axis=0)
    _SA_CODE = np.asarray(ec8_se(periods, 0.25), dtype=float)
    modal = _read_rows("archetype_modal.csv")
    _TW_REF = float(np.median([float(row["Tw_s"]) for row in modal]))


def _sa(period: float, kind: str) -> float:
    _load_spectra()
    grid = _SA_SUITE if kind == "suite" else _SA_CODE
    log_t = np.log(_SA_PERIODS)
    return float(np.interp(math.log(max(period, 1.0e-4)), log_t, grid))


def _cqc_midspan(mw: float, md: float, kw: float, kd: float, kind: str) -> float:
    mass = np.diag([mw, md])
    stiff = np.array([[kw + kd, -kd], [-kd, kd]], dtype=float)
    vals, vecs = eigh(stiff, mass)
    modes = []
    ones = np.array([1.0, 1.0])
    for index in np.argsort(vals):
        lam = float(vals[index])
        if lam <= 0.0:
            continue
        phi = vecs[:, index]
        modal_mass = float(phi @ mass @ phi)
        gamma = float(phi @ mass @ ones) / modal_mass
        omega = math.sqrt(lam)
        period = 2.0 * math.pi / omega
        sd = (_sa(period, kind) * G) / (omega * omega)
        modes.append((omega, gamma * float(phi[1]) * sd))
    total = 0.0
    for i, (wi, ui) in enumerate(modes):
        for wj, uj in modes:
            total += _rho_cqc(wi, wj) * ui * uj
    return math.sqrt(max(total, 0.0))


def _midspan(alpha: float, rho: float, scale: float, tw: float, kind: str) -> float:
    """Mid-span spectral displacement, metres. Masses keep Tw and Td."""
    omega_w = 2.0 * math.pi / tw
    kw = omega_w * omega_w
    md = alpha * rho * rho
    if math.isinf(scale):
        total = 1.0 + md
        omega = math.sqrt(kw / total)
        period = 2.0 * math.pi / omega
        return (_sa(period, kind) * G) / (omega * omega)
    return _cqc_midspan(1.0, md, kw, alpha * scale * kw, kind)


def two_dof_error(
    alpha: float,
    rho: float,
    scale: float,
    ag: float = 0.25,
    tw: float | None = None,
    kind: str = "suite",
    mu: float = 1.0,
) -> float:
    """Percent error in mid-span CQC displacement against the uncracked diaphragm.

    ag does not change the percent error: both the suite-mean and the code
    spectrum are fixed shapes, and a uniform scale cancels in the ratio.
    mu > 1 lengthens the wall period and softens K_w, which is the MCE
    secant adjustment. K_d is unchanged.
    """
    del ag
    if alpha <= 0.0 or rho <= 0.0 or mu <= 0.0:
        return float("nan")
    _load_spectra()
    if tw is None:
        tw = _TW_REF
    tw_eff = tw * math.sqrt(mu)
    rho_eff = rho / math.sqrt(mu)
    alpha_eff = alpha * mu
    truth = _midspan(alpha_eff, rho_eff, 1.0, tw_eff, kind)
    trial = _midspan(alpha_eff, rho_eff, scale, tw_eff, kind)
    if truth == 0.0:
        return float("nan")
    return (trial - truth) / truth * 100.0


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


def _ductility_table() -> dict:
    """Median peak steel strain over eps_y on the uncracked reference, by plan and ag."""
    groups: dict[tuple, list[float]] = {}
    for row in _read_rows("nltha_matrix_full.csv"):
        if row["diaphragm_model"] != "s8r_uncracked":
            continue
        if str(row["converged"]).lower() != "true":
            continue
        samples = []
        for name in ("peak_wall_steel_strain", "peak_col_steel_strain"):
            text = row.get(name, "")
            if text in ("", None):
                continue
            value = float(text)
            if value == value:
                samples.append(value)
        if not samples:
            continue
        key = (row["archetype"], float(row["intensity_ag"]))
        groups.setdefault(key, []).append(max(samples))
    return {
        key: max(1.0, float(np.median(values)) / EPS_Y)
        for key, values in groups.items()
    }


def fit() -> dict:
    errors = _read_rows("nltha_rom_errors.csv")
    modal = _read_rows("archetype_modal.csv")
    by_arch = {row["archetype"]: row for row in modal}
    ductility = _ductility_table()
    points = []
    for row in errors:
        if row["reference"] != "s8r_uncracked" or row["edp"] != "midspan_drift":
            continue
        arch = by_arch[row["archetype"]]
        alpha = float(arch["alpha"])
        rho = float(arch["Td_over_Tw"])
        tw = float(arch["Tw_s"])
        observed = float(row["median_pct"])
        intensity = float(row["intensity_ag"])
        scale = {
            "rigid": math.inf,
            "rom_xstrut": 1.0 + XSTRUT,
            "rom_wlock": 1.0 + WLOCK,
            "s8r_cracked": 0.5,
        }[row["diaphragm_model"]]
        mu = ductility.get((row["archetype"], intensity), 1.0)
        points.append({
            "archetype": row["archetype"],
            "intensity_ag": intensity,
            "diaphragm_model": row["diaphragm_model"],
            "alpha": alpha,
            "Td_over_Tw": rho,
            "Tw_s": tw,
            "mu": mu,
            "observed_median_pct": observed,
            "appendage_pct": appendage_error(rho, scale),
            "two_dof_pct": two_dof_error(alpha, rho, scale, tw=tw, kind="suite"),
            "two_dof_code_pct": two_dof_error(alpha, rho, scale, tw=tw, kind="code"),
            "two_dof_ductility_pct": two_dof_error(alpha, rho, scale, tw=tw, kind="suite", mu=mu),
        })
    observed = np.array([row["observed_median_pct"] for row in points], dtype=float)
    scores = {
        "appendage": _r2(np.array([row["appendage_pct"] for row in points]), observed),
        "two_dof": _r2(np.array([row["two_dof_pct"] for row in points]), observed),
        "two_dof_code": _r2(np.array([row["two_dof_code_pct"] for row in points]), observed),
        "two_dof_ductility": _r2(np.array([row["two_dof_ductility_pct"] for row in points]), observed),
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
        "combination": "CQC, Der Kiureghian rho_12, zeta 0.05",
        "spectrum": (
            "11-record suite-mean Sa for two_dof and two_dof_ductility; "
            "EN 1998-1 Type 1 soil B for two_dof_code. "
            "Periods are the coupled 2DOF eigenvalues at the archetype Tw."
        ),
        "Tw_ref_s": float(np.median([float(row["Tw_s"]) for row in modal])),
        "eps_y": EPS_Y,
        "analytical_thresholds_vs_Td_over_Tw": _thresholds("two_dof", alpha_ref),
        "analytical_thresholds_vs_alpha": _alpha_thresholds("two_dof", rho_ref),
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
