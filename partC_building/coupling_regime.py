"""Diaphragm-to-frame stiffness sweep on the nonlinear RC frame.

alpha = K_d / K_f. K_f is the ground-storey frame stiffness printed in
results/diaphragm_stiffness_audit.csv. Each finite alpha builds the verified
three-frame model with that spring. The rigid row uses equalDOF.

Ten values are spaced logarithmically from 0.1 to 100. Three more are the
audit anchors at the 6.6 m bay, rounded half-up to three decimals. The run
pushes to 1.0% roof drift and records the shear split and the peak storey
drift at 0.5% and at 1.0%.

A mispredicted spring is the same analysis with K_d multiplied by the
stiffness ratio K_test/K_S8R. The 0.50 m X-strut is 0.88699471, because
u_S8R/u_xstrut = 0.11915/0.13433. The w-lock is 2.39952438, because
u_free/u_wlock = 0.02018/0.00841 on the same risen shell. A third spring
is 0.50 K_d. alpha_crit is the log-interpolated stiffness ratio below which
that 50% error moves the interior shear share or the peak interstorey drift
by more than 5% at either roof drift. The printed deflection errors
+12.74% and -51.75% are not these factors. -51.75% is the w-locked shell
against the Timoshenko beam.
"""
from __future__ import annotations

import csv
import json
import math
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

import numpy as np

import openseespy.opensees as ops

from partC_building.rc_frame_nonlinear import (
    PUSH_STEP,
    _attempt,
    _lateral_pattern,
    _prepare,
    _state,
)

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results"
AUDIT = RESULTS / "diaphragm_stiffness_audit.csv"
SWEEP_CSV = RESULTS / "coupling_regime_sweep.csv"
THRESHOLD_JSON = RESULTS / "coupling_threshold.json"

ALPHA_MIN = 0.1
ALPHA_MAX = 100.0
N_LOG = 10
# Extra stiffness ratios that bracket the 5% contour. The ten-point grid
# from 0.1 to 100 sits on the plateau side of that contour.
SEARCH_ALPHAS = (1.0e-4, 3.0e-4, 1.0e-3, 1.0e-2, 0.02, 0.04, 0.06, 0.08)
DRIFTS = (0.005, 0.010)
LIMIT = 0.05
# K_test/K_S8R. Stiffness is inverse to mid-span deflection under the same load.
# X-strut: flat plate, L = 12 m, 0.50 m panel, u_S8R = 0.11915 mm, u_xstrut = 0.13433 mm.
# w-lock: rise 0.60 m, t = 54.9 mm, 3 m shell, u_free = 0.02018 mm, u_wlock = 0.00841 mm.
K_XSTRUT = 0.88699471
K_WLOCK = 2.39952438
# The sweep multiplies K_d by (1 + factor). These two recover the ratios above.
XSTRUT = K_XSTRUT - 1.0
WLOCK = K_WLOCK - 1.0
HALF = -0.50
if (1.0 + XSTRUT) != K_XSTRUT or (1.0 + WLOCK) != K_WLOCK:
    raise RuntimeError("stiffness ratio did not survive the (1 + factor) form")
PERTURBATIONS = (
    ("xstrut", XSTRUT),
    ("wlock", WLOCK),
    ("half", HALF),
)

COLUMNS = [
    "alpha",
    "kind",
    "Kd_N_per_m",
    "Kf_N_per_m",
    "T1_s",
    "share_ext0_0p5",
    "share_int_0p5",
    "share_ext1_0p5",
    "share_ext0_1p0",
    "share_int_1p0",
    "share_ext1_1p0",
    "idr_peak_0p5",
    "idr_peak_1p0",
    "base_shear_kN_0p5",
    "base_shear_kN_1p0",
    "err_share_int_pct_xstrut_0p5",
    "err_idr_pct_xstrut_0p5",
    "err_share_int_pct_xstrut_1p0",
    "err_idr_pct_xstrut_1p0",
    "err_share_int_pct_wlock_0p5",
    "err_idr_pct_wlock_0p5",
    "err_share_int_pct_wlock_1p0",
    "err_idr_pct_wlock_1p0",
    "err_share_int_pct_half_0p5",
    "err_idr_pct_half_0p5",
    "err_share_int_pct_half_1p0",
    "err_idr_pct_half_1p0",
    "shift_xstrut_pct",
    "shift_wlock_pct",
    "shift_half_pct",
]


def _kf_and_anchors() -> tuple[float, list[float]]:
    with AUDIT.open(encoding="utf-8", newline="") as handle:
        rows = [
            row for row in csv.DictReader(handle)
            if row["record"] == "coupling" and row["L_m"] == "6.6"
        ]
    by_case = {row["case"]: row for row in rows}
    kf = float(by_case["naive_rom"]["K_f_N_per_m"])
    raw = {
        "naive_rom": by_case["naive_rom"]["alpha_rom"],
        "continuum_s8r": by_case["continuum_s8r"]["alpha_continuum"],
        "cracked_ec8": by_case["cracked_ec8"]["alpha_continuum"],
    }
    quantum = Decimal("0.001")
    anchors = [
        float(Decimal(raw[name]).quantize(quantum, rounding=ROUND_HALF_UP))
        for name in ("naive_rom", "continuum_s8r", "cracked_ec8")
    ]
    return kf, anchors


def log_alphas() -> list[float]:
    return [float(value) for value in np.geomspace(ALPHA_MIN, ALPHA_MAX, N_LOG)]


def finite_alphas() -> list[tuple[float, str]]:
    _kf, anchors = _kf_and_anchors()
    rows = [(alpha, "log") for alpha in log_alphas()]
    for alpha in anchors:
        rows.append((alpha, "anchor"))
    for alpha in SEARCH_ALPHAS:
        rows.append((alpha, "search"))
    rows.sort(key=lambda item: item[0])
    return rows


def _attempt_extra(control: int, du: float) -> bool:
    """Extra solvers used only after the verified attempt has already failed."""
    for algo, test, tol, iters in (
        ("NewtonLineSearch", "NormDispIncr", 1.0e-5, 40),
        ("KrylovNewton", "NormDispIncr", 1.0e-4, 50),
        ("ModifiedNewton", "EnergyIncr", 1.0e-6, 40),
        ("Newton", "NormUnbalance", 1.0e-4, 30),
    ):
        ops.algorithm(algo)
        ops.test(test, tol, iters, 0)
        if ops.analyze(1) == 0:
            return True
    return False


def _push_to(building, u0, ref, drift: float, points: list[dict], step: float) -> None:
    target = u0[1][-1] + drift * building.height
    control = building.control
    direction = 1.0 if target >= ops.nodeDisp(control, 1) else -1.0
    du = direction * step * building.height
    guard = 0
    while (target - ops.nodeDisp(control, 1)) * direction > 1.0e-8:
        guard += 1
        if guard > 8000:
            raise RuntimeError(f"pushover step limit before roof drift {drift}")
        left = target - ops.nodeDisp(control, 1)
        du = direction * min(abs(du), abs(left))
        if _attempt(control, du) or _attempt_extra(control, du):
            state = _state(building, ref, u0)
            state["step"] = len(points)
            points.append(state)
            if abs(du) < step * building.height:
                du = direction * min(step * building.height, abs(du) * 1.5)
            continue
        du *= 0.5
        if abs(du) < step * building.height / 2048.0:
            reached = points[-1]["roof_drift"] if points else 0.0
            raise RuntimeError(
                f"pushover stopped before roof drift {drift} at {reached:.6g}"
            )


def _shares(shear: list[float]) -> tuple[float, float, float]:
    total = sum(shear)
    if total == 0.0:
        raise RuntimeError("base shear is zero at a drift station")
    return tuple(value / total for value in shear)


def _station(building, u0, ref, drift: float, points: list[dict], step: float) -> dict:
    _push_to(building, u0, ref, drift, points, step)
    state = points[-1]
    if abs(state["roof_drift"] - drift) > 1.0e-6:
        raise RuntimeError(
            f"roof drift {state['roof_drift']} is not {drift}"
        )
    ext0, interior, ext1 = _shares(state["shear_kN"])
    return {
        "share_ext0": ext0,
        "share_int": interior,
        "share_ext1": ext1,
        "idr_peak": state["idr_max"],
        "base_shear_kN": state["base_shear_kN"],
        "roof_drift": state["roof_drift"],
    }


def _analyse_once(kd_n_per_m: float | None, step: float) -> dict:
    if kd_n_per_m is None:
        building, u0, modes = _prepare("rigid")
    else:
        building, u0, modes = _prepare("continuum_s8r", float(kd_n_per_m))
    ref = _lateral_pattern(building)
    points: list[dict] = []
    stations = {
        drift: _station(building, u0, ref, drift, points, step) for drift in DRIFTS
    }
    return {"T1_s": modes[0][0], "stations": stations}


def analyse_kd(kd_n_per_m: float | None) -> dict:
    """Gravity, T1, then roof drift 0.5% and 1.0% on one stiffness.

    The first attempt uses the verified pushover step. A stalled step is
    rebuilt on a finer step. Successful steps keep the verified solver.
    """
    errors = []
    for step in (PUSH_STEP, PUSH_STEP / 5.0, PUSH_STEP / 20.0):
        try:
            return _analyse_once(kd_n_per_m, step)
        except RuntimeError as exc:
            errors.append(f"step {step:.4g}: {exc}")
    raise RuntimeError(" ; ".join(errors))


def _pct(new: float, old: float) -> float:
    if old == 0.0:
        raise RuntimeError("relative error against a zero base value")
    return 100.0 * (new - old) / old


def _shift_pct(errors: list[float]) -> float:
    return max(abs(value) for value in errors)


def _row_from_pair(alpha: float, kind: str, kf: float, base: dict, perturbed: dict[str, dict]) -> dict:
    kd = "" if kind == "rigid" else f"{alpha * kf:.8e}"
    row = {
        "alpha": "rigid" if kind == "rigid" else f"{alpha:.10g}",
        "kind": kind,
        "Kd_N_per_m": kd,
        "Kf_N_per_m": f"{kf:.8e}",
        "T1_s": f"{base['T1_s']:.10g}",
    }
    for drift, tag in ((0.005, "0p5"), (0.010, "1p0")):
        station = base["stations"][drift]
        row[f"share_ext0_{tag}"] = f"{station['share_ext0']:.8g}"
        row[f"share_int_{tag}"] = f"{station['share_int']:.8g}"
        row[f"share_ext1_{tag}"] = f"{station['share_ext1']:.8g}"
        row[f"idr_peak_{tag}"] = f"{station['idr_peak']:.8g}"
        row[f"base_shear_kN_{tag}"] = f"{station['base_shear_kN']:.8g}"
    names = [name for name, _factor in PERTURBATIONS if name in perturbed]
    if kind == "rigid":
        names = []
    for name, _factor in PERTURBATIONS:
        if name in names:
            continue
        for tag in ("0p5", "1p0"):
            row[f"err_share_int_pct_{name}_{tag}"] = ""
            row[f"err_idr_pct_{name}_{tag}"] = ""
        row[f"shift_{name}_pct"] = ""
    for name in names:
        errors = []
        for drift, tag in ((0.005, "0p5"), (0.010, "1p0")):
            base_s = base["stations"][drift]
            pert_s = perturbed[name]["stations"][drift]
            share_err = _pct(pert_s["share_int"], base_s["share_int"])
            idr_err = _pct(pert_s["idr_peak"], base_s["idr_peak"])
            row[f"err_share_int_pct_{name}_{tag}"] = f"{share_err:.8g}"
            row[f"err_idr_pct_{name}_{tag}"] = f"{idr_err:.8g}"
            errors.extend((share_err, idr_err))
        row[f"shift_{name}_pct"] = f"{_shift_pct(errors):.8g}"
    return row


def _cross(a0: float, s0: float, a1: float, s1: float, limit_pct: float) -> float:
    span = s1 - s0
    fraction = (limit_pct - s0) / span
    log_a = math.log(a0) + fraction * (math.log(a1) - math.log(a0))
    return math.exp(log_a)


def alpha_crit_from_rows(rows: list[dict], limit_pct: float = 5.0) -> dict:
    """Log-interpolate both 5% contours of shift_half_pct.

    alpha_crit is the upper edge: below it, and above the floor, a 50%
    spring error exceeds the limit. alpha_floor is the lower edge, where
    the spring is already too small for that percentage error to matter.
    """
    points = []
    for row in rows:
        if row["kind"] == "rigid" or row["shift_half_pct"] == "":
            continue
        points.append((float(row["alpha"]), float(row["shift_half_pct"])))
    points.sort(key=lambda item: item[0])
    if len(points) < 2:
        raise RuntimeError("the sweep needs at least two finite alphas")
    descending = all(points[i][1] >= points[i + 1][1] - 1.0e-9 for i in range(len(points) - 1))
    rising = []
    falling = []
    for (a0, s0), (a1, s1) in zip(points, points[1:]):
        if s0 == s1:
            continue
        if (s0 - limit_pct) * (s1 - limit_pct) < 0.0 or s0 == limit_pct or s1 == limit_pct:
            if s1 < s0:
                falling.append(_cross(a0, s0, a1, s1, limit_pct))
            elif s1 > s0:
                rising.append(_cross(a0, s0, a1, s1, limit_pct))
    if falling:
        bound = "interpolated"
        crit = max(falling)
    else:
        bound = "above_grid" if any(shift > limit_pct for _alpha, shift in points) else "below_grid"
        crit = None
    floor = min(rising) if rising else None
    low = min(points, key=lambda item: item[0])
    return {
        "alpha_crit": crit,
        "alpha_floor": floor,
        "bound": bound,
        "monotonic_nonincreasing": descending,
        "n_crossings": len(rising) + len(falling),
        "low_alpha": low[0],
        "low_shift_half_pct": low[1],
        "limit_pct": limit_pct,
    }


def _threshold_document(rows: list[dict], kf: float, anchors: list[float]) -> dict:
    found = alpha_crit_from_rows(rows)
    low = min(
        (row for row in rows if row["kind"] == "log"),
        key=lambda row: float(row["alpha"]),
    )
    peak = max(
        (row for row in rows if row["shift_half_pct"] != ""),
        key=lambda row: float(row["shift_half_pct"]),
    )
    anchors_out = []
    for alpha in anchors:
        match = next(row for row in rows if row["kind"] == "anchor" and abs(float(row["alpha"]) - alpha) < 1.0e-9)
        anchors_out.append({
            "alpha": alpha,
            "T1_s": float(match["T1_s"]),
            "share_int_1p0": float(match["share_int_1p0"]),
            "idr_peak_1p0": float(match["idr_peak_1p0"]),
            "shift_half_pct": float(match["shift_half_pct"]),
            "shift_wlock_pct": float(match["shift_wlock_pct"]),
            "shift_xstrut_pct": float(match["shift_xstrut_pct"]),
        })
    return {
        "Kf_N_per_m": kf,
        "alpha_log": log_alphas(),
        "anchors": anchors,
        "xstrut_factor": K_XSTRUT,
        "wlock_factor": K_WLOCK,
        "half_factor": 1.0 + HALF,
        "limit_relative": LIMIT,
        "definition": (
            "alpha_crit is the upper log-interpolated alpha at which a spring "
            "of 0.50 K_d changes the interior-frame shear share, or the peak "
            "interstorey drift, by 5% at roof drift 0.5% or 1.0%. "
            "alpha_floor is the lower contour. Between those two edges the "
            "50% error exceeds 5%. Above alpha_crit the same error stays "
            "inside 5%, including the anchor band."
        ),
        "alpha_crit": found["alpha_crit"],
        "alpha_floor": found["alpha_floor"],
        "bound": found["bound"],
        "monotonic_nonincreasing": found["monotonic_nonincreasing"],
        "n_crossings": found["n_crossings"],
        "low_alpha": {
            "alpha": float(low["alpha"]),
            "shift_half_pct": float(low["shift_half_pct"]),
            "shift_wlock_pct": float(low["shift_wlock_pct"]),
            "shift_xstrut_pct": float(low["shift_xstrut_pct"]),
            "err_share_int_pct_half_1p0": float(low["err_share_int_pct_half_1p0"]),
            "err_idr_pct_half_1p0": float(low["err_idr_pct_half_1p0"]),
            "err_share_int_pct_wlock_1p0": float(low["err_share_int_pct_wlock_1p0"]),
            "err_idr_pct_wlock_1p0": float(low["err_idr_pct_wlock_1p0"]),
            "share_int_1p0": float(low["share_int_1p0"]),
            "idr_peak_1p0": float(low["idr_peak_1p0"]),
            "T1_s": float(low["T1_s"]),
        },
        "peak_half": {
            "alpha": float(peak["alpha"]),
            "kind": peak["kind"],
            "shift_half_pct": float(peak["shift_half_pct"]),
            "err_share_int_pct_half_1p0": float(peak["err_share_int_pct_half_1p0"]),
            "err_idr_pct_half_1p0": float(peak["err_idr_pct_half_1p0"]),
            "share_int_1p0": float(peak["share_int_1p0"]),
            "idr_peak_1p0": float(peak["idr_peak_1p0"]),
            "T1_s": float(peak["T1_s"]),
        },
        "anchors_result": anchors_out,
    }


def run_sweep() -> list[dict]:
    kf, anchors = _kf_and_anchors()
    rows = []
    jobs = finite_alphas() + [(float("inf"), "rigid")]
    for alpha, kind in jobs:
        label = "rigid" if kind == "rigid" else f"{alpha:.6g}"
        print(f"alpha {label} ({kind})", flush=True)
        if kind == "rigid":
            base = analyse_kd(None)
            perturbed = {}
            value = float("nan")
        else:
            value = alpha
            base = analyse_kd(alpha * kf)
            perturbed = {}
            factors = PERTURBATIONS if kind in ("log", "anchor") else (("half", HALF),)
            for name, factor in factors:
                perturbed[name] = analyse_kd(alpha * (1.0 + factor) * kf)
        row = _row_from_pair(value, kind, kf, base, perturbed)
        rows.append(row)
        write_checkpoint(rows)
        if kind != "rigid":
            print(
                f"  T1 {row['T1_s']}  Vint {row['share_int_1p0']}  "
                f"IDR {row['idr_peak_1p0']}  half-shift {row['shift_half_pct']} %",
                flush=True,
            )
        else:
            print(f"  T1 {row['T1_s']}  Vint {row['share_int_1p0']}", flush=True)
    return rows


def write_checkpoint(rows: list[dict]) -> None:
    RESULTS.mkdir(exist_ok=True)
    with SWEEP_CSV.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerows(rows)


def write_results(rows: list[dict]) -> None:
    write_checkpoint(rows)
    kf, anchors = _kf_and_anchors()
    document = _threshold_document(rows, kf, anchors)
    THRESHOLD_JSON.write_text(json.dumps(document, indent=2) + "\n", encoding="utf-8")
    crit = document["alpha_crit"]
    shown = "none" if crit is None else f"{crit:.6g}"
    print(f"alpha_crit {shown} ({document['bound']})", flush=True)


def main() -> None:
    rows = run_sweep()
    write_results(rows)


if __name__ == "__main__":
    main()
