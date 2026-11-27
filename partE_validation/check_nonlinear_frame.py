"""OpenSees checks for the nonlinear frame. Not one of the ten printed-record checks.

Recomputes the column yield moment, the elastic base-shear balance, and the
four fundamental periods. Compares those periods with results/modal_summary.csv.
Recomputes ductility from results/pushover_curves.csv and loop energy from
results/cyclic_hysteresis.csv. Does not rerun the pushover or the cyclic analysis.
Also reads results/diaphragm_stiffness_audit.csv and requires the recorded
rung-4 tally, the w-lock miss and the two X-strut misses.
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


def main() -> int:
    problems: list[str] = []
    for name in (
        "diaphragm_stiffness_audit.csv",
        "modal_summary.csv",
        "pushover_curves.csv",
        "pushover_metrics.json",
        "cyclic_hysteresis.csv",
        "cyclic_energy.csv",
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
    if problems:
        print("\n".join(problems))
        return 1
    print("NONLINEAR_FRAME_OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
