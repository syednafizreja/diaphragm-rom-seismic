"""Physics checks for the wall-frame engine, before the 11-record sweep.

1. Harmonic spectrum error and the saved EN 1998-1 clause 3.2.3.1.2 result.
2. Closed-form 2DOF frequencies against the elastic OpenSees storey.
3. Wall fiber yield moment against the OpenSees section.
4. The same 22 cases, read from results/nltha_matrix_full.csv at ag = 0.25 g
   on the shortest record: rigid, cracked S8R and w-lock on every archetype,
   plus uncracked S8R on the 3-storey L/B = 4 plan.
5. The existing suite and nonlinear-frame checks still exit 0.

Does not rewrite part A, part B, or the printed validation output.
"""
from __future__ import annotations

import csv
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from partC_building.ground_motions import harmonic_benchmark, load_suite, suite_summary  # noqa: E402
from partC_building.wall_frame_nltha import (  # noqa: E402
    FACTORS,
    SMOKE_VARIANTS,
    archetype_by_name,
    archetypes,
    build,
    diaphragm_discretization_factor,
    gravity,
    kd_variant,
    modal_pair,
    static_lateral,
    two_dof_check,
    yield_wall,
)

PY = Path(sys.executable)
MATRIX = ROOT / "results" / "nltha_matrix_full.csv"


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise SystemExit(message)


def _existing() -> None:
    for name in ("check_suite.py", "check_nonlinear_frame.py"):
        script = ROOT / "partE_validation" / name
        result = subprocess.run([str(PY), str(script)], cwd=ROOT)
        _require(result.returncode == 0, f"{name} exited {result.returncode}")


def _smoke(record: dict) -> list[dict]:
    """The 22 short-record cases, read from the finished matrix.

    The matrix stores peak_midspan_drift. That column is the check's
    mid-span drift. The analyses are not run again.
    """
    _require(MATRIX.exists(), "nltha_matrix_full.csv is missing")
    wanted = [(arch.name, variant) for arch in archetypes() for variant in SMOKE_VARIANTS]
    wanted.append(("dual_L4_3s", "s8r_uncracked"))
    gm_id = int(record["suite_index"])
    found = {}
    with MATRIX.open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            if abs(float(row["intensity_ag"]) - 0.25) > 1.0e-9:
                continue
            if int(float(row["gm_id"])) != gm_id:
                continue
            found[(row["archetype"], row["diaphragm_model"])] = row
    runs = []
    for name, variant in wanted:
        row = found.get((name, variant))
        _require(row is not None, f"matrix has no {name}/{variant} at ag=0.25 g, gm {gm_id}")
        unbalance = row["max_unbalance_disp"]
        drift = row["peak_midspan_drift"]
        runs.append({
            "name": name,
            "variant": variant,
            "converged": str(row["converged"]).lower() == "true",
            "max_unbalance": float(unbalance) if unbalance not in ("", "nan") else float("inf"),
            "peak_diaphragm_drift_m": float(drift) if drift not in ("", "nan") else float("nan"),
        })
    return runs


def _stiffness_order() -> None:
    """K_cracked < K_xstrut < K_uncracked < K_wlock on one plan.

    The X-strut deflects more than the shell, so it is softer. Locking w
    deflects less than the free shell, so it is stiffer. A factor taken
    from the deflection error with the wrong sign fails this order.
    """
    expected = {
        "s8r_cracked": 0.5,
        "rom_xstrut": 0.88699471,
        "s8r_uncracked": 1.0,
        "rom_wlock": 2.39952438,
    }
    for name, factor in expected.items():
        _require(FACTORS[name] == factor, f"{name} factor {FACTORS[name]} is not {factor}")
    length, depth = 24.0, 18.0
    cracked, xstrut, uncracked, wlock = (
        kd_variant(length, depth, name)
        for name in ("s8r_cracked", "rom_xstrut", "s8r_uncracked", "rom_wlock")
    )
    _require(
        cracked < xstrut < uncracked < wlock,
        f"stiffness order is {cracked}, {xstrut}, {uncracked}, {wlock}",
    )


def _static() -> float:
    arch = archetype_by_name("dual_L4_3s")
    scale = diaphragm_discretization_factor(arch.n_bay)
    model = build(arch, "s8r_uncracked", scale)
    gravity()
    return static_lateral(model)["rel"]


def main() -> None:
    _stiffness_order()
    harm = harmonic_benchmark()
    _require(harm["Sa_rel"] < 0.001, f"harmonic Sa error {harm['Sa_rel']}")
    spec = suite_summary()
    _require(spec.get("passed") is True, f"spectrum clause failed: {spec.get('reason', spec.get('min_ratio_mean_over_Se'))}")
    _require(spec["n_records"] == 11, "suite does not contain 11 records")
    modes = two_dof_check()
    _require(modes["rel"] < 0.005, f"2DOF period error {modes['rel']}")
    wall = yield_wall()
    _require(wall["rel"] < 0.005, f"wall yield error {wall['rel']}")
    _require(abs(wall["axial_kN"]) < 1.0, f"wall axial residual {wall['axial_kN']}")
    static_rel = _static()
    _require(static_rel < 1.0e-6, f"base shear equilibrium {static_rel}")
    pairs = [modal_pair(arch) for arch in archetypes()]
    by_name = {row["name"]: row for row in pairs}
    _require(by_name["bare_3s"]["alpha"] > 50.0, "bare frame is not on the rigid plateau")
    _require(by_name["dual_L4_3s"]["alpha"] < 0.10, "L/B = 4 three-storey plan is not flexible")
    suite = load_suite()
    record = min(suite, key=lambda row: len(row["accel_g"]))
    runs = _smoke(record)
    _require(len(runs) == 22, f"smoke returned {len(runs)} runs")
    failed = [row for row in runs if not row["converged"]]
    _require(not failed, "smoke did not converge: " + ", ".join(f"{r['name']}/{r['variant']}" for r in failed))
    worst = max(row["max_unbalance"] for row in runs)
    _require(worst <= 1.0e-2, f"unbalanced norm {worst}")
    keyed = {(row["name"], row["variant"]): row for row in runs}
    wlock = keyed[("dual_L4_3s", "rom_wlock")]["peak_diaphragm_drift_m"]
    truth = keyed[("dual_L4_3s", "s8r_uncracked")]["peak_diaphragm_drift_m"]
    _require(truth > 0.0, "uncracked mid-span drift is zero")
    drift_err = (wlock - truth) / truth
    _existing()
    events = ", ".join(f"{row['event']} {row['year']}" for row in suite)
    print(f"source: ESM 3.0, 11 real records ({events})")
    mce = spec.get("ag_0p35", {})
    print(
        f"EN 1998-1 3.2.3.1.2 min mean/Se = {spec['min_ratio_mean_over_Se']:.4f} "
        f"at ag=0.25 g; ag=0.35 g min = {mce.get('min_ratio_mean_over_Se')}"
    )
    for row in pairs:
        print(
            f"{row['name']:12} alpha={row['alpha']:.6g}  "
            f"Td/Tw={row['T_d_s'] / row['T_w_s']:.4f}"
        )
    print(
        f"smoke: 22/22 converged on {record['event']} {record['year']} "
        f"{record['component']}, max unbalance={worst:.3e}; "
        f"dual_L4_3s peak_midspan_drift rom_wlock vs s8r_uncracked = {drift_err:.4%}; "
        f"harmonic {harm['Sa_rel']:.3e}, 2DOF {modes['rel']:.3e}, "
        f"wall My {wall['rel']:.3e}, base shear {static_rel:.3e}"
    )


if __name__ == "__main__":
    main()
