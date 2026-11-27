"""OpenSees checks for the nonlinear frame. Not one of the ten printed-record checks.

Recomputes the column yield moment, the elastic base-shear balance, and the
four fundamental periods. Compares those periods with results/modal_summary.csv.
Recomputes ductility from results/pushover_curves.csv and loop energy from
results/cyclic_hysteresis.csv. Does not rerun the pushover or the cyclic analysis.
Also reads results/diaphragm_stiffness_audit.csv and requires the recorded
rung-4 tally, the w-lock miss and the two X-strut misses.
Reads the coupling sweep and recomputes its 5% threshold from that file.
Recomputes each sweep period after gravity. Does not rerun the sweep pushover.
"""
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results"
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from partC_building.coupling_regime import (  # noqa: E402
    COLUMNS,
    HALF,
    K_WLOCK,
    K_XSTRUT,
    alpha_crit_from_rows,
    finite_alphas,
    log_alphas,
)
from partC_building.coupling_regime import _kf_and_anchors  # noqa: E402
from partC_building.rc_frame_nonlinear import (  # noqa: E402
    CASES,
    _bilinear,
    _prepare,
    equilibrium_check,
    yield_section,
)


def _fail(problems: list[str], message: str) -> None:
    problems.append(message)


def _audit(problems: list[str]) -> None:
    path = RESULTS / "diaphragm_stiffness_audit.csv"
    with path.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    rung4 = [row for row in rows if row["record"] == "rung4"]
    outside = [row for row in rung4 if row["within_5pct"] == "no"]
    if len(rung4) != 11 or len(outside) != 9:
        _fail(problems, f"rung-4 tally is {len(outside)} of {len(rung4)}, expected 9 of 11")
    wanted = {
        ("xstrut", "+9.83"),
        ("xstrut", "+12.74"),
        ("wlock", "-51.75"),
    }
    found = {(row["record"], row["error_pct_printed"]) for row in rows}
    missing = wanted - found
    if missing:
        _fail(problems, f"audit is missing {sorted(missing)}")
    notes = " ".join(row["notes"] for row in rows if row["record"] == "summary")
    if "9 of 11" not in notes or "-51.75%" not in notes or "+9.83%" not in notes or "+12.74%" not in notes:
        _fail(problems, "audit summary note dropped a recorded miss")


def _section(problems: list[str]) -> None:
    section = yield_section()
    if section["M_rel"] >= 1.0e-3:
        _fail(problems, f"yield moment rel {section['M_rel']:.3e}")
    if section["uniaxial_rel"] >= 1.0e-6:
        _fail(problems, f"uniaxial envelope rel {section['uniaxial_rel']:.3e}")
    if section["phi_y_per_m"] <= 0.0 or section["My_kNm"] <= 0.0:
        _fail(problems, "yield curvature or moment is not positive")
    print(
        f"section My {section['My_kNm']:.3f} rel {section['M_rel']:.3e} "
        f"phi_y {section['phi_y_per_m']:.6g}"
    )


def _equilibrium(problems: list[str]) -> None:
    balance = equilibrium_check()
    if balance["rel"] >= 1.0e-6:
        _fail(problems, f"base shear rel {balance['rel']:.3e}")
    print(f"equilibrium rel {balance['rel']:.3e}")


def _periods(problems: list[str]) -> dict[str, float]:
    path = RESULTS / "modal_summary.csv"
    with path.open(encoding="utf-8", newline="") as handle:
        saved = {row["case"]: row for row in csv.DictReader(handle)}
    live: dict[str, float] = {}
    for case in CASES:
        _building, _u0, modes = _prepare(case)
        periods = [period for period, _mode in modes[:3]]
        live[case] = periods[0]
        row = saved[case]
        for index, key in enumerate(("T1_s", "T2_s", "T3_s")):
            recorded = float(row[key])
            rel = abs(periods[index] - recorded) / recorded
            if rel > 1.0e-4:
                _fail(problems, f"{case} {key} live {periods[index]:.8g} file {recorded:.8g}")
        print(f"T1 {case} {periods[0]:.6f}")
    order = [live["rigid"], live["continuum_s8r"], live["cracked_ec8"]]
    if not (order[0] <= order[1] + 1.0e-6 and order[1] <= order[2] + 1.0e-6):
        _fail(problems, f"period order {order}")
    if not (
        live["rigid"] <= live["naive_rom"] + 1.0e-6
        and live["naive_rom"] <= live["continuum_s8r"] + 1.0e-6
    ):
        _fail(problems, f"naive period {live['naive_rom']} is outside rigid to S8R")
    return live


def _ductility(problems: list[str]) -> None:
    path = RESULTS / "pushover_curves.csv"
    with path.open(encoding="utf-8", newline="") as handle:
        grouped: dict[str, list[dict]] = {}
        for row in csv.DictReader(handle):
            grouped.setdefault(row["case"], []).append(row)
    metrics = json.loads((RESULTS / "pushover_metrics.json").read_text(encoding="utf-8"))
    for case, rows in grouped.items():
        drift = [float(row["roof_drift"]) for row in rows]
        shear = [float(row["base_shear_kN"]) for row in rows]
        line = _bilinear(drift, shear)
        saved = metrics["cases"][case]["bilinear"]["mu"]
        if not (line["mu"] > 0.0):
            _fail(problems, f"{case} ductility {line['mu']}")
        if abs(line["mu"] - saved) > 1.0e-6 * max(abs(saved), 1.0):
            _fail(problems, f"{case} mu live {line['mu']:.8g} file {saved:.8g}")
        print(f"mu {case} {line['mu']:.4f} Vpeak {max(shear):.1f}")


def _energy(problems: list[str]) -> None:
    hyst = RESULTS / "cyclic_hysteresis.csv"
    with hyst.open(encoding="utf-8", newline="") as handle:
        points = list(csv.DictReader(handle))
    with (RESULTS / "cyclic_energy.csv").open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    by_case: dict[str, list[dict]] = {}
    for point in points:
        by_case.setdefault(point["case"], []).append(point)
    for row in rows:
        case = row["case"]
        cycle = int(row["cycle"])
        series = by_case[case]
        block = [point for point in series if int(point["cycle"]) == cycle]
        earlier = [point for point in series if int(point["cycle"]) < cycle]
        if len(block) < 2 or not earlier:
            _fail(problems, f"{case} cycle {cycle} has no loop")
            continue
        path = [earlier[-1], *block]
        disp = [float(point["roof_disp_m"]) for point in path]
        shear = [float(point["base_shear_kN"]) for point in path]
        energy = float(np.trapezoid(shear, disp))
        saved = float(row["energy_kN_m"])
        scale = max(abs(saved), 1.0)
        if abs(energy - saved) > 1.0e-5 * scale:
            _fail(problems, f"{case} cycle {cycle} energy {energy:.8g} file {saved:.8g}")
        if energy <= 0.0:
            _fail(problems, f"{case} cycle {cycle} energy {energy:.8g} is not positive")
    print(f"cyclic loops {len(rows)} all checked")


def _coupling(problems: list[str]) -> None:
    csv_path = RESULTS / "coupling_regime_sweep.csv"
    json_path = RESULTS / "coupling_threshold.json"
    for path in (csv_path, json_path):
        if not path.is_file():
            _fail(problems, f"missing {path.name}")
            return
    with csv_path.open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames != COLUMNS:
            _fail(problems, "coupling sweep columns changed")
            return
        rows = list(reader)
    expected = [(f"{alpha:.10g}", kind) for alpha, kind in finite_alphas()]
    expected.append(("rigid", "rigid"))
    found = [(row["alpha"], row["kind"]) for row in rows]
    if found != expected:
        _fail(problems, f"coupling grid {found} != {expected}")
    logged = [row["alpha"] for row in rows if row["kind"] == "log"]
    expect_log = [f"{alpha:.10g}" for alpha in log_alphas()]
    if logged != expect_log:
        _fail(problems, "the ten log alphas are not geomspace(0.1, 100, 10)")
    kf, anchors = _kf_and_anchors()
    anchor_rows = [float(row["alpha"]) for row in rows if row["kind"] == "anchor"]
    if sorted(anchor_rows) != sorted(anchors):
        _fail(problems, f"anchors {anchor_rows} != {anchors}")
    document = json.loads(json_path.read_text(encoding="utf-8"))
    recomputed = alpha_crit_from_rows(rows)
    file_crit = document["alpha_crit"]
    live_crit = recomputed["alpha_crit"]
    if file_crit is None or live_crit is None:
        if file_crit != live_crit:
            _fail(problems, f"alpha_crit file {file_crit} recomputed {live_crit}")
    elif abs(file_crit - live_crit) > 1.0e-6 * max(abs(live_crit), 1.0):
        _fail(problems, f"alpha_crit file {file_crit} recomputed {live_crit}")
    file_floor = document["alpha_floor"]
    live_floor = recomputed["alpha_floor"]
    if file_floor is None or live_floor is None:
        if file_floor != live_floor:
            _fail(problems, f"alpha_floor file {file_floor} recomputed {live_floor}")
    elif abs(file_floor - live_floor) > 1.0e-6 * max(abs(live_floor), 1.0):
        _fail(problems, f"alpha_floor file {file_floor} recomputed {live_floor}")
    if document["bound"] != recomputed["bound"]:
        _fail(problems, "alpha_crit bound does not match the sweep")
    if document["xstrut_factor"] != K_XSTRUT:
        _fail(problems, "X-strut factor is not K_xstrut/K_S8R = 0.88699471")
    if document["wlock_factor"] != K_WLOCK:
        _fail(problems, "w-lock factor is not K_wlock/K_S8R = 2.39952438")
    if abs(document["half_factor"] - (1.0 + HALF)) > 0.0:
        _fail(problems, "50% factor is not 0.50 K_d")
    for row in rows:
        for tag in ("0p5", "1p0"):
            shares = [float(row[f"share_ext0_{tag}"]), float(row[f"share_int_{tag}"]), float(row[f"share_ext1_{tag}"])]
            if abs(sum(shares) - 1.0) > 1.0e-5:
                _fail(problems, f"{row['alpha']} shear shares at {tag} sum to {sum(shares)}")
            if float(row[f"idr_peak_{tag}"]) <= 0.0:
                _fail(problems, f"{row['alpha']} peak drift at {tag} is not positive")
        if row["kind"] == "rigid":
            continue
        for name in ("xstrut", "wlock", "half"):
            if row[f"shift_{name}_pct"] == "":
                if name == "half" or row["kind"] != "search":
                    _fail(problems, f"{row['alpha']} is missing the {name} shift")
                continue
            errors = []
            for tag in ("0p5", "1p0"):
                errors.append(abs(float(row[f"err_share_int_pct_{name}_{tag}"])))
                errors.append(abs(float(row[f"err_idr_pct_{name}_{tag}"])))
            stated = float(row[f"shift_{name}_pct"])
            if abs(stated - max(errors)) > 1.0e-4:
                _fail(problems, f"{row['alpha']} {name} shift {stated} is not the largest error")
        kd = float(row["Kd_N_per_m"])
        if abs(kd - float(row["alpha"]) * kf) / kf > 1.0e-6:
            _fail(problems, f"{row['alpha']} K_d is not alpha * K_f")
        building, _u0, modes = _prepare("continuum_s8r", kd)
        del building
        live = modes[0][0]
        recorded = float(row["T1_s"])
        if abs(live - recorded) / recorded > 1.0e-4:
            _fail(problems, f"{row['alpha']} T1 live {live:.8g} file {recorded:.8g}")
    rigid = next(row for row in rows if row["kind"] == "rigid")
    _building, _u0, modes = _prepare("rigid")
    del _building
    live = modes[0][0]
    recorded = float(rigid["T1_s"])
    if abs(live - recorded) / recorded > 1.0e-4:
        _fail(problems, f"rigid T1 live {live:.8g} file {recorded:.8g}")
    print(
        f"coupling rows {len(rows)} alpha_crit {document['alpha_crit']} "
        f"low-alpha half-shift {document['low_alpha']['shift_half_pct']} %"
    )


def main() -> int:
    problems: list[str] = []
    for name in (
        "diaphragm_stiffness_audit.csv",
        "modal_summary.csv",
        "pushover_curves.csv",
        "pushover_metrics.json",
        "cyclic_hysteresis.csv",
        "cyclic_energy.csv",
        "coupling_regime_sweep.csv",
        "coupling_threshold.json",
    ):
        if not (RESULTS / name).is_file():
            _fail(problems, f"missing results/{name}")
    if problems:
        print("\n".join(problems))
        return 1
    _audit(problems)
    _section(problems)
    _equilibrium(problems)
    _periods(problems)
    _ductility(problems)
    _energy(problems)
    _coupling(problems)
    if problems:
        print("\n".join(problems))
        return 1
    print("NONLINEAR_FRAME_OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
