"""Static checks plotted in figure 4. OpenSees only. A step that does not converge ends the curve."""
from __future__ import annotations

import csv
from pathlib import Path

import openseespy.opensees as ops

from partC_building.wall_frame_nltha import (
    _define_materials,
    _laws,
    archetype_by_name,
    build,
    gravity,
    wall_fibers,
    yield_wall,
)

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results"
PUSH = RESULTS / "bare_3s_pushover.csv"
CYCLIC = RESULTS / "bare_3s_cyclic.csv"
WALL = RESULTS / "wall_moment_curvature.csv"


def _shear(base: list[int]) -> float:
    ops.reactions()
    return -sum(ops.nodeReaction(node, 2) for node in base)


def _static(node: int, dof: int, incr: float) -> bool:
    ops.wipeAnalysis()
    ops.constraints("Transformation")
    ops.numberer("RCM")
    ops.system("BandGeneral")
    ops.test("NormDispIncr", 1.0e-5, 40, 0)
    ops.algorithm("KrylovNewton")
    ops.integrator("DisplacementControl", node, dof, incr)
    ops.analysis("Static")
    if ops.analyze(1) == 0:
        return True
    ops.algorithm("ModifiedNewton")
    return ops.analyze(1) == 0


def bare_curves() -> None:
    arch = archetype_by_name("bare_3s")
    model = build(arch, "rigid", 1.0)
    gravity()
    roof = 70_000 + arch.n_storey
    ops.timeSeries("Linear", 3)
    ops.pattern("Plain", 3, 3)
    ops.load(roof, 0.0, 1.0, 0.0, 0.0, 0.0, 0.0)
    height = arch.height
    step = 0.00015 * height
    rows = []
    target = 0.015 * height
    for _ in range(400):
        if abs(ops.nodeDisp(roof, 2)) >= target:
            break
        sign = 1.0 if ops.nodeDisp(roof, 2) >= 0.0 or not rows else 1.0
        if not _static(roof, 2, sign * step):
            break
        drift = ops.nodeDisp(roof, 2) / height
        rows.append((drift, _shear(model.base)))
    _write(PUSH, ("roof_drift", "base_shear_kN"), rows)
    ops.wipe()

    model = build(arch, "rigid", 1.0)
    gravity()
    ops.timeSeries("Linear", 3)
    ops.pattern("Plain", 3, 3)
    ops.load(roof, 0.0, 1.0, 0.0, 0.0, 0.0, 0.0)
    amplitudes = (0.0025, 0.005, 0.010)
    cycle_rows = []
    position = 0.0
    failed = False
    for amp in amplitudes:
        for goal in (amp, -amp, 0.0):
            target_u = goal * height
            while not failed and abs(position - target_u) > 0.6 * step:
                incr = step if target_u > position else -step
                if abs(target_u - position) < abs(incr):
                    incr = target_u - position
                if not _static(roof, 2, incr):
                    failed = True
                    break
                position = ops.nodeDisp(roof, 2)
                cycle_rows.append((amp, position / height, _shear(model.base)))
    _write(CYCLIC, ("amplitude", "roof_drift", "base_shear_kN"), cycle_rows)
    ops.wipe()


def wall_curve() -> None:
    found = yield_wall()
    phi_y = float(found["phi_y"])
    laws = _laws()
    ops.wipe()
    ops.model("basic", "-ndm", 2, "-ndf", 3)
    _define_materials(laws)
    ops.section("Fiber", 1, "-GJ", 1.0)
    for y, _z, area, name in wall_fibers():
        mat = {"cover": 1, "core": 2, "wallcore": 3, "steel": 5}[name]
        ops.fiber(y, 0.0, area, mat)
    ops.node(1, 0.0, 0.0)
    ops.node(2, 0.0, 0.0)
    ops.fix(1, 1, 1, 1)
    ops.fix(2, 0, 1, 0)
    ops.element("zeroLengthSection", 1, 1, 2, 1)
    ops.timeSeries("Linear", 1)
    ops.pattern("Plain", 1, 1)
    ops.load(2, 0.0, 0.0, 1.0)
    goals = []
    for factor in (1.0, 2.0, 4.0):
        goals.extend((factor * phi_y, -factor * phi_y, 0.0))
    rows = []
    phi = 0.0
    for goal in goals:
        pieces = 20
        incr = (goal - phi) / pieces
        for _ in range(pieces):
            ops.wipeAnalysis()
            ops.constraints("Plain")
            ops.numberer("Plain")
            ops.system("BandGeneral")
            ops.test("NormUnbalance", 1.0e-7, 40, 0)
            ops.algorithm("Newton")
            ops.integrator("DisplacementControl", 2, 3, incr if incr != 0.0 else 1.0e-12)
            ops.analysis("Static")
            if ops.analyze(1) != 0:
                ops.algorithm("ModifiedNewton")
                if ops.analyze(1) != 0:
                    _write(WALL, ("curvature_1_per_m", "moment_kNm", "phi_y"), rows)
                    ops.wipe()
                    return
            phi = ops.nodeDisp(2, 3)
            ops.reactions()
            moment = -ops.nodeReaction(1, 3)
            rows.append((phi, moment, phi_y))
    _write(WALL, ("curvature_1_per_m", "moment_kNm", "phi_y"), rows)
    ops.wipe()


def _write(path: Path, header: tuple[str, ...], rows: list[tuple]) -> None:
    path.parent.mkdir(exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(header)
        writer.writerows(rows)


def main() -> None:
    bare_curves()
    wall_curve()
    print(f"wrote {PUSH.name}, {CYCLIC.name}, {WALL.name}", flush=True)


if __name__ == "__main__":
    main()
