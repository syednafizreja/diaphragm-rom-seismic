"""Nonlinear RC frames coupled by the recorded diaphragm stiffness.

Three anchor transverse frames stand on two 6.6 m bays. Each frame is the
ShellBench anchor: spans 7.2, 6.6, 7.2 m, storeys 4.55, 3.6, 3.6, 3.6 m,
columns 600 mm square, beams 300x600 and 300x500. Materials are the anchor
spec: C40 with Ec = 32.5 GPa and design fc = 19.1 MPa, HRB400 fy = 360 MPa,
HPB300 stirrups fy = 270 MPa. The diaphragm spring is K_d from
diaphragm_audit.coupling_kd. OpenSees units are kN and m.
"""
from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import openseespy.opensees as ops
from shellbench.anchor_frame import (
    AXES,
    BEAM_BH_M,
    COLUMN_BH_M,
    COLUMN_SELF_WEIGHT_KN_M,
    JOINT_LOADS_KN,
    LOAD_MODELS,
    SPANS_M,
    SPAN_LABELS,
    STOREY_HEIGHTS_M,
)

from partC_building.diaphragm_audit import coupling_kd, write_audit

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results"
G_GRAV = 9.81
# Design strength and modulus from the anchor spec (X2, X4). Peak strain is set
# so the Concrete02 initial tangent equals Ec. Author to confirm that pairing:
# GB 50010 quotes eps0 = 0.002 on the characteristic curve, not on fc = 19.1 MPa.
FC_KPA = 19.1e3
FT_KPA = 1.71e3
EC = 32.5e6
ES = 2.0e8
FY = 360.0e3
FYH = 270.0e3
# Menegotto-Pinto parameters are the Steel02 defaults.
STEEL_B = 0.01
STEEL_R0 = 18.0
STEEL_CR1 = 0.925
STEEL_CR2 = 0.15
# Tension softening slope. A numerical branch, not a code modulus.
ETS = 1.0e5
LAMBDA = 0.1
EPS_U = -0.0033
CONF_EPS_U = -0.02
COVER = 0.04
AS_COVER = 0.05
# Elastic shear modulus for the section aggregator only.
# ShellBench records G = 0.4 E from GB 50010 cl. 4.1.8 as unverified.
G_SHEAR = 0.4 * EC
K_SHEAR_AGG = 5.0 / 6.0
HOOP_D = 0.010
COL_BAR_D = 0.022
BEAM_BAR_D = 0.025
COL_LEGS = 4
BEAM_LEGS = 2
COL_HOOP_S = 0.100
BEAM_HOOP_S = 0.200
N_IP = 5
BAY = 6.6
FRAME_Y = (0.0, BAY, 2.0 * BAY)
TRIBUTARY = (0.5, 1.0, 0.5)
FRAME_NAMES = ("exterior_0", "interior", "exterior_1")
CASES = ("rigid", "naive_rom", "continuum_s8r", "cracked_ec8")
CYCLIC_CASES = ("rigid", "continuum_s8r", "cracked_ec8")
CYCLIC_AMPS = (0.0025, 0.005, 0.010, 0.015, 0.020)
ROOF_TARGET = 0.030
PUSH_STEP = 0.0004
IDR_LIMITS = (0.005, 0.0075, 0.010)

LOADS = LOAD_MODELS["thesis_text"]


def _bar_area(diameter: float) -> float:
    return math.pi * (0.5 * diameter) ** 2


def mander(fc: float, fyh: float, bc: float, hc: float, spacing: float, n_legs: int,
           n_long: int, long_area: float, long_diameter: float) -> dict:
    """Rectangular-hoop confinement. Mean lateral pressure in the Mander 1988 expression.

    bc and hc are the core widths to the hoop centreline. ke follows the hoop
    arching term in that paper. Author to confirm the mean-pressure reduction
    for a rectangular core, and the 4-leg column tie on a 4-bar section.
    """
    ab = _bar_area(HOOP_D)
    ash = n_legs * ab
    rho_x = ash / (spacing * hc)
    rho_y = ash / (spacing * bc)
    gap = max(bc - long_diameter, 0.0)
    # One clear gap along each face. Four faces on a rectangular core.
    arch = 1.0 - (2.0 * gap ** 2) / (6.0 * bc * hc) - (2.0 * gap ** 2) / (6.0 * bc * hc)
    # The two pairs of faces use the same gap when the bars are the corner bars.
    s_clear = max(spacing - HOOP_D, 1.0e-6)
    space = (1.0 - s_clear / (2.0 * bc)) * (1.0 - s_clear / (2.0 * hc))
    ae_ac = max(arch, 0.0) * max(space, 0.0)
    rho_cc = n_long * long_area / (bc * hc)
    ke = ae_ac / max(1.0 - rho_cc, 1.0e-6)
    ke = min(max(ke, 0.0), 1.0)
    fl = ke * 0.5 * (rho_x + rho_y) * fyh
    if fl <= 0.0 or fc <= 0.0:
        ratio = 1.0
    else:
        x = fl / fc
        ratio = -1.254 + 2.254 * math.sqrt(1.0 + 7.94 * x) - 2.0 * x
        ratio = max(ratio, 1.0)
    return {
        "fcc": fc * ratio,
        "fl": fl,
        "ke": ke,
        "rho_x": rho_x,
        "rho_y": rho_y,
        "ratio": ratio,
    }


def _concrete_params(fc: float, confined: dict | None) -> dict:
    eps0 = -2.0 * fc / EC
    if confined is None:
        return {"fpc": -fc, "epsc0": eps0, "fpcu": -0.2 * fc, "epsU": EPS_U}
    fcc = confined["fcc"]
    eps_c = eps0 * (1.0 + 5.0 * (fcc / fc - 1.0))
    return {"fpc": -fcc, "epsc0": eps_c, "fpcu": -0.2 * fcc, "epsU": CONF_EPS_U}


def concrete_response(eps: float, law: dict) -> tuple[float, float]:
    """Concrete02 monotonic envelope and tangent. Compression is negative."""
    fpc = law["fpc"]
    epsc0 = law["epsc0"]
    fpcu = law["fpcu"]
    eps_u = law["epsU"]
    ec = 2.0 * fpc / epsc0
    if eps >= 0.0:
        ept = FT_KPA / ec
        if eps <= ept:
            return ec * eps, ec
        stress = FT_KPA - ETS * (eps - ept)
        if stress <= 0.0:
            return 0.0, 0.0
        return stress, -ETS
    if eps >= epsc0:
        x = eps / epsc0
        stress = fpc * (2.0 * x - x * x)
        tangent = fpc * (2.0 / epsc0 - 2.0 * eps / epsc0 ** 2)
        return stress, tangent
    if eps >= eps_u:
        tangent = (fpcu - fpc) / (eps_u - epsc0)
        return fpc + tangent * (eps - epsc0), tangent
    return fpcu, 0.0


def steel_response(eps: float) -> tuple[float, float]:
    """Initial Steel02 branch from zero strain. Reversal is not this function."""
    if eps == 0.0:
        return 0.0, ES
    en = ES * eps / FY
    power = (1.0 + abs(en) ** STEEL_R0) ** (1.0 / STEEL_R0)
    stress = STEEL_B * ES * eps + (1.0 - STEEL_B) * ES * eps / power
    # Numerical tangent keeps the section Newton on the same branch.
    deps = 1.0e-8
    stress2, _ = _steel_only(eps + deps)
    return stress, (stress2 - stress) / deps


def _steel_only(eps: float) -> tuple[float, float]:
    en = ES * eps / FY
    power = (1.0 + abs(en) ** STEEL_R0) ** (1.0 / STEEL_R0)
    stress = STEEL_B * ES * eps + (1.0 - STEEL_B) * ES * eps / power
    return stress, ES


def _grid(y0: float, y1: float, z0: float, z1: float, ny: int, nz: int, law: str) -> list[tuple]:
    dy = (y1 - y0) / ny
    dz = (z1 - z0) / nz
    area = abs(dy * dz)
    fibers = []
    for i in range(ny):
        for j in range(nz):
            fibers.append((y0 + (i + 0.5) * dy, z0 + (j + 0.5) * dz, area, law))
    return fibers


def section_fibers(kind: str) -> list[tuple]:
    """Fibers (y, z, area, law). z is the in-plane lever arm."""
    if kind == "column":
        b, h = COLUMN_BH_M
        bar_d = COL_BAR_D
        n_side = 2
        depth_bars = h - 2.0 * AS_COVER
    elif kind == "beam600":
        b, h = BEAM_BH_M["AB"]
        bar_d = BEAM_BAR_D
        n_side = 3
        depth_bars = h - 2.0 * AS_COVER
    elif kind == "beam500":
        b, h = BEAM_BH_M["BC"]
        bar_d = BEAM_BAR_D
        n_side = 3
        depth_bars = h - 2.0 * AS_COVER
    else:
        raise KeyError(kind)
    yb, zb = b / 2.0, h / 2.0
    yc, zc = yb - COVER, zb - COVER
    fibers = _grid(-yc, yc, -zc, zc, 10, 10, "core")
    fibers += _grid(-yb, yb, -zb, -zc, 8, 2, "cover")
    fibers += _grid(-yb, yb, zc, zb, 8, 2, "cover")
    fibers += _grid(-yb, -yc, -zc, zc, 2, 8, "cover")
    fibers += _grid(yc, yb, -zc, zc, 2, 8, "cover")
    area = _bar_area(bar_d)
    ys = [0.0] if n_side == 1 else np.linspace(-(b / 2.0 - AS_COVER), b / 2.0 - AS_COVER, n_side)
    zs = (-depth_bars / 2.0, depth_bars / 2.0)
    for y in ys:
        for z in zs:
            fibers.append((float(y), float(z), area, "steel"))
    return fibers


def _laws() -> dict[str, dict]:
    col_b, col_h = COLUMN_BH_M
    col = mander(
        FC_KPA, FYH, col_b - 2 * COVER, col_h - 2 * COVER, COL_HOOP_S, COL_LEGS,
        4, _bar_area(COL_BAR_D), COL_BAR_D,
    )
    b600 = BEAM_BH_M["AB"]
    beam600 = mander(
        FC_KPA, FYH, b600[0] - 2 * COVER, b600[1] - 2 * COVER, BEAM_HOOP_S, BEAM_LEGS,
        6, _bar_area(BEAM_BAR_D), BEAM_BAR_D,
    )
    b500 = BEAM_BH_M["BC"]
    beam500 = mander(
        FC_KPA, FYH, b500[0] - 2 * COVER, b500[1] - 2 * COVER, BEAM_HOOP_S, BEAM_LEGS,
        6, _bar_area(BEAM_BAR_D), BEAM_BAR_D,
    )
    return {
        "cover": _concrete_params(FC_KPA, None),
        "column": _concrete_params(FC_KPA, col),
        "beam600": _concrete_params(FC_KPA, beam600),
        "beam500": _concrete_params(FC_KPA, beam500),
        "mander_column": col,
        "mander_beam600": beam600,
        "mander_beam500": beam500,
    }


LAWS = _laws()


def _core_name(kind: str) -> str:
    return {"column": "column", "beam600": "beam600", "beam500": "beam500"}[kind]


@dataclass
class FrameLine:
    index: int
    name: str
    tributary: float
    master: dict[int, int] = field(default_factory=dict)
    nodes: dict[tuple[str, int], int] = field(default_factory=dict)
    bases: list[int] = field(default_factory=list)
    columns: list[int] = field(default_factory=list)


@dataclass
class Building:
    case: str
    frames: list[FrameLine]
    control: int
    height: float
    z: list[float]
    mass: list[list[float]]
    vertical_kN: float
    kd_kN_per_m: float


def _ops_section(tag: int, kind: str, core_mat: int, cover_mat: int, steel_mat: int, shear_mat: int) -> None:
    fibers = section_fibers(kind)
    b, h = {
        "column": COLUMN_BH_M,
        "beam600": BEAM_BH_M["AB"],
        "beam500": BEAM_BH_M["BC"],
    }[kind]
    j = 0.14 * b * h ** 3
    ops.section("Fiber", tag, "-GJ", G_SHEAR * j)
    for y, z, area, law in fibers:
        mat = {"core": core_mat, "cover": cover_mat, "steel": steel_mat}[law]
        ops.fiber(y, z, area, mat)
    ops.section("Aggregator", tag + 100, shear_mat, "Vy", shear_mat, "Vz", "-section", tag)
    ops.beamIntegration("Lobatto", tag, tag + 100, N_IP)


def _materials() -> None:
    cover = LAWS["cover"]
    ops.uniaxialMaterial(
        "Concrete02", 1, cover["fpc"], cover["epsc0"], cover["fpcu"], cover["epsU"],
        LAMBDA, FT_KPA, ETS,
    )
    for mat, key in ((2, "column"), (3, "beam600"), (4, "beam500")):
        law = LAWS[key]
        ops.uniaxialMaterial(
            "Concrete02", mat, law["fpc"], law["epsc0"], law["fpcu"], law["epsU"],
            LAMBDA, FT_KPA, ETS,
        )
    ops.uniaxialMaterial("Steel02", 5, FY, ES, STEEL_B, STEEL_R0, STEEL_CR1, STEEL_CR2)
    area = COLUMN_BH_M[0] * COLUMN_BH_M[1]
    ops.uniaxialMaterial("Elastic", 6, G_SHEAR * K_SHEAR_AGG * area)
    _ops_section(1, "column", 2, 1, 5, 6)
    area_b = BEAM_BH_M["AB"][0] * BEAM_BH_M["AB"][1]
    ops.uniaxialMaterial("Elastic", 7, G_SHEAR * K_SHEAR_AGG * area_b)
    _ops_section(2, "beam600", 3, 1, 5, 7)
    area_c = BEAM_BH_M["BC"][0] * BEAM_BH_M["BC"][1]
    ops.uniaxialMaterial("Elastic", 8, G_SHEAR * K_SHEAR_AGG * area_c)
    _ops_section(3, "beam500", 4, 1, 5, 8)


def build(case: str, kd_n_per_m: float | None = None) -> Building:
    ops.wipe()
    ops.model("basic", "-ndm", 3, "-ndf", 6)
    _materials()
    ops.geomTransf("PDelta", 1, 1.0, 0.0, 0.0)
    ops.geomTransf("PDelta", 2, 0.0, 0.0, 1.0)
    z = [0.0]
    for height in STOREY_HEIGHTS_M:
        z.append(z[-1] + height)
    xs = [0.0]
    for span in SPANS_M:
        xs.append(xs[-1] + span)
    frames: list[FrameLine] = []
    tag = 1
    ele = 1
    for f, (y, trib, name) in enumerate(zip(FRAME_Y, TRIBUTARY, FRAME_NAMES)):
        line = FrameLine(f, name, trib)
        for lev, zz in enumerate(z):
            for ax, x in zip(AXES, xs):
                ops.node(tag, x, y, zz)
                line.nodes[(ax, lev)] = tag
                if lev == 0:
                    ops.fix(tag, 1, 1, 1, 1, 1, 1)
                    line.bases.append(tag)
                else:
                    ops.fix(tag, 0, 1, 0, 1, 0, 1)
                tag += 1
            line.master[lev] = line.nodes[(AXES[0], lev)]
        for storey in range(1, len(z)):
            for ax in AXES:
                i = line.nodes[(ax, storey - 1)]
                j = line.nodes[(ax, storey)]
                ops.element("forceBeamColumn", ele, i, j, 1, 1, "-iter", 40, 1.0e-12)
                line.columns.append(ele)
                ele += 1
        for lev in range(1, len(z)):
            for span, length, integ in zip(SPAN_LABELS, SPANS_M, (2, 3, 2)):
                i = line.nodes[(AXES[SPAN_LABELS.index(span)], lev)]
                j = line.nodes[(AXES[SPAN_LABELS.index(span) + 1], lev)]
                ops.element("forceBeamColumn", ele, i, j, 2, integ, "-iter", 40, 1.0e-12)
                ele += 1
        frames.append(line)

    interior = frames[1]
    for lev in range(1, len(z)):
        if case == "rigid":
            master = interior.master[lev]
            for line in frames:
                for ax in AXES:
                    node = line.nodes[(ax, lev)]
                    if node != master:
                        ops.equalDOF(master, node, 1)
        else:
            for line in frames:
                master = line.master[lev]
                for ax in AXES[1:]:
                    ops.equalDOF(master, line.nodes[(ax, lev)], 1)

    kd = coupling_kd(case, BAY) if kd_n_per_m is None else float(kd_n_per_m)
    kd_kn = 0.0 if math.isinf(kd) else kd / 1000.0
    if case != "rigid":
        ops.uniaxialMaterial("Elastic", 50, kd_kn)
        for lev in range(1, len(z)):
            for f in range(len(frames) - 1):
                i = frames[f].master[lev]
                j = frames[f + 1].master[lev]
                ops.element(
                    "twoNodeLink", ele, i, j, "-mat", 50, "-dir", 1,
                    "-orient", 1, 0, 0, 0, 1, 0,
                )
                ele += 1

    mass = []
    vertical = 0.0
    for line in frames:
        per_level = [0.0]
        for lev in range(1, len(z)):
            kind = "roof" if lev == len(STOREY_HEIGHTS_M) else "floor"
            level_w = 0.0
            for ax in AXES:
                side = "exterior" if ax in ("A", "D") else "interior"
                level_w += JOINT_LOADS_KN[(side, kind)] * line.tributary
            for span, length in zip(SPAN_LABELS, SPANS_M):
                side = "mid" if span == "BC" else "side"
                q = LOADS.beams[(kind, side)].uniform_kn_m * line.tributary
                level_w += q * length
            level_w += COLUMN_SELF_WEIGHT_KN_M * STOREY_HEIGHTS_M[lev - 1] * len(AXES)
            per_level.append(level_w)
            vertical += level_w
        mass.append(per_level)

    # Parasitic mass on the free vertical and rotational DOFs keeps the mass
    # matrix positive definite without moving the lateral periods.
    tiny = 1.0e-8
    if case == "rigid":
        for lev in range(1, len(z)):
            total_m = sum(row[lev] for row in mass) / G_GRAV
            node = interior.master[lev]
            ops.mass(node, total_m, 0.0, total_m * tiny, 0.0, total_m * tiny, 0.0)
    else:
        for line, row in zip(frames, mass):
            for lev in range(1, len(z)):
                m = row[lev] / G_GRAV
                ops.mass(line.master[lev], m, 0.0, m * tiny, 0.0, m * tiny, 0.0)

    return Building(
        case=case,
        frames=frames,
        control=interior.master[len(z) - 1],
        height=z[-1],
        z=z,
        mass=mass,
        vertical_kN=vertical,
        kd_kN_per_m=kd_kn,
    )


def _gravity(building: Building) -> None:
    ops.timeSeries("Linear", 1)
    ops.pattern("Plain", 1, 1)
    for line in building.frames:
        for lev in range(1, len(building.z)):
            kind = "roof" if lev == len(STOREY_HEIGHTS_M) else "floor"
            for ax in AXES:
                side = "exterior" if ax in ("A", "D") else "interior"
                p = JOINT_LOADS_KN[(side, kind)] * line.tributary
                ops.load(line.nodes[(ax, lev)], 0.0, 0.0, -p, 0.0, 0.0, 0.0)
            for span, length in zip(SPAN_LABELS, SPANS_M):
                side = "mid" if span == "BC" else "side"
                q = LOADS.beams[(kind, side)].uniform_kn_m * line.tributary
                # The beam tag is not stored. Apply the uniform load by element
                # range later; here the joint and the element loads are split.
                # Element loads are applied below from the element list.
                del q, length
        for (ax, storey), ele in _column_map(line).items():
            ops.eleLoad("-ele", ele, "-type", "-beamUniform", 0.0, 0.0, -COLUMN_SELF_WEIGHT_KN_M)
    _beam_loads(building)
    _static()
    n_ok = 0
    for _ in range(20):
        if ops.analyze(1) != 0:
            ops.algorithm("KrylovNewton")
            if ops.analyze(1) != 0:
                raise RuntimeError(f"gravity stopped after {n_ok} steps for {building.case}")
            ops.algorithm("Newton")
        n_ok += 1
    ops.reactions()
    uplift = 0.0
    for line in building.frames:
        for node in line.bases:
            uplift += ops.nodeReaction(node, 3)
    rel = abs(uplift - building.vertical_kN) / building.vertical_kN
    if rel > 1.0e-6:
        raise RuntimeError(f"vertical equilibrium {rel:.3e} on {building.case}")
    ops.loadConst("-time", 0.0)
    ops.wipeAnalysis()


def _column_map(line: FrameLine) -> dict[tuple[str, int], int]:
    mapping = {}
    cursor = 0
    for storey in range(1, len(STOREY_HEIGHTS_M) + 1):
        for ax in AXES:
            mapping[(ax, storey)] = line.columns[cursor]
            cursor += 1
    return mapping


def _beam_loads(building: Building) -> None:
    # Beam element tags follow the columns of every frame, then that frame's beams.
    # Rebuild the same count used in build().
    n_col = len(AXES) * len(STOREY_HEIGHTS_M)
    n_beam = len(SPAN_LABELS) * len(STOREY_HEIGHTS_M)
    for f, line in enumerate(building.frames):
        ele = 1 + f * (n_col + n_beam) + n_col
        for lev in range(1, len(building.z)):
            kind = "roof" if lev == len(STOREY_HEIGHTS_M) else "floor"
            for span in SPAN_LABELS:
                side = "mid" if span == "BC" else "side"
                q = LOADS.beams[(kind, side)].uniform_kn_m * line.tributary
                ops.eleLoad("-ele", ele, "-type", "-beamUniform", 0.0, -q, 0.0)
                ele += 1


def _static() -> None:
    ops.wipeAnalysis()
    ops.constraints("Transformation")
    ops.numberer("RCM")
    ops.system("BandGeneral")
    ops.test("NormUnbalance", 1.0e-7, 35, 0)
    ops.algorithm("Newton")
    ops.integrator("LoadControl", 0.05)
    ops.analysis("Static")


def _periods(n_mode: int = 6) -> list[tuple[float, int]]:
    ops.wipeAnalysis()
    ops.constraints("Transformation")
    ops.numberer("RCM")
    ops.system("FullGeneral")
    try:
        values = ops.eigen(n_mode)
    except Exception:
        values = ops.eigen("-fullGenLapack", n_mode)
    pairs = []
    for i, lam in enumerate(values, start=1):
        if lam <= 0:
            continue
        period = 2.0 * math.pi / math.sqrt(lam)
        pairs.append((period, i))
    pairs.sort(reverse=True)
    return pairs


def _lateral_pattern(building: Building) -> float:
    ops.timeSeries("Linear", 2)
    ops.pattern("Plain", 2, 2)
    raw = []
    for line, row in zip(building.frames, building.mass):
        for lev in range(1, len(building.z)):
            raw.append((line.master[lev], row[lev] * building.z[lev]))
    total = sum(value for _, value in raw)
    for node, value in raw:
        ops.load(node, value / total, 0.0, 0.0, 0.0, 0.0, 0.0)
    return 1.0


def _state(building: Building, ref_total: float, u0: list[list[float]]) -> dict:
    ops.reactions()
    applied = ops.getLoadFactor(2) * ref_total
    shears = []
    for line in building.frames:
        shears.append(-sum(ops.nodeReaction(node, 1) for node in line.bases))
    roofs = []
    idrs = []
    for f, line in enumerate(building.frames):
        u = []
        for lev in range(len(building.z)):
            u.append(ops.nodeDisp(line.master[lev], 1) - u0[f][lev])
        roofs.append(u[-1])
        for storey, height in enumerate(STOREY_HEIGHTS_M, start=1):
            idrs.append((u[storey] - u[storey - 1]) / height)
    idr_max = max(idrs, key=lambda item: abs(item))
    return {
        "applied_kN": applied,
        "base_shear_kN": sum(shears),
        "shear_kN": shears,
        "roof_m": roofs,
        "roof_drift": roofs[1] / building.height,
        "idr_max": idr_max,
    }


def _u0(building: Building) -> list[list[float]]:
    return [
        [ops.nodeDisp(line.master[lev], 1) for lev in range(len(building.z))]
        for line in building.frames
    ]


def _attempt(control: int, du: float) -> bool:
    ops.wipeAnalysis()
    ops.constraints("Transformation")
    ops.numberer("RCM")
    ops.system("BandGeneral")
    ops.integrator("DisplacementControl", control, 1, du)
    ops.algorithm("Newton")
    ops.analysis("Static")
    for algo, tol, iters in (
        ("Newton", 1.0e-7, 30),
        ("KrylovNewton", 1.0e-6, 40),
        ("ModifiedNewton", 1.0e-5, 40),
    ):
        ops.algorithm(algo)
        ops.test("NormUnbalance", tol, iters, 0)
        if ops.analyze(1) == 0:
            return True
    return False


def displace_to(building: Building, target: float, step: float, ref_total: float,
                u0: list[list[float]], points: list[dict]) -> bool:
    direction = 1.0 if target >= ops.nodeDisp(building.control, 1) else -1.0
    du = direction * step * building.height
    guard = 0
    while (target - ops.nodeDisp(building.control, 1)) * direction > 1.0e-8:
        guard += 1
        if guard > 4000:
            return False
        left = target - ops.nodeDisp(building.control, 1)
        du = direction * min(abs(du), abs(left))
        if _attempt(building.control, du):
            state = _state(building, ref_total, u0)
            state["step"] = len(points)
            points.append(state)
            if abs(du) < step * building.height:
                du = direction * min(step * building.height, abs(du) * 1.5)
            continue
        du *= 0.5
        if abs(du) < step * building.height / 128.0:
            return False
    return True


def _prepare(case: str, kd_n_per_m: float | None = None) -> tuple[Building, list[list[float]], list[tuple[float, int]]]:
    building = build(case, kd_n_per_m)
    _gravity(building)
    modes = _periods()
    u0 = _u0(building)
    return building, u0, modes


def run_modal_and_pushover(case: str) -> tuple[dict, list[dict]]:
    building, u0, modes = _prepare(case)
    roofs = []
    mode_number = modes[0][1]
    for line in building.frames:
        if case == "rigid":
            node = building.frames[1].master[len(building.z) - 1]
        else:
            node = line.master[len(building.z) - 1]
        roofs.append(ops.nodeEigenvector(node, mode_number, 1))
    ref = _lateral_pattern(building)
    points = [_state(building, ref, u0)]
    points[0]["step"] = 0
    target = u0[1][-1] + ROOF_TARGET * building.height
    # u0 was captured before the pattern; control gravity displacement is u0[1][-1].
    step = PUSH_STEP
    peak = 0.0
    du = step * building.height
    guard = 0
    stopped = "target"
    while ops.nodeDisp(building.control, 1) < target - 1.0e-8:
        guard += 1
        if guard > 4000:
            stopped = "step limit"
            break
        left = target - ops.nodeDisp(building.control, 1)
        du = min(abs(du), left)
        if not _attempt(building.control, du):
            du *= 0.5
            if du < step * building.height / 128.0:
                stopped = "convergence"
                break
            continue
        state = _state(building, ref, u0)
        state["step"] = len(points)
        points.append(state)
        peak = max(peak, state["base_shear_kN"])
        if state["roof_drift"] > 0.004 and peak > 0 and state["base_shear_kN"] < 0.8 * peak:
            stopped = "0.8 peak"
            break
        if abs(du) < step * building.height:
            du = min(step * building.height, abs(du) * 1.5)
    modal = {
        "case": case,
        "T_s": [period for period, _ in modes[:3]],
        "roof_mode": roofs,
        "kd_kN_per_m": building.kd_kN_per_m,
        "height_m": building.height,
        "vertical_kN": building.vertical_kN,
        "stopped": stopped,
    }
    return modal, points


def run_cyclic(case: str) -> tuple[list[dict], list[dict]]:
    building, u0, _modes = _prepare(case)
    ref = _lateral_pattern(building)
    origin = ops.nodeDisp(building.control, 1)
    points = [_state(building, ref, u0)]
    points[0]["step"] = 0
    points[0]["cycle"] = 0
    energies = []
    for index, amp in enumerate(CYCLIC_AMPS, start=1):
        start = len(points)
        reached = True
        for sign in (1.0, -1.0, 0.0):
            target = origin + sign * amp * building.height
            if not displace_to(building, target, PUSH_STEP, ref, u0, points):
                reached = False
                break
            points[-1]["cycle"] = index
        for point in points[start:]:
            point["cycle"] = index
        if len(points) - start < 2:
            break
        path = points[start - 1:]
        disp = [row["roof_m"][1] for row in path]
        shear = [row["base_shear_kN"] for row in path]
        energy = float(np.trapezoid(shear, disp))
        v_pos = max(shear)
        v_neg = min(shear)
        d_pos = max(disp)
        d_neg = min(disp)
        box = (v_pos - v_neg) * (d_pos - d_neg)
        # Secant at the largest positive roof displacement, relative to gravity.
        k_sec = 0.0
        peak_u = 0.0
        for row in path:
            u_roof = row["roof_m"][1]
            if u_roof > peak_u:
                peak_u = u_roof
                k_sec = row["base_shear_kN"] / u_roof
        energies.append({
            "case": case,
            "cycle": index,
            "drift_amp": amp,
            "energy_kN_m": energy,
            "V_plus_kN": v_pos,
            "V_minus_kN": v_neg,
            "secant_kN_per_m": k_sec,
            "energy_over_box": energy / box if box else 0.0,
            "reached": reached,
        })
        if not reached:
            break
    if energies:
        k0 = energies[0]["secant_kN_per_m"] or 1.0
        for row in energies:
            row["secant_ratio"] = row["secant_kN_per_m"] / k0
    return points, energies


def section_equilibrium(phi: float, eps_a: float, fibers: list[tuple], core: dict) -> tuple[float, float, float]:
    axial = 0.0
    moment = 0.0
    stiff = 0.0
    for _y, z, area, law in fibers:
        eps = eps_a + phi * z
        if law == "steel":
            stress, tangent = steel_response(eps)
        elif law == "core":
            stress, tangent = concrete_response(eps, core)
        else:
            stress, tangent = concrete_response(eps, LAWS["cover"])
        axial += stress * area
        moment += stress * z * area
        stiff += tangent * area
    return axial, moment, stiff


def yield_section() -> dict:
    """N = 0 yield of the column fiber section, analytical and OpenSees."""
    fibers = section_fibers("column")
    core = LAWS["column"]
    z_bar = max(z for _y, z, _a, law in fibers if law == "steel")
    eps_y = FY / ES

    def residual(phi: float) -> tuple[float, float]:
        # The bar at +z_bar is held at fy/Es. eps_a shifts the neutral axis.
        eps_a = eps_y - phi * z_bar
        n_force, moment, _stiff = section_equilibrium(phi, eps_a, fibers, core)
        return n_force, moment

    phi = eps_y / (2.0 * z_bar)
    for _ in range(30):
        n_force, _moment = residual(phi)
        dphi = 1.0e-6
        n2, _m2 = residual(phi + dphi)
        slope = (n2 - n_force) / dphi
        if abs(slope) < 1.0e-8:
            break
        step = n_force / slope
        phi -= step
        if abs(step) < 1.0e-8:
            break
    n_yield, moment = residual(phi)
    if abs(n_yield) > 1.0:  # kN
        raise RuntimeError(f"section axial residual {n_yield:.3e} kN")
    # OpenSees zero-length section at the same curvature. Axial DOF is free so N stays 0.
    ops.wipe()
    ops.model("basic", "-ndm", 2, "-ndf", 3)
    cover = LAWS["cover"]
    ops.uniaxialMaterial(
        "Concrete02", 1, cover["fpc"], cover["epsc0"], cover["fpcu"], cover["epsU"],
        LAMBDA, FT_KPA, ETS,
    )
    law = LAWS["column"]
    ops.uniaxialMaterial(
        "Concrete02", 2, law["fpc"], law["epsc0"], law["fpcu"], law["epsU"],
        LAMBDA, FT_KPA, ETS,
    )
    ops.uniaxialMaterial("Steel02", 5, FY, ES, STEEL_B, STEEL_R0, STEEL_CR1, STEEL_CR2)
    ops.section("Fiber", 1)
    for _y, z, area, name in fibers:
        mat = {"core": 2, "cover": 1, "steel": 5}[name]
        ops.fiber(z, 0.0, area, mat)
    ops.node(1, 0.0, 0.0)
    ops.node(2, 0.0, 0.0)
    ops.fix(1, 1, 1, 1)
    ops.fix(2, 0, 1, 0)
    ops.element("zeroLengthSection", 1, 1, 2, 1)
    ops.timeSeries("Linear", 1)
    ops.pattern("Plain", 1, 1)
    ops.load(2, 0.0, 0.0, 1.0)
    ops.constraints("Plain")
    ops.numberer("Plain")
    ops.system("BandGeneral")
    ops.test("NormUnbalance", 1.0e-8, 40, 0)
    ops.algorithm("Newton")
    ops.integrator("DisplacementControl", 2, 3, phi / 20.0)
    ops.analysis("Static")
    if ops.analyze(20) != 0:
        raise RuntimeError("section analysis did not reach phi_y")
    ops.reactions()
    m_ops = abs(ops.nodeReaction(1, 3))
    # Confirm the bar strain on the OpenSees section.
    strain = None
    try:
        response = ops.eleResponse(1, "section", "fiber", z_bar, "stressStrain")
        if response and len(response) >= 2:
            strain = float(response[1])
    except Exception:
        strain = None
    ops.wipe()
    # Uniaxial envelope check against the same Concrete02 and Steel02 objects.
    ops.wipe()
    ops.model("basic", "-ndm", 1, "-ndf", 1)
    ops.uniaxialMaterial(
        "Concrete02", 1, cover["fpc"], cover["epsc0"], cover["fpcu"], cover["epsU"],
        LAMBDA, FT_KPA, ETS,
    )
    ops.uniaxialMaterial("Steel02", 2, FY, ES, STEEL_B, STEEL_R0, STEEL_CR1, STEEL_CR2)
    samples = (1.0e-5, 2.0e-4, -5.0e-4, -abs(cover["epsc0"]), -0.002, -0.0033)
    worst = 0.0
    ops.testUniaxialMaterial(1)
    for eps in samples:
        ops.setStrain(eps)
        got = ops.getStress()
        pred, _tangent = concrete_response(eps, cover)
        scale = max(abs(got), 1.0)
        worst = max(worst, abs(got - pred) / scale)
    ops.testUniaxialMaterial(2)
    for eps in (0.001, eps_y, 0.004):
        ops.setStrain(eps)
        got = ops.getStress()
        pred, _tangent = steel_response(eps)
        scale = max(abs(got), 1.0)
        worst = max(worst, abs(got - pred) / scale)
    ops.wipe()
    return {
        "My_kNm": abs(moment),
        "phi_y_per_m": phi,
        "My_opensees_kNm": m_ops,
        "phi_opensees_per_m": phi,
        "bar_z_m": z_bar,
        "eps_y": eps_y,
        "steel_strain_opensees": strain,
        "M_rel": abs(m_ops - abs(moment)) / abs(moment),
        "uniaxial_rel": worst,
        "fc_MPa": FC_KPA / 1000.0,
        "fy_MPa": FY / 1000.0,
        "Ec_GPa": EC / 1.0e6,
        "column_m": list(COLUMN_BH_M),
        "bars": "4C22",
        "bar_area_m2": 4.0 * _bar_area(COL_BAR_D),
        "rho": 4.0 * _bar_area(COL_BAR_D) / (COLUMN_BH_M[0] * COLUMN_BH_M[1]),
        "mander_fcc_over_fc": LAWS["mander_column"]["ratio"],
    }


def equilibrium_check() -> dict:
    """Small lateral load on the gravity-loaded rigid building."""
    building = build("rigid")
    _gravity(building)
    ops.timeSeries("Linear", 2)
    ops.pattern("Plain", 2, 2)
    # 20 kN reference, five equal steps, inside the elastic drift range.
    share = 20.0 / 4.0
    for lev in range(1, len(building.z)):
        ops.load(building.frames[1].master[lev], share, 0.0, 0.0, 0.0, 0.0, 0.0)
    _static()
    ops.integrator("LoadControl", 0.2)
    ops.analysis("Static")
    for _ in range(5):
        if ops.analyze(1) != 0:
            ops.algorithm("KrylovNewton")
            if ops.analyze(1) != 0:
                raise RuntimeError("elastic lateral step did not converge")
    ops.reactions()
    shear = 0.0
    for line in building.frames:
        for node in line.bases:
            shear += -ops.nodeReaction(node, 1)
    applied = ops.getLoadFactor(2) * 20.0
    rel = abs(shear - applied) / abs(applied)
    ops.wipe()
    return {"base_shear_kN": shear, "applied_kN": applied, "rel": rel}


def _bilinear(drift: list[float], shear: list[float]) -> dict:
    d = np.asarray(drift, float)
    v = np.asarray(shear, float)
    order = np.argsort(d)
    d, v = d[order], v[order]
    # Drop the gravity point if a later point returns to the same drift.
    imax = int(np.argmax(v))
    vpeak = float(v[imax])
    du = float(d[-1])
    vu = float(v[-1])
    rule = "end of analysis"
    for i in range(imax + 1, len(v)):
        if v[i] <= 0.8 * vpeak:
            du = float(d[i])
            vu = float(v[i])
            rule = "first point at or below 0.8 peak"
            break
    mask = d <= du + 1.0e-12
    dd, vv = d[mask], v[mask]
    area = float(np.trapezoid(vv, dd))
    vy = vpeak
    dy = 2.0 * (du - area / vy) if vy else float("nan")
    if not (0.0 < dy < du):
        dy = float(dd[np.argmax(vv >= 0.75 * vpeak)] ) if np.any(vv >= 0.75 * vpeak) else du
        k = (0.75 * vpeak) / dy if dy else float("nan")
        dy = vy / k if k else du
    return {
        "Vy_kN": vy,
        "dy_roof": dy,
        "du_roof": du,
        "Vu_kN": vu,
        "mu": du / dy if dy else float("nan"),
        "rule": "equal-area elastic-perfectly plastic bilinear to the peak; " + rule,
    }


def _crossing(points: list[dict], limit: float) -> dict | None:
    for row in points:
        if row["idr_max"] >= limit:
            return {
                "idr_limit": limit,
                "roof_drift": row["roof_drift"],
                "base_shear_kN": row["base_shear_kN"],
            }
    return None


def _share_at(points: list[dict], drift: float) -> list[float] | None:
    if points[-1]["roof_drift"] < drift:
        row = points[-1]
    else:
        row = points[-1]
        for item in points:
            if item["roof_drift"] >= drift:
                row = item
                break
    total = row["base_shear_kN"]
    if abs(total) < 1.0e-8:
        return None
    return [value / total for value in row["shear_kN"]]


def write_results(modals: list[dict], curves: dict[str, list[dict]],
                  cycles: dict[str, list[dict]], energies: dict[str, list[dict]],
                  section: dict, balance: dict) -> None:
    RESULTS.mkdir(parents=True, exist_ok=True)
    t_rigid = modals[0]["T_s"][0]
    # Static amplification: roof drift at a common base shear in the first part of the curve.
    v_star = min(max(row["base_shear_kN"] for row in curves[name]) for name in curves) * 0.25
    def drift_at(name: str) -> float:
        for row in curves[name]:
            if row["base_shear_kN"] >= v_star:
                return row["roof_drift"]
        return curves[name][-1]["roof_drift"]
    drift_rigid = drift_at("rigid")
    with (RESULTS / "modal_summary.csv").open("w", newline="", encoding="utf-8") as handle:
        handle.write(
            "case,T1_s,T2_s,T3_s,f1_Hz,dT1_over_T1_rigid,drift_amp_vs_rigid,"
            "mode_roof_max_over_min,u_exterior_0,u_interior,u_exterior_1,Kd_kN_per_m\n"
        )
        for modal in modals:
            periods = modal["T_s"]
            roofs = modal["roof_mode"]
            span = max(abs(value) for value in roofs)
            small = min(abs(value) for value in roofs)
            ratio = span / small if small > 1.0e-12 else 1.0
            handle.write(
                f"{modal['case']},{periods[0]:.8g},{periods[1]:.8g},{periods[2]:.8g},"
                f"{1.0 / periods[0]:.8g},{(periods[0] - t_rigid) / t_rigid:.8g},"
                f"{drift_at(modal['case']) / drift_rigid:.8g},{ratio:.8g},"
                f"{roofs[0]:.8g},{roofs[1]:.8g},{roofs[2]:.8g},{modal['kd_kN_per_m']:.8g}\n"
            )
    with (RESULTS / "pushover_curves.csv").open("w", newline="", encoding="utf-8") as handle:
        handle.write(
            "case,step,roof_drift,roof_disp_m,base_shear_kN,"
            "shear_exterior_0_kN,shear_interior_kN,shear_exterior_1_kN,idr_max\n"
        )
        for case, points in curves.items():
            for row in points:
                s0, s1, s2 = row["shear_kN"]
                handle.write(
                    f"{case},{row['step']},{row['roof_drift']:.8g},{row['roof_m'][1]:.8g},"
                    f"{row['base_shear_kN']:.8g},{s0:.8g},{s1:.8g},{s2:.8g},{row['idr_max']:.8g}\n"
                )
    with (RESULTS / "cyclic_hysteresis.csv").open("w", newline="", encoding="utf-8") as handle:
        handle.write("case,step,cycle,roof_drift,roof_disp_m,base_shear_kN\n")
        for case, points in cycles.items():
            for row in points:
                handle.write(
                    f"{case},{row['step']},{row.get('cycle', 0)},{row['roof_drift']:.8g},"
                    f"{row['roof_m'][1]:.8g},{row['base_shear_kN']:.8g}\n"
                )
    with (RESULTS / "cyclic_energy.csv").open("w", newline="", encoding="utf-8") as handle:
        handle.write(
            "case,cycle,drift_amp,energy_kN_m,V_plus_kN,V_minus_kN,"
            "secant_kN_per_m,secant_ratio,energy_over_box,reached\n"
        )
        for case, rows in energies.items():
            for row in rows:
                handle.write(
                    f"{case},{row['cycle']},{row['drift_amp']},{row['energy_kN_m']:.8g},"
                    f"{row['V_plus_kN']:.8g},{row['V_minus_kN']:.8g},{row['secant_kN_per_m']:.8g},"
                    f"{row['secant_ratio']:.8g},{row['energy_over_box']:.8g},{row['reached']}\n"
                )
    metrics = {
        "model": model_card(),
        "section_check": section,
        "equilibrium_check": balance,
        "drift_amp_base_shear_kN": v_star,
        "cases": {},
    }
    rigid_share = _share_at(curves["rigid"], 0.01)
    for case, points in curves.items():
        drift = [row["roof_drift"] for row in points]
        shear = [row["base_shear_kN"] for row in points]
        line = _bilinear(drift, shear)
        share = _share_at(points, 0.01)
        redist = None
        if share is not None and rigid_share is not None:
            redist = 100.0 * (share[1] - rigid_share[1])
        last = points[-1]
        applied = last["applied_kN"]
        rel = abs(last["base_shear_kN"] - applied) / abs(applied) if abs(applied) > 1 else None
        metrics["cases"][case] = {
            "stopped": next(item["stopped"] for item in modals if item["case"] == case),
            "achieved_roof_drift": last["roof_drift"],
            "peak_base_shear_kN": max(shear),
            "idr_max": max(row["idr_max"] for row in points),
            "bilinear": line,
            "idr_thresholds": {
                f"{limit:.4f}": _crossing(points, limit) for limit in IDR_LIMITS
            },
            "shear_share_near_1pct": None if share is None else {
                "exterior_0": share[0],
                "interior": share[1],
                "exterior_1": share[2],
            },
            "interior_share_change_pp": redist,
            "final_step_equilibrium_rel": rel,
            "T1_s": next(item["T_s"][0] for item in modals if item["case"] == case),
        }
    metrics["cyclic_energy_kN_m"] = {
        case: sum(row["energy_kN_m"] for row in rows) for case, rows in energies.items()
    }
    (RESULTS / "pushover_metrics.json").write_text(
        json.dumps(metrics, indent=2, default=float), encoding="utf-8",
    )


def model_card() -> dict:
    return {
        "frames": 3,
        "bays_m": [BAY, BAY],
        "tributary": list(TRIBUTARY),
        "spans_m": list(SPANS_M),
        "storey_heights_m": list(STOREY_HEIGHTS_M),
        "columns_m": list(COLUMN_BH_M),
        "beams_m": {key: list(value) for key, value in BEAM_BH_M.items()},
        "column_bars": "4C22",
        "column_rho": 4.0 * _bar_area(COL_BAR_D) / (COLUMN_BH_M[0] * COLUMN_BH_M[1]),
        "beam_bars": "3C25 top and 3C25 bottom, uniform, level-1 bar size",
        "a_s_m": AS_COVER,
        "cover_core_m": COVER,
        "fc_MPa": 19.1,
        "ft_MPa": 1.71,
        "Ec_GPa": 32.5,
        "fy_MPa": 360.0,
        "fyh_MPa": 270.0,
        "Es_GPa": 200.0,
        "stirrups": "columns phi10 at 100 mm, 4 legs; beams phi10 at 200 mm, 2 legs",
        "gravity": (
            "shellbench thesis_text beam line loads, anchor joint dead loads, "
            "column self-weight 9.96 kN/m. Edge frames take half the beam and joint "
            "loads. Eccentricity moments are omitted. Mass is that dead load divided by g = 9.81."
        ),
        "diaphragm": (
            "K_d of the smooth rise 0.60 m cell on a 6.6 m by 21 m bay. "
            "naive_rom is Timoshenko. continuum_s8r scales it by the recorded "
            "d_Timoshenko/d_S8R. cracked_ec8 is half the S8R value. "
            "One spring per bay per floor, global X. Rigid uses equalDOF."
        ),
        "element": f"forceBeamColumn, Lobatto {N_IP}, PDelta",
        "lateral_pattern": "F proportional to mass times height. Author to confirm EN 1998-1 4.3.3.2.3.",
        "damage_limits": "bare 0.005h, 0.0075h, 0.010h. nu is not applied. Author to confirm 4.4.3.2.",
        "mander_column_fcc_over_fc": LAWS["mander_column"]["ratio"],
    }


def main() -> None:
    write_audit()
    section = yield_section()
    print(
        f"section My {section['My_kNm']:.3f} kN.m  "
        f"OpenSees {section['My_opensees_kNm']:.3f}  rel {section['M_rel']:.3e}  "
        f"phi_y {section['phi_y_per_m']:.6g}"
    )
    balance = equilibrium_check()
    print(f"equilibrium rel {balance['rel']:.3e}")
    modals = []
    curves = {}
    for case in CASES:
        print(f"pushover {case}")
        modal, points = run_modal_and_pushover(case)
        print(
            f"  T1 {modal['T_s'][0]:.4f} s  steps {len(points) - 1}  "
            f"drift {points[-1]['roof_drift']:.4f}  "
            f"V {max(row['base_shear_kN'] for row in points):.1f} kN  {modal['stopped']}"
        )
        modals.append(modal)
        curves[case] = points
    cycles = {}
    energies = {}
    for case in CYCLIC_CASES:
        print(f"cyclic {case}")
        points, rows = run_cyclic(case)
        cycles[case] = points
        energies[case] = rows
        total = sum(row["energy_kN_m"] for row in rows)
        print(f"  cycles {len(rows)}  energy {total:.2f} kN.m")
    write_results(modals, curves, cycles, energies, section, balance)
    print(RESULTS)


if __name__ == "__main__":
    main()
