"""Multi-archetype RC wall-frame NLTHA on the recorded diaphragm stiffness.

Seven buildings. One is a 3-bay by 3-storey bare moment frame, the rigid-diaphragm
control. Six are dual systems: perimeter walls on the two short ends, interior
frames on the long plan, at L/B = 2, 3 and 4 and at 3 and 6 storeys.

The diaphragm EI and GA come from the smooth rise 0.60 m CalculiX S8R cell
(Et/(E T), Gt/(G T) and the recorded deflection ratio in
results/diaphragm_stiffness_audit.csv), extended to the plan by the same
Timoshenko beam as partA_mechanics.reduced. Variant factors are K_test/K_S8R: 0.88699471 for the X-strut and
2.39952438 for the w-lock.

OpenSees units are kN, m and s. The two walls at one end are one fiber
section of twice the area. Cover and confined core are zero-tension Concrete01.
Compression keeps the verified fpc, epsc0, fpcu and epsU. Reinforcement is
Steel02. Walls and columns are displacement-based fiber elements. The plastic
hinge is its own element of the EN 1998-3 (A.9) length, with three
Gauss-Legendre points. The rest of the storey is two elements. Author to
confirm the member sizes, the fishbone beam springs, the 0.5 shear factor,
and expression (A.9) against the licensed code PDF.
"""
from __future__ import annotations

import math
import os
import shutil
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import openseespy.opensees as ops

from partA_mechanics.reduced import K_SHEAR, kd_timoshenko
from partC_building.coupling_regime import K_WLOCK, K_XSTRUT
from partC_building.diaphragm_audit import E_FLOOR, G_FLOOR, NU, SHELL_ET, SHELL_GT, T_PLATE
from partC_building.rc_frame_nonlinear import mander

G_GRAV = 9.81
# C30/37 characteristic cylinder strength. The cover curve below is this value,
# not fcm = fck + 8 MPa. Author to confirm characteristic rather than mean.
FCK = 30.0e3
FCM = 30.0e3
# Specified tension strength and softening modulus, in kN/m^2.
FCTM = 2.9e3
EC = 33.0e6
ES = 200.0e6
FY = 500.0e3
FYH = 500.0e3
STEEL_B = 0.01
STEEL_R0 = 18.0
STEEL_CR1 = 0.925
STEEL_CR2 = 0.15
ETS = 1.5e6
LAMBDA = 0.1
# Unconfined cover. fpcu = 0.20 fpc at epsU = -0.005. Zero tension: Concrete01.
COVER_FPC = -30.0e3
COVER_EPS0 = -0.002
COVER_FPCU = -6.0e3
COVER_EPSU = -0.005
# Mander, Priestley and Park 1988 energy balance. eps_sm is the transverse
# steel strain at peak stress when the coupon is not in the file.
HOOP_EPS_SM = 0.10
ZETA_DAMP = 0.05
# Wall shear uses half of G Av. Author to confirm applying the cracked-member
# half to shear only; flexure cracks through the fiber concrete.
WALL_SHEAR_FACTOR = 0.5

BAY = 6.0
WIDTH_BAYS = 3
B_WIDTH = WIDTH_BAYS * BAY
STOREY_H = 3.3
COVER = 0.04
# Equal-volume smooth rise 0.60 m cell, as named in the methods log.
SLAB_T = 0.0549
SLAB_AREA_PLAN = 1.0930
GAMMA = 2500.0 * G_GRAV / 1000.0
SUPER_DEAD = 1.5
LIVE = 2.0
PSI_E = 0.3

COL_B = 0.45
COL_H = 0.45
COL_BAR_D = 0.020
COL_N_BAR = 8
BEAM_B = 0.30
BEAM_H = 0.50
WALL_LW = 6.0
WALL_TW = 0.30
WALLS_PER_END = 2
BOUNDARY_L = 0.60
BE_BAR_D = 0.020
BE_N_BAR = 12
HOOP_S = 0.10
HOOP_LEGS = 4
# Integration lengths are plastic_hinge_length(). This placeholder is only the
# cap used when expression (A.9) exceeds half the storey element.
HINGE_CAP = 0.49 * STOREY_H

# K_test/K_S8R. Cracked is half the uncracked shell. X-strut is softer than
# that shell. w-lock is stiffer. The order is checked in check_nltha_engine.py.
FACTORS = {
    "rigid": math.inf,
    "s8r_uncracked": 1.0,
    "s8r_cracked": 0.5,
    "rom_xstrut": K_XSTRUT,
    "rom_wlock": K_WLOCK,
    "rom_xstrut_cracked": 0.5 * K_XSTRUT,
    "rom_wlock_cracked": 0.5 * K_WLOCK,
}
SMOKE_VARIANTS = ("rigid", "s8r_cracked", "rom_wlock")


def _bar_area(diameter: float) -> float:
    return math.pi * (0.5 * diameter) ** 2


def s8r_over_naive() -> float:
    """K_S8R / K_Timoshenko on the recorded 6.6 m by 21 m smooth cell."""
    import csv
    from pathlib import Path

    path = Path(__file__).resolve().parents[1] / "results" / "diaphragm_stiffness_audit.csv"
    naive = s8r = None
    with path.open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            if row["record"] != "coupling" or row["L_m"] != "6.6":
                continue
            if row["case"] == "naive_rom":
                naive = float(row["K_d_rom_N_per_m"])
            if row["case"] == "continuum_s8r":
                s8r = float(row["K_d_continuum_N_per_m"])
    if not naive or not s8r:
        raise RuntimeError("audit has no 6.6 m S8R ratio")
    return s8r / naive


def cell_rigidities() -> tuple[float, float, float]:
    """Et, Gt in N/m after the S8R deflection ratio, and that ratio."""
    ratio = s8r_over_naive()
    et = SHELL_ET * E_FLOOR * T_PLATE * ratio
    gt = SHELL_GT * G_FLOOR * T_PLATE * ratio
    return et, gt, ratio


def kd_variant(length: float, depth: float, variant: str) -> float:
    """Diaphragm stiffness in N/m. Infinite for the rigid idealisation."""
    if variant not in FACTORS:
        raise KeyError(variant)
    factor = FACTORS[variant]
    if math.isinf(factor):
        return math.inf
    et, gt, _ratio = cell_rigidities()
    return factor * kd_timoshenko(length, depth, et, gt)


def wall_cantilever_k() -> float:
    """Lateral stiffness of one wall, N/m, flexure plus the cracked shear spring."""
    inertia = WALL_TW * WALL_LW ** 3 / 12.0
    area_s = WALL_SHEAR_FACTOR * K_SHEAR * WALL_TW * WALL_LW
    # Height is applied by the caller. Return EI and GA so the storey stack can
    # use the same section. This helper is the single-element flexibility at H.
    return inertia, area_s


def k_wall_group(height: float) -> float:
    """N/m. Two ends, WALLS_PER_END walls each, fixed at the base, free at the top."""
    inertia, area_s = wall_cantilever_k()
    g_mod = EC / (2.0 * (1.0 + NU))
    flex = height ** 3 / (3.0 * EC * inertia)
    shear = height / (g_mod * area_s)
    # EC is kN/m^2, so the flexibility result is kN/m. The audit reports N/m.
    k_one = 1000.0 / (flex + shear)
    return 2.0 * WALLS_PER_END * k_one


def slab_weight() -> float:
    """kN/m2 of diaphragm concrete, from the recorded density and the rise 0.60 m cell."""
    return GAMMA * SLAB_T * SLAB_AREA_PLAN


def seismic_pressure() -> float:
    """kN/m2 that becomes horizontal mass. Dead plus 0.3 live."""
    return slab_weight() + SUPER_DEAD + PSI_E * LIVE


def dead_pressure() -> float:
    return slab_weight() + SUPER_DEAD


@dataclass
class Archetype:
    name: str
    n_storey: int
    n_bay: int
    walls: bool

    @property
    def length(self) -> float:
        return self.n_bay * BAY

    @property
    def depth(self) -> float:
        return B_WIDTH

    @property
    def height(self) -> float:
        return self.n_storey * STOREY_H

    @property
    def aspect(self) -> float:
        return self.length / self.depth


def archetypes() -> list[Archetype]:
    rows = [Archetype("bare_3s", 3, 3, False)]
    for n_bay, _aspect in ((6, 2), (9, 3), (12, 4)):
        for n_storey in (3, 6):
            rows.append(Archetype(f"dual_L{n_bay // WIDTH_BAYS}_{n_storey}s", n_storey, n_bay, True))
    return rows


def archetype_by_name(name: str) -> Archetype:
    for row in archetypes():
        if row.name == name:
            return row
    raise KeyError(name)


def _concrete_law(confined: dict | None) -> dict:
    """Concrete01 envelope. Compression is negative. The branch falls to 0.20 fpc.

    Unconfined cover is the stated C30/37 curve. A confined core uses the Mander
    peak and the Mander, Priestley and Park ultimate strain, then the same
    0.20 residual ratio. epscc0 follows Mander's 1 + 5 (fcc/fc - 1) factor on
    the unconfined peak strain.
    """
    if confined is None:
        return {
            "fpc": COVER_FPC,
            "epsc0": COVER_EPS0,
            "fpcu": COVER_FPCU,
            "epsU": COVER_EPSU,
        }
    fcc = confined["fcc"]
    eps_c = COVER_EPS0 * (1.0 + 5.0 * (fcc / FCK - 1.0))
    rho_s = confined["rho_x"] + confined["rho_y"]
    # fcc and FYH are kN/m^2, so the ratio is dimensionless.
    eps_cu = 0.004 + 1.4 * rho_s * (FYH / fcc) * HOOP_EPS_SM
    if eps_cu <= abs(eps_c):
        eps_cu = abs(eps_c) * 4.0
    return {
        "fpc": -fcc,
        "epsc0": eps_c,
        "fpcu": -0.20 * fcc,
        "epsU": -eps_cu,
    }


def plastic_hinge_length(lv_m: float, h_m: float, db_m: float) -> float:
    """EN 1998-3:2005 Annex A expression (A.9), in metres.

    Lpl = Lv/30 + 0.2 h + 0.11 dbL fy / sqrt(fc), with fy and fc in MPa.
    db in metres gives the last term in metres. Author to confirm (A.9)
    against the licensed PDF. The form used here is the cyclic length printed
    with the EN 1992-1-1 confinement model.
    """
    fy_mpa = FY / 1.0e3
    fc_mpa = FCK / 1.0e3
    return lv_m / 30.0 + 0.2 * h_m + 0.11 * (db_m * fy_mpa) / math.sqrt(fc_mpa)


def hinge_lengths(n_storey: int) -> dict:
    """Column Lp and the base-wall Lp. Upper wall ends use the column rule on tw.

    Lv for a column is half the storey, the fishbone inflection. Lv for the
    wall base is (2/3) of the building height, the shear span of a uniform
    cantilever. The wall section depth in (A.9) is lw. A frame member uses its
    own depth. The base-wall length is the (A.9) value when it leaves a
    positive clear span in the 3.3 m storey. The other wall end is shorter.
    """
    lp_column = plastic_hinge_length(0.5 * STOREY_H, COL_H, COL_BAR_D)
    height = n_storey * STOREY_H
    lp_wall_code = plastic_hinge_length((2.0 / 3.0) * height, WALL_LW, BE_BAR_D)
    lp_wall_other = plastic_hinge_length(0.5 * STOREY_H, WALL_TW, BE_BAR_D)
    lp_wall_top = min(lp_wall_other, HINGE_CAP)
    room = STOREY_H - lp_wall_top - 0.05
    lp_wall_base = min(lp_wall_code, room)
    return {
        "Lp_column_m": lp_column,
        "Lp_wall_code_m": lp_wall_code,
        "Lp_wall_base_m": lp_wall_base,
        "Lp_wall_other_m": lp_wall_top,
        "fc_MPa": FCK / 1.0e3,
        "fy_MPa": FY / 1.0e3,
    }


def _mander_rect(b: float, h: float, n_bar: int, bar_d: float, cover: float) -> dict:
    bc = b - 2.0 * cover
    hc = h - 2.0 * cover
    return mander(FCM, FYH, bc, hc, HOOP_S, HOOP_LEGS, n_bar, _bar_area(bar_d), bar_d)


def column_fibers(n_parallel: int = 1) -> list[tuple]:
    """Fibers (y, z, area, law). y is the in-plane lever arm. n_parallel copies share the deformation."""
    b, h = COL_B, COL_H
    core = "core"
    ny, nz = 6, 6
    y0, y1 = -h / 2.0, h / 2.0
    z0, z1 = -b / 2.0, b / 2.0
    dy = (y1 - y0) / ny
    dz = (z1 - z0) / nz
    fibers = []
    for i in range(ny):
        for j in range(nz):
            y = y0 + (i + 0.5) * dy
            z = z0 + (j + 0.5) * dz
            law = core if (abs(y) < h / 2.0 - COVER and abs(z) < b / 2.0 - COVER) else "cover"
            for _copy in range(n_parallel):
                fibers.append((y, z, abs(dy * dz), law))
    bar = _bar_area(COL_BAR_D)
    ys = (-h / 2.0 + COVER, 0.0, h / 2.0 - COVER)
    zs = (-b / 2.0 + COVER, b / 2.0 - COVER)
    # 8 bars: 3 along each y face, without double-counting corners. 3*2 + 2 = 8.
    placed = []
    for y in ys:
        for z in zs:
            placed.append((y, z))
    # The loops above place 6. Add the remaining two at mid-depth on the z faces? 
    # 3 y-positions by 2 z-positions is 6. Add two more at mid-z, outer y.
    placed.append((ys[0], 0.0))
    placed.append((ys[2], 0.0))
    if len(placed) != COL_N_BAR:
        raise RuntimeError(f"column bar count {len(placed)}")
    for y, z in placed:
        for _copy in range(n_parallel):
            fibers.append((y, z, bar, "steel"))
    return fibers


def wall_fibers() -> list[tuple]:
    """One wall. Length along y, thickness along z. Boundary elements are confined."""
    lw, tw = WALL_LW, WALL_TW
    fibers = []
    # Web.
    y_web0 = -lw / 2.0 + BOUNDARY_L
    y_web1 = lw / 2.0 - BOUNDARY_L
    ny, nz = 16, 4
    dy = (y_web1 - y_web0) / ny
    dz = tw / nz
    for i in range(ny):
        for j in range(nz):
            y = y_web0 + (i + 0.5) * dy
            z = -tw / 2.0 + (j + 0.5) * dz
            law = "cover"
            if abs(z) < tw / 2.0 - COVER:
                law = "cover"
            fibers.append((y, z, abs(dy * dz), law))
    # Boundaries.
    for sign in (-1.0, 1.0):
        y_edge = sign * lw / 2.0
        y_inner = sign * (lw / 2.0 - BOUNDARY_L)
        y0, y1 = min(y_edge, y_inner), max(y_edge, y_inner)
        ny_b = 4
        dy_b = (y1 - y0) / ny_b
        for i in range(ny_b):
            for j in range(nz):
                y = y0 + (i + 0.5) * dy_b
                z = -tw / 2.0 + (j + 0.5) * dz
                confined = abs(y) < lw / 2.0 - COVER and abs(z) < tw / 2.0 - COVER
                fibers.append((y, z, abs(dy_b * dz), "wallcore" if confined else "cover"))
    bar = _bar_area(BE_BAR_D)
    # 12 bars: 3 stations along each edge, two layers through the thickness.
    n_station = BE_N_BAR // 4
    for sign in (-1.0, 1.0):
        for i in range(n_station):
            y = sign * (lw / 2.0 - COVER - i * (BOUNDARY_L - 2.0 * COVER) / max(n_station - 1, 1))
            for z_sign in (-1.0, 1.0):
                z = z_sign * (tw / 2.0 - COVER)
                fibers.append((y, z, bar, "steel"))
    return fibers


def section_equilibrium(phi: float, eps_a: float, fibers, laws) -> tuple[float, float]:
    axial = 0.0
    moment = 0.0
    for y, _z, area, name in fibers:
        eps = eps_a - phi * y
        stress, _tangent = _stress(eps, laws[name])
        axial += stress * area
        moment += stress * area * y
    return axial, moment


def _stress(eps: float, law: dict) -> tuple[float, float]:
    if law["kind"] == "steel":
        en = ES * eps / FY
        power = (1.0 + abs(en) ** STEEL_R0) ** (1.0 / STEEL_R0)
        stress = STEEL_B * ES * eps + (1.0 - STEEL_B) * ES * eps / power
        return stress, ES
    return _concrete_stress(eps, law)


def _concrete_stress(eps: float, law: dict) -> tuple[float, float]:
    fpc = law["fpc"]
    epsc0 = law["epsc0"]
    fpcu = law["fpcu"]
    eps_u = law["epsU"]
    if eps >= 0.0:
        return 0.0, 0.0
    if eps >= epsc0:
        x = eps / epsc0
        return fpc * (2.0 * x - x * x), fpc * (2.0 / epsc0 - 2.0 * eps / epsc0 ** 2)
    if eps >= eps_u:
        tangent = (fpcu - fpc) / (eps_u - epsc0)
        return fpc + tangent * (eps - epsc0), tangent
    return fpcu, 0.0


def _yield_equilibrium(fibers) -> dict:
    """First-yield, N = 0. Fiber stress resultant against an OpenSees zero-length section.

    Zero-tension concrete makes the axial residual non-smooth, so the curvature
    that balances N is bracketed rather than stepped with a tangent.
    """
    from scipy.optimize import brentq

    laws = _laws()
    z_bar = max(y for y, _z, _a, name in fibers if name == "steel")
    eps_y = FY / ES

    def axial_only(phi: float) -> float:
        eps_a = eps_y - phi * z_bar
        axial, _moment = section_equilibrium(phi, eps_a, fibers, laws)
        return axial

    lo, hi = 1.0e-6, 5.0e-3
    flo, fhi = axial_only(lo), axial_only(hi)
    grows = 0
    while flo * fhi > 0.0 and grows < 8:
        hi *= 2.0
        fhi = axial_only(hi)
        grows += 1
    if flo * fhi > 0.0:
        raise RuntimeError("yield curvature was not bracketed")
    phi = float(brentq(axial_only, lo, hi, xtol=1.0e-12))
    axial, moment = section_equilibrium(phi, eps_y - phi * z_bar, fibers, laws)
    m_ops = _opensees_section_moment(fibers, phi)
    rel = abs(m_ops - abs(moment)) / abs(moment)
    return {
        "My_kNm": abs(moment),
        "My_kNm_opensees": m_ops,
        "phi_y": phi,
        "axial_kN": axial,
        "rel": rel,
    }


def yield_column() -> dict:
    """N = 0 yield of one interior column."""
    out = _yield_equilibrium(column_fibers(1))
    out["rho"] = COL_N_BAR * _bar_area(COL_BAR_D) / (COL_B * COL_H)
    return out


def yield_wall() -> dict:
    """N = 0 yield of one perimeter wall, boundary bars at first yield."""
    out = _yield_equilibrium(wall_fibers())
    out["rho"] = BE_N_BAR * _bar_area(BE_BAR_D) / (WALL_TW * WALL_LW)
    return out


def _laws() -> dict:
    cover = _concrete_law(None)
    cover["kind"] = "concrete"
    core = _concrete_law(_mander_rect(COL_B, COL_H, COL_N_BAR, COL_BAR_D, COVER))
    core["kind"] = "concrete"
    wall = _concrete_law(_mander_rect(WALL_TW, BOUNDARY_L, BE_N_BAR // 2, BE_BAR_D, COVER))
    wall["kind"] = "concrete"
    return {
        "cover": cover,
        "core": core,
        "wallcore": wall,
        "steel": {"kind": "steel"},
    }


def _opensees_section_moment(fibers, phi: float) -> float:
    laws = _laws()
    ops.wipe()
    ops.model("basic", "-ndm", 2, "-ndf", 3)
    _define_materials(laws)
    ops.section("Fiber", 1, "-GJ", 1.0)
    for y, _z, area, name in fibers:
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
    ops.constraints("Plain")
    ops.numberer("Plain")
    ops.system("BandGeneral")
    ops.test("NormUnbalance", 1.0e-8, 40, 0)
    ops.algorithm("Newton")
    ops.integrator("DisplacementControl", 2, 3, phi / 25.0)
    ops.analysis("Static")
    if ops.analyze(25) != 0:
        ops.wipe()
        raise RuntimeError("column section did not reach phi_y")
    ops.reactions()
    moment = abs(ops.nodeReaction(1, 3))
    ops.wipe()
    return moment


def _define_materials(laws) -> None:
    # Concrete01 is compression only. The four arguments are the verified branch.
    # A parallel modulus of 1e-4 Ec keeps the section tangent invertible when a
    # fiber sits on the zero-tension or residual plateau. At the cover peak the
    # added stress is about 0.02% of fpc.
    # A parallel modulus of 1e-4 Ec keeps the tangent invertible on the
    # zero-tension and residual plateaus. At the cover peak the added stress
    # is about 0.02% of fpc.
    ops.uniaxialMaterial("Elastic", 9, 1.0e-4 * EC)
    for tag, key in ((101, "cover"), (102, "core"), (103, "wallcore")):
        law = laws[key]
        ops.uniaxialMaterial(
            "Concrete01", tag, law["fpc"], law["epsc0"], law["fpcu"], law["epsU"],
        )
        ops.uniaxialMaterial("Parallel", tag + 10, tag, 9)
        # A trial past 5% strain fails the step instead of committing a spun hinge.
        ops.uniaxialMaterial("MinMax", tag - 100, tag + 10, "-min", -0.05, "-max", 0.05)
    ops.uniaxialMaterial("Steel02", 105, FY, ES, STEEL_B, STEEL_R0, STEEL_CR1, STEEL_CR2)
    ops.uniaxialMaterial("MinMax", 5, 105, "-min", -0.05, "-max", 0.05)


@dataclass
class Built:
    arch: Archetype
    variant: str
    col: dict
    dia: dict
    base: list
    wall_lines: list
    centre_line: int
    mid_x: float
    kd_n_per_m: float
    factor: float
    wall_hinges: list = field(default_factory=list)
    col_hinges: list = field(default_factory=list)


def _dia_properties(arch: Archetype, variant: str) -> tuple[float, float, float]:
    """E*Iz (kN m2), G*Avy (kN), and the target K_d (N/m) for one diaphragm line."""
    et, gt, _ratio = cell_rigidities()
    factor = FACTORS[variant]
    if math.isinf(factor):
        return 0.0, 0.0, math.inf
    et *= factor
    gt *= factor
    ei = et * arch.depth ** 3 / 12.0 / 1000.0
    ga = K_SHEAR * gt * arch.depth / 1000.0
    kd = factor * kd_timoshenko(arch.length, arch.depth, cell_rigidities()[0], cell_rigidities()[1])
    return ei, ga, kd


_MESH_SCALE: dict[int, float] = {}


def diaphragm_discretization_factor(n_bay: int) -> float:
    """K_formula / K_of_the_beam_mesh, so the mesh matches the Timoshenko K_d.

    The mesh is the one used in the building: a node at mid-bay and at each frame.
    Simply-supported, uniform load lumped at the nodes.
    """
    if n_bay in _MESH_SCALE:
        return _MESH_SCALE[n_bay]
    arch = Archetype("calib", 1, n_bay, True)
    ei, ga, kd = _dia_properties(arch, "s8r_uncracked")
    ops.wipe()
    ops.model("basic", "-ndm", 3, "-ndf", 6)
    xs = []
    x = 0.0
    xs.append(x)
    for _i in range(n_bay):
        xs.append(x + 0.5 * BAY)
        x += BAY
        xs.append(x)
    ids = []
    for i, xv in enumerate(xs):
        tag = i + 1
        ops.node(tag, xv, 0.0, 0.0)
        ids.append(tag)
        if i == 0 or i == len(xs) - 1:
            ops.fix(tag, 1, 1, 1, 1, 1, 0)
        else:
            ops.fix(tag, 1, 0, 1, 1, 1, 0)
    ops.geomTransf("Linear", 1, 0.0, 0.0, 1.0)
    e_mod = EC
    g_mod = EC / (2.0 * (1.0 + NU))
    iz = ei / e_mod
    av = ga / g_mod
    for i in range(len(ids) - 1):
        ops.element(
            "elasticTimoshenkoBeam", 100 + i, ids[i], ids[i + 1],
            e_mod, g_mod, 1.0, 1.0, iz, iz, av, av, 1,
        )
    q = 1.0  # kN/m
    ops.timeSeries("Linear", 1)
    ops.pattern("Plain", 1, 1)
    for i in range(len(xs) - 1):
        dx = xs[i + 1] - xs[i]
        share = q * dx / 2.0
        ops.load(ids[i], 0.0, share, 0.0, 0.0, 0.0, 0.0)
        ops.load(ids[i + 1], 0.0, share, 0.0, 0.0, 0.0, 0.0)
    _static_setup()
    if ops.analyze(1) != 0:
        ops.wipe()
        raise RuntimeError("diaphragm mesh did not solve")
    mid = ids[len(ids) // 2]
    uy = ops.nodeDisp(mid, 2)
    ops.wipe()
    # K = (q L) / d, with q L = 1 * length kN, d in m, K in kN/m.
    k_mesh = arch.length / uy
    k_target = kd / 1000.0
    if uy <= 0:
        raise RuntimeError("diaphragm mesh deflected the wrong way")
    _MESH_SCALE[n_bay] = k_target / k_mesh
    return _MESH_SCALE[n_bay]


def _static_setup() -> None:
    ops.constraints("Transformation")
    ops.numberer("RCM")
    ops.system("BandGeneral")
    ops.test("NormUnbalance", 1.0e-8, 40, 0)
    ops.algorithm("Newton")
    ops.integrator("LoadControl", 1.0)
    ops.analysis("Static")


def build(arch: Archetype, variant: str, mesh_scale: float | None = None) -> Built:
    """Fiber walls and fishbone frames. Diaphragm is a Timoshenko chain, or rigid."""
    if mesh_scale is None and variant != "rigid":
        mesh_scale = diaphragm_discretization_factor(arch.n_bay)
    if mesh_scale is None:
        mesh_scale = 1.0
    ops.wipe()
    ops.model("basic", "-ndm", 3, "-ndf", 6)
    laws = _laws()
    _define_materials(laws)
    # Beam spring: 0.5 cracked EI. Author to confirm the half.
    inertia_beam = 0.5 * BEAM_B * BEAM_H ** 3 / 12.0
    n_beams = WIDTH_BAYS
    k_rot = 12.0 * n_beams * EC * inertia_beam / BAY
    g_mod = EC / (2.0 * (1.0 + NU))
    av_wall = WALLS_PER_END * WALL_SHEAR_FACTOR * K_SHEAR * WALL_TW * WALL_LW
    ops.uniaxialMaterial("Elastic", 20, k_rot)
    ops.uniaxialMaterial("Elastic", 21, g_mod * av_wall)
    ops.uniaxialMaterial("Elastic", 22, g_mod * COL_B * COL_H)
    ops.uniaxialMaterial("Elastic", 23, EC * 0.1)
    _section_library(arch)
    ops.geomTransf("PDelta", 1, 1.0, 0.0, 0.0)
    ops.geomTransf("Linear", 2, 0.0, 0.0, 1.0)

    n_line = arch.n_bay + 1
    centre = arch.n_bay // 2
    col = {}
    dia = {}
    bases = []
    wall_hinges: list[int] = []
    col_hinges: list[int] = []
    z = [i * STOREY_H for i in range(arch.n_storey + 1)]
    for i in range(n_line):
        x = i * BAY
        for lev, zv in enumerate(z):
            ctag = 10_000 + i * 100 + lev
            ops.node(ctag, x, B_WIDTH / 2.0, zv)
            col[(i, lev)] = ctag
            if lev == 0:
                ops.fix(ctag, 1, 1, 1, 1, 1, 1)
                bases.append(ctag)
            else:
                ops.fix(ctag, 1, 0, 0, 0, 1, 1)
                dtag = 20_000 + i * 100 + lev
                ops.node(dtag, x, B_WIDTH / 2.0, zv)
                dia[(i, lev)] = dtag
                if variant == "rigid":
                    # Only UY is structural. The floor master retains it below.
                    ops.fix(dtag, 1, 0, 1, 1, 1, 1)
                else:
                    ops.fix(dtag, 1, 0, 1, 1, 1, 0)
                    ops.equalDOF(dtag, ctag, 2)
        is_wall = arch.walls and i in (0, n_line - 1)
        hinges = hinge_lengths(arch.n_storey)
        for lev in range(arch.n_storey):
            _mesh_storey(
                i, lev, z[lev], is_wall, hinges, col,
                wall_hinges if is_wall else col_hinges,
            )
        if not is_wall:
            for lev in range(1, arch.n_storey + 1):
                dummy = 40_000 + i * 100 + lev
                ops.node(dummy, i * BAY, B_WIDTH / 2.0, z[lev])
                ops.fix(dummy, 1, 1, 1, 1, 1, 1)
                ops.element("zeroLength", 41_000 + i * 100 + lev, dummy, col[(i, lev)], "-mat", 20, "-dir", 4)
    # Mid-bay diaphragm nodes.
    for i in range(arch.n_bay):
        x = (i + 0.5) * BAY
        for lev in range(1, arch.n_storey + 1):
            mtag = 60_000 + i * 100 + lev
            ops.node(mtag, x, B_WIDTH / 2.0, z[lev])
            dia[("m", i, lev)] = mtag
            if variant == "rigid":
                ops.fix(mtag, 1, 0, 1, 1, 1, 1)
            else:
                ops.fix(mtag, 1, 0, 1, 1, 1, 0)
    _mass_and_gravity(arch, col, dia)
    if variant == "rigid":
        for lev in range(1, arch.n_storey + 1):
            master = 70_000 + lev
            ops.node(master, arch.length / 2.0, B_WIDTH / 2.0, z[lev])
            ops.fix(master, 1, 0, 1, 1, 1, 1)
            for i in range(n_line):
                ops.equalDOF(master, dia[(i, lev)], 2)
                ops.equalDOF(master, col[(i, lev)], 2)
            for i in range(arch.n_bay):
                ops.equalDOF(master, dia[("m", i, lev)], 2)
    else:
        ei, ga, _kd = _dia_properties(arch, variant)
        ei *= mesh_scale
        ga *= mesh_scale
        e_mod = EC
        iz = ei / e_mod
        av = ga / g_mod
        etag = 80_000
        for lev in range(1, arch.n_storey + 1):
            chain = []
            for i in range(arch.n_bay):
                chain.append(dia[(i, lev)])
                chain.append(dia[("m", i, lev)])
            chain.append(dia[(arch.n_bay, lev)])
            for a, b in zip(chain, chain[1:]):
                ops.element(
                    "elasticTimoshenkoBeam", etag, a, b,
                    e_mod, g_mod, 1.0e-4, 1.0, iz, iz, av, av, 2,
                )
                etag += 1
    kd = kd_variant(arch.length, arch.depth, variant)
    return Built(
        arch=arch, variant=variant, col=col, dia=dia, base=bases,
        wall_lines=[0, arch.n_bay] if arch.walls else [],
        centre_line=centre, mid_x=arch.length / 2.0, kd_n_per_m=kd,
        factor=FACTORS[variant], wall_hinges=wall_hinges, col_hinges=col_hinges,
    )


def _lump_uniaxial(fibers: list[tuple]) -> list[tuple]:
    """Same-y fibers share one strain when curvature about the section z axis is the only demand.

    Joints fix rotation about global Y, so the vertical members do not curve
    about local y. Areas at one lever arm and one material add. The stress
    resultants in axial force and in-plane moment stay the same.
    """
    totals: dict[tuple[float, str], float] = {}
    for y, _z, area, name in fibers:
        key = (round(float(y), 6), str(name))
        totals[key] = totals.get(key, 0.0) + float(area)
    return [(y, 0.0, area, name) for (y, name), area in totals.items()]


def _origin_tangent(name: str, laws: dict) -> float:
    """Uniaxial modulus at zero strain. Concrete01 starts on the parabola through the peak."""
    if name == "steel":
        return ES
    law = laws[name]
    return 2.0 * float(law["fpc"]) / float(law["epsc0"])


def _elastic_resultants(fibers: list[tuple], laws: dict) -> tuple[float, float, float]:
    """EA, EIz (about z, lever y), EIy (about y, lever z) at the origin tangent."""
    ea = eiz = eiy = 0.0
    for y, z, area, name in fibers:
        modulus = _origin_tangent(name, laws)
        ea += modulus * area
        eiz += modulus * area * y * y
        eiy += modulus * area * z * z
    return ea, eiz, eiy


def _put_elastic(tag: int, agg: int, fibers: list[tuple], laws: dict, shear_vy: int) -> None:
    ea, eiz, eiy = _elastic_resultants(fibers, laws)
    area = ea / EC
    iz = eiz / EC
    iy = max(eiy / EC, 1.0e-6)
    ops.section("Elastic", tag, EC, area, iz, iy, EC / (2.0 * (1.0 + NU)), 1.0)
    ops.section("Aggregator", agg, shear_vy, "Vy", 22, "Vz", 23, "T", "-section", tag)


def _section_library(arch: Archetype) -> None:
    del arch
    laws = _laws()
    n_parallel = WIDTH_BAYS + 1
    column = column_fibers(n_parallel)
    ops.section("Fiber", 1, "-GJ", 1.0)
    for y, z, area, name in _lump_uniaxial(column):
        mat = {"cover": 1, "core": 2, "wallcore": 3, "steel": 5}[name]
        ops.fiber(y, z, area, mat)
    ops.section("Aggregator", 11, 22, "Vy", 22, "Vz", 23, "T", "-section", 1)
    ops.beamIntegration("Legendre", 1, 11, 3)
    # Clear-span column elements stay dispBeamColumn. Their section is the
    # origin-tangent elastic equivalent, so the plastic rotation sits in Lp.
    _put_elastic(3, 13, column, laws, 22)
    ops.beamIntegration("Legendre", 3, 13, 2)
    wall = []
    for _copy in range(WALLS_PER_END):
        wall.extend(wall_fibers())
    ops.section("Fiber", 2, "-GJ", 1.0)
    for y, z, area, name in _lump_uniaxial(wall):
        mat = {"cover": 1, "core": 2, "wallcore": 3, "steel": 5}[name]
        ops.fiber(y, z, area, mat)
    ops.section("Aggregator", 12, 21, "Vy", 22, "Vz", 23, "T", "-section", 2)
    # Three Gauss-Legendre points. The hinge length is the node spacing.
    ops.beamIntegration("Legendre", 2, 12, 3)
    _put_elastic(4, 14, wall, laws, 21)
    ops.beamIntegration("Legendre", 4, 14, 2)


def _mesh_storey(line: int, lev: int, z0: float, is_wall: bool, hinges: dict, col: dict, hinge_tags: list) -> None:
    """Plastic-hinge dispBeamColumn of length Lp, then two elements on the clear height.

    A wall hinge sits at the base of the storey. The ground storey uses the
    long (A.9) wall length. A column has a hinge at each end. Node I of a
    hinge element is the member end, so Gauss point 1 is the point nearest
    that end.
    """
    height = STOREY_H
    x = line * BAY
    stations = []
    if is_wall:
        lp = hinges["Lp_wall_base_m"] if lev == 0 else hinges["Lp_wall_other_m"]
        if lp <= 0.05 or lp >= height - 0.10:
            raise RuntimeError(f"wall Lp {lp} does not fit in the storey")
        clear = height - lp
        stations = [lp, lp + 0.5 * clear]
        # Plastic hinge only at the base of the wall. An upper-storey fiber
        # hinge lost its tangent at first cracking and the joint spun.
        hinge_slots = {0} if lev == 0 else set()
        integ = 2
        integ_clear = 4
        kind = 50_000
    else:
        lp = hinges["Lp_column_m"]
        if 2.0 * lp >= height - 0.10:
            raise RuntimeError(f"column Lp {lp} does not fit twice in the storey")
        clear = height - 2.0 * lp
        stations = [lp, lp + 0.5 * clear, height - lp]
        hinge_slots = {0, 3}
        integ = 1
        integ_clear = 3
        kind = 30_000
    nodes = [col[(line, lev)]]
    for mark, dz in enumerate(stations, start=1):
        tag = 90_000 + line * 200 + lev * 10 + mark
        ops.node(tag, x, B_WIDTH / 2.0, z0 + dz)
        ops.fix(tag, 1, 0, 0, 0, 1, 1)
        nodes.append(tag)
    nodes.append(col[(line, lev + 1)])
    pairs = []
    if is_wall:
        pairs = [(nodes[0], nodes[1]), (nodes[1], nodes[2]), (nodes[2], nodes[3])]
    else:
        # Top hinge runs from the joint down, so its first Gauss point is at the top.
        pairs = [
            (nodes[0], nodes[1]),
            (nodes[1], nodes[2]),
            (nodes[2], nodes[3]),
            (nodes[4], nodes[3]),
        ]
    for slot, (ni, nj) in enumerate(pairs):
        tag = kind + line * 100 + lev * 10 + slot
        use = integ if slot in hinge_slots else integ_clear
        ops.element("dispBeamColumn", tag, ni, nj, 1, use)
        if slot in hinge_slots:
            hinge_tags.append(tag)


def _mass_and_gravity(arch: Archetype, col: dict, dia: dict) -> None:
    p_seismic = seismic_pressure()
    p_dead = dead_pressure()
    area_bay = BAY * arch.depth
    # Frame line tributary is half a bay at the ends and one bay inside.
    # Mid-bay nodes take half of that bay's slab mass; the frame line keeps the rest
    # plus the vertical members. Horizontal mass of the slab is split in half so the
    # mid-bay node is a real inertia, not an empty station.
    ops.timeSeries("Linear", 1)
    ops.pattern("Plain", 1, 1)
    for i in range(arch.n_bay + 1):
        trib_bays = 0.5 if i in (0, arch.n_bay) else 1.0
        slab_area = trib_bays * area_bay
        for lev in range(1, arch.n_storey + 1):
            member = _member_weight(arch, i, lev)
            # Half the slab mass sits on the mid-bay nodes, so the frame line keeps half.
            slab_mass_weight = 0.5 * slab_area * p_seismic
            mass = (slab_mass_weight + member) / G_GRAV
            dead = 0.5 * slab_area * p_dead + member
            dtag = dia[(i, lev)]
            rot = mass * BAY ** 2 / 12.0
            ops.mass(dtag, 0.0, mass, 0.0, rot, rot, rot)
            ops.load(col[(i, lev)], 0.0, 0.0, -dead, 0.0, 0.0, 0.0)
    for i in range(arch.n_bay):
        slab_area = 0.5 * area_bay
        mass = slab_area * p_seismic / G_GRAV
        for lev in range(1, arch.n_storey + 1):
            mtag = dia[("m", i, lev)]
            rot = mass * (0.5 * BAY) ** 2 / 12.0
            ops.mass(mtag, 0.0, mass, 0.0, rot, rot, rot)


def _member_weight(arch: Archetype, line: int, level: int) -> float:
    """kN of columns or walls and the beams that frame into this line, one storey."""
    del level
    if arch.walls and line in (0, arch.n_bay):
        return WALLS_PER_END * GAMMA * WALL_TW * WALL_LW * STOREY_H
    n_col = WIDTH_BAYS + 1
    col_w = n_col * GAMMA * COL_B * COL_H * STOREY_H
    beam_w = WIDTH_BAYS * GAMMA * BEAM_B * BEAM_H * BAY
    return col_w + beam_w


def gravity(steps: int = 10) -> None:
    _static_setup()
    # The mesh check stays at 1e-8. Gravity residual on the fiber sections
    # sits just above that while the displacement increment is already zero.
    ops.test("NormUnbalance", 1.0e-6, 40, 0)
    ops.integrator("LoadControl", 1.0 / steps)
    ops.analysis("Static")
    for _ in range(steps):
        if ops.analyze(1) != 0:
            ops.algorithm("KrylovNewton")
            if ops.analyze(1) != 0:
                raise RuntimeError("gravity step did not converge")
    ops.loadConst("-time", 0.0)


def periods(n_mode: int = 3) -> list[float]:
    ops.wipeAnalysis()
    ops.constraints("Transformation")
    ops.numberer("RCM")
    ops.system("BandGeneral")
    # Arpack is fast on the flexible diaphragms. A rigid floor master makes
    # that factorization fail, so those models use the full generalized solver.
    try:
        values = ops.eigen(n_mode)
    except Exception:
        ops.wipeAnalysis()
        ops.constraints("Transformation")
        ops.numberer("RCM")
        ops.system("FullGeneral")
        values = ops.eigen("-fullGenLapack", n_mode)
    out = []
    for lam in values:
        if lam <= 0:
            continue
        out.append(2.0 * math.pi / math.sqrt(lam))
    return out


def rayleigh_committed(t1: float, t3: float, zeta: float = ZETA_DAMP) -> tuple[float, float]:
    w1 = 2.0 * math.pi / t1
    w3 = 2.0 * math.pi / t3
    a_m = zeta * 2.0 * w1 * w3 / (w1 + w3)
    b_k = zeta * 2.0 / (w1 + w3)
    ops.rayleigh(a_m, 0.0, 0.0, b_k)
    return a_m, b_k


def static_lateral(built: Built, force_kN: float = 100.0) -> dict:
    """Roof load split across frame lines. Base shear must match the applied force."""
    n_line = built.arch.n_bay + 1
    share = force_kN / n_line
    ops.timeSeries("Linear", 3)
    ops.pattern("Plain", 3, 3)
    for i in range(n_line):
        # Top floor only.
        ops.load(built.col[(i, built.arch.n_storey)], 0.0, share, 0.0, 0.0, 0.0, 0.0)
    _static_setup()
    ops.integrator("LoadControl", 0.2)
    ops.analysis("Static")
    for _ in range(5):
        if ops.analyze(1) != 0:
            ops.algorithm("ModifiedNewton")
            if ops.analyze(1) != 0:
                raise RuntimeError("lateral equilibrium load did not converge")
    ops.reactions()
    # OpenSees reports the support force on the node, opposite the applied load.
    shear = 0.0
    for node in built.base:
        shear -= ops.nodeReaction(node, 2)
    applied = force_kN * ops.getLoadFactor(3)
    return {
        "base_shear_kN": shear,
        "applied_kN": applied,
        "rel": abs(shear - applied) / abs(applied),
        "roof_wall_m": ops.nodeDisp(built.col[(0, built.arch.n_storey)], 2),
    }


def _extreme_core_points(fibers, law: str) -> list[tuple[float, float]]:
    """One confined fiber at each sign of the in-plane lever arm."""
    pts = [(y, z) for y, z, _area, name in fibers if name == law]
    if not pts:
        return []
    ymax = max(abs(y) for y, _z in pts)
    chosen = []
    seen = set()
    for sign in (-1.0, 1.0):
        target = sign * ymax
        y, z = min(pts, key=lambda item: abs(item[0] - target))
        key = (round(y, 8), round(z, 8))
        if key in seen:
            continue
        seen.add(key)
        chosen.append((float(y), float(z)))
    return chosen


def _member_tags(built: Built) -> tuple[list[int], list[int]]:
    """Plastic-hinge dispBeamColumn tags. Walls use 50_000, frames use 30_000."""
    return list(built.wall_hinges), list(built.col_hinges)


def _keep_min(current: float, new: float) -> float:
    if new != new:
        return current
    if current != current:
        return new
    return min(current, new)


def _record_fiber(folder: Path, name: str, elements: list[int], y: float, z: float) -> None:
    """Gauss point 1 of each hinge element. Node I is the member end."""
    if not elements:
        return
    ops.recorder(
        "Element", "-file", str(folder / name), "-time", "-precision", 8,
        "-ele", *elements, "section", 1, "fiber", y, z, "stressStrain",
    )


def _peak_recorded(path: Path, n_ele: int, how: str) -> float:
    table = _as_table(path)
    if table.size == 0 or table.shape[1] < 2:
        return float("nan")
    data = table[:, 1:]
    if n_ele > 0 and data.shape[1] == 2 * n_ele:
        data = data[:, 1::2]
    if how == "min":
        return float(np.min(data))
    return float(np.max(data))


def _mid_bay_index(arch: Archetype) -> int:
    mid_i = int(round(arch.length / 2.0 / BAY - 0.5))
    return min(max(mid_i, 0), arch.n_bay - 1)


def _as_table(path: Path) -> np.ndarray:
    if not path.exists() or path.stat().st_size == 0:
        return np.zeros((0, 0))
    table = np.loadtxt(path)
    if table.size == 0:
        return np.zeros((0, 0))
    if table.ndim == 1:
        table = table.reshape(1, -1)
    return table


def _ground_on_times(acc: list[float], dt: float, times: np.ndarray) -> np.ndarray:
    """Same piecewise-linear ground acceleration as _ground_acc, in m/s^2."""
    acc_arr = np.asarray(acc, dtype=float)
    x = np.asarray(times, dtype=float) / dt
    at_end = x >= (len(acc_arr) - 1)
    i = np.minimum(np.floor(x).astype(int), len(acc_arr) - 2)
    i = np.maximum(i, 0)
    frac = x - np.floor(x)
    out = (acc_arr[i] * (1.0 - frac) + acc_arr[i + 1] * frac) * G_GRAV
    out[at_end] = acc_arr[-1] * G_GRAV
    return out


def _start_history(built: Built, folder: Path) -> None:
    """Record the same nodes the step loop used to query, at 16 significant figures."""
    arch = built.arch
    n = arch.n_storey
    mid_i = _mid_bay_index(arch)
    disp_nodes = [built.col[(0, lev)] for lev in range(n + 1)]
    if arch.walls:
        disp_nodes.extend(built.col[(arch.n_bay, lev)] for lev in range(n + 1))
    disp_nodes.extend(built.col[(built.centre_line, lev)] for lev in range(n + 1))
    mid_nodes = [built.dia[("m", mid_i, lev)] for lev in range(1, n + 1)]
    disp_nodes.extend(mid_nodes)
    acc_nodes = [built.dia[(0, lev)] for lev in range(1, n + 1)]
    acc_nodes.extend(mid_nodes)
    common = ("-time", "-precision", 16)
    ops.recorder(
        "Node", "-file", str(folder / "disp.txt"), *common,
        "-node", *disp_nodes, "-dof", 2, "disp",
    )
    ops.recorder(
        "Node", "-file", str(folder / "acc.txt"), *common,
        "-node", *acc_nodes, "-dof", 2, "accel",
    )
    ops.recorder(
        "Node", "-file", str(folder / "reac.txt"), *common,
        "-node", *built.base, "-dof", 2, "reaction",
    )


def _history_edps(built: Built, folder: Path, acc: list[float], dt_rec: float) -> dict:
    """Peaks from the recorder files. Empty history leaves NaN demands."""
    disp = _as_table(folder / "disp.txt")
    accel = _as_table(folder / "acc.txt")
    reac = _as_table(folder / "reac.txt")
    nan = float("nan")
    blank = {
        "peak_base_shear_kN": nan,
        "peak_wall_base_shear_kN": nan,
        "peak_interior_col_shear_share": nan,
        "peak_wall_roof_drift": nan,
        "peak_wall_isd": nan,
        "peak_column_isd": nan,
        "peak_diaphragm_drift_m": nan,
        "pfa_mid_g": nan,
        "pfa_wall_g": nan,
        "omega_d": nan,
        "residual_wall_drift": nan,
        "residual_column_drift": nan,
        "drift_amp_ratio": nan,
    }
    if disp.size == 0 or accel.size == 0 or reac.size == 0:
        return blank
    arch = built.arch
    n = arch.n_storey
    height = arch.height
    c0 = 1
    wall0 = disp[:, c0:c0 + n + 1]
    c0 += n + 1
    if arch.walls:
        wall2 = disp[:, c0:c0 + n + 1]
        c0 += n + 1
    else:
        wall2 = wall0
    centre = disp[:, c0:c0 + n + 1]
    c0 += n + 1
    mids = disp[:, c0:c0 + n]
    roof = max(float(np.max(np.abs(wall0[:, -1]))), float(np.max(np.abs(wall2[:, -1])))) / height
    wall_isd = max(
        float(np.max(np.abs(np.diff(wall0, axis=1)) / STOREY_H)),
        float(np.max(np.abs(np.diff(wall2, axis=1)) / STOREY_H)),
    )
    col_isd = float(np.max(np.abs(np.diff(centre, axis=1)) / STOREY_H))
    chord = 0.5 * (wall0[:, 1:] + wall2[:, 1:])
    peak_dia = float(np.max(np.abs(mids - chord)))
    ground = _ground_on_times(acc, dt_rec, accel[:, 0])
    a_wall = accel[:, 1:1 + n] + ground[:, None]
    a_mid = accel[:, 1 + n:1 + 2 * n] + ground[:, None]
    peak_acc_wall = float(np.max(np.abs(a_wall)))
    peak_acc_mid = float(np.max(np.abs(a_mid)))
    totals = reac[:, 1:].sum(axis=1)
    abs_total = np.abs(totals)
    at = int(np.argmax(abs_total))
    if arch.walls:
        wall_shear = reac[:, 1] + reac[:, 1 + arch.n_bay]
        interior = totals - wall_shear
        peak_wall_shear = float(np.max(np.abs(wall_shear)))
    else:
        # No walls. The frame base shear is the lateral-system base shear.
        interior = totals
        peak_wall_shear = float(np.max(abs_total))
    share = float(abs(interior[at]) / abs_total[at]) if abs_total[at] > 0.0 else nan
    return {
        "peak_base_shear_kN": float(np.max(abs_total)),
        "peak_wall_base_shear_kN": peak_wall_shear,
        "peak_interior_col_shear_share": share,
        "peak_wall_roof_drift": roof,
        "peak_wall_isd": wall_isd,
        "peak_column_isd": col_isd,
        "peak_diaphragm_drift_m": peak_dia,
        "pfa_mid_g": peak_acc_mid / G_GRAV,
        "pfa_wall_g": peak_acc_wall / G_GRAV,
        "omega_d": peak_acc_mid / peak_acc_wall if peak_acc_wall > 0.0 else nan,
        "residual_wall_drift": abs(float(wall0[-1, -1])) / height,
        "residual_column_drift": abs(float(centre[-1, -1])) / height,
        "drift_amp_ratio": col_isd / wall_isd if wall_isd > 0.0 else nan,
    }


def run_nltha(built: Built, accel_g: np.ndarray, dt_rec: float, dt_step: float = 0.02) -> dict:
    """HHT on the committed-stiffness Rayleigh model. Substeps when Newton stalls."""
    t_modes = periods(3)
    if len(t_modes) < 1:
        raise RuntimeError("eigen returned no period")
    t1 = t_modes[0]
    t3 = t_modes[2] if len(t_modes) > 2 else t_modes[-1] * 0.3
    rayleigh_committed(t1, t3)
    series_path = _write_accel_file(accel_g)
    ops.timeSeries("Path", 4, "-dt", dt_rec, "-filePath", str(series_path), "-factor", G_GRAV)
    acc = [float(a) for a in accel_g]
    ops.pattern("UniformExcitation", 4, 2, "-accel", 4)
    ops.wipeAnalysis()
    ops.constraints("Transformation")
    ops.numberer("RCM")
    # P-Delta makes the tangent unsymmetric. UmfPack factors that; BandGeneral was the step cost.
    ops.system("UmfPack")
    # Primary test is the displacement increment, in metres and radians.
    # EnergyIncr is kN·m. The last fallback is still NormDispIncr 1e-5.
    ops.test("NormDispIncr", 1.0e-6, 40, 0)
    ops.algorithm("KrylovNewton")
    # alpha < 1 adds a little high-frequency dissipation so the zero-tension
    # kink does not throw the step off the softening branch. alpha = 1 is Newmark.
    ops.integrator("HHT", 0.9)
    ops.analysis("Transient")
    folder = Path(tempfile.mkdtemp(prefix="nltha_edp_"))
    _start_history(built, folder)
    wall_eles, col_eles = _member_tags(built)
    wall_core = _extreme_core_points(wall_fibers(), "wallcore")
    wall_steel = _extreme_core_points(wall_fibers(), "steel")
    col_core = _extreme_core_points(column_fibers(1), "core")
    col_steel = _extreme_core_points(column_fibers(1), "steel")
    for label, elements, points in (
        ("wall_core", wall_eles, wall_core),
        ("wall_steel", wall_eles, wall_steel),
        ("col_core", col_eles, col_core),
        ("col_steel", col_eles, col_steel),
    ):
        for index, (y, z) in enumerate(points):
            _record_fiber(folder, f"{label}_{index}.txt", elements, y, z)
    t_end = dt_rec * (len(acc) - 1)
    t = 0.0
    step = dt_step
    max_norm = 0.0
    loosest = "NormDispIncr 1e-6"
    substeps = 0
    n_ok = 0
    converged = False
    try:
        while t < t_end - 1.0e-8:
            remain = t_end - t
            if step >= dt_step - 1.0e-12 and remain >= dt_step - 1.0e-12:
                n_batch = min(10, int(math.floor((remain + 1.0e-9) / dt_step)))
                ops.test("NormDispIncr", 1.0e-6, 25, 0)
                ops.algorithm(
                    "NewtonLineSearch", "-type", "Bisection", "-tol", 0.8,
                    "-maxIter", 20, "-minEta", 0.01, "-maxEta", 1.0,
                )
                t0 = float(ops.getTime())
                code = ops.analyze(n_batch, dt_step)
                t = float(ops.getTime())
                n_ok += max(0, int(round((t - t0) / dt_step)))
                if code == 0:
                    used = int(_as_float(ops.testIter()))
                    max_norm = max(max_norm, _converged_norm(used))
                    continue
            this = min(step, t_end - float(ops.getTime()))
            if this <= 1.0e-12:
                break
            ok, norm, _iters, test_name = _one_step(this)
            if not ok:
                step = this * 0.5
                substeps += 1
                if step < dt_step / 256.0:
                    break
                continue
            t = float(ops.getTime())
            n_ok += 1
            max_norm = max(max_norm, norm)
            if test_name != "NormDispIncr 1e-6":
                loosest = test_name
            step = min(dt_step, step * 1.25)
        else:
            converged = True
        if t >= t_end - 1.0e-6:
            converged = True
        ops.remove("recorders")
        edps = _history_edps(built, folder, acc, dt_rec)
        peak_wall_strain = _group_peak(folder, "wall_core", len(wall_eles), len(wall_core), "min")
        peak_col_strain = _group_peak(folder, "col_core", len(col_eles), len(col_core), "min")
        peak_wall_steel = _group_peak(folder, "wall_steel", len(wall_eles), len(wall_steel), "max")
        peak_col_steel = _group_peak(folder, "col_steel", len(col_eles), len(col_steel), "max")
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    edps["converged"] = converged
    edps["T_s"] = t_modes
    edps["max_unbalance"] = max_norm
    edps["convergence_test"] = loosest
    edps["substeps"] = substeps
    edps["n_steps"] = n_ok
    edps["peak_wall_core_strain"] = peak_wall_strain
    edps["peak_col_core_strain"] = peak_col_strain
    edps["peak_wall_steel_strain"] = peak_wall_steel
    edps["peak_col_steel_strain"] = peak_col_steel
    edps["residual_midspan_drift"] = edps["residual_column_drift"]
    return edps


def _group_peak(folder: Path, label: str, n_ele: int, n_pts: int, how: str) -> float:
    if n_ele < 1 or n_pts < 1:
        return float("nan")
    values = [_peak_recorded(folder / f"{label}_{index}.txt", n_ele, how) for index in range(n_pts)]
    finite = [value for value in values if value == value]
    if not finite:
        return float("nan")
    return min(finite) if how == "min" else max(finite)


def _write_accel_file(accel_g: np.ndarray) -> Path:
    folder = Path(tempfile.gettempdir()) / "diaphragm_rom_gm"
    folder.mkdir(exist_ok=True)
    path = folder / f"accel_{os.getpid()}.txt"
    np.savetxt(path, np.asarray(accel_g, dtype=float), fmt="%.8e")
    return path


def _ground_acc(acc: list[float], dt: float, t: float) -> float:
    x = t / dt
    i = int(x)
    if i >= len(acc) - 1:
        return acc[-1] * G_GRAV
    frac = x - i
    return (acc[i] * (1.0 - frac) + acc[i + 1] * frac) * G_GRAV


def _one_step(dt: float) -> tuple[bool, float, int, str]:
    """Tightest test that converges. Never looser than NormDispIncr 1e-5.

    NormDispIncr is the norm of the displacement increment (m and rad).
    EnergyIncr is the increment of energy (kN·m). The returned residual is
    the accepted test norm, not a looser unbalance. A committed step stops
    at the first success, so an elastic step pays for one test only.
    """
    tests = (
        ("NormDispIncr", 1.0e-6, "NormDispIncr 1e-6"),
        ("NormDispIncr", 1.0e-5, "NormDispIncr 1e-5"),
    )
    algorithms = (
        ("KrylovNewton", 25),
        ("NewtonLineSearch", 30),
        ("Newton", 30),
        ("ModifiedNewton", 40),
    )
    for test, tol, label in tests:
        for algorithm, niter in algorithms:
            ops.test(test, tol, niter, 0)
            if algorithm == "NewtonLineSearch":
                ops.algorithm(
                    algorithm, "-type", "Bisection", "-tol", 0.8,
                    "-maxIter", 20, "-minEta", 0.01, "-maxEta", 1.0,
                )
            else:
                ops.algorithm(algorithm)
            if ops.analyze(1, dt) == 0:
                used = int(_as_float(ops.testIter()))
                return True, _converged_norm(used), used, label
    return False, float("inf"), 0, "failed"


def _converged_norm(n_iter: int) -> float:
    """testNorm is a fixed buffer padded with zeros after the accepted iteration."""
    raw = ops.testNorm()
    if not isinstance(raw, (list, tuple)):
        return abs(float(raw))
    if n_iter <= 0 or n_iter > len(raw):
        return abs(float(raw[0])) if raw else float("inf")
    return abs(float(raw[n_iter - 1]))


def _as_float(value) -> float:
    """Last entry when OpenSees returns the whole norm history."""
    if isinstance(value, (list, tuple)):
        return float(value[-1])
    return float(value)


def _failed(built, t_modes, max_norm, substeps, n_ok) -> dict:
    del built
    return {
        "converged": False,
        "T_s": t_modes,
        "max_unbalance": max_norm,
        "substeps": substeps,
        "n_steps": n_ok,
    }


def floor_seismic_tonne(arch: Archetype) -> float:
    """Seismic mass of one floor, in tonnes (kN·s^2/m). Slab plus one storey of members."""
    slab = arch.length * arch.depth * seismic_pressure() / G_GRAV
    members = sum(_member_weight(arch, i, 1) for i in range(arch.n_bay + 1)) / G_GRAV
    return slab + members


def _kd_parts(length: float, depth: float) -> dict:
    """Closed-form Timoshenko split. K_d = L / (d_flexure + d_shear).

    d_flexure is the Euler-Bernoulli mid-span term 5 L^4 / (384 EI) and
    d_shear is L^2 / (8 k GA), with EI = Et B^3/12 and k GA = (5/6) Gt B.
    The plan scaling is that expression. It is not a chain of storey springs.
    """
    et, gt, _ratio = cell_rigidities()
    bend = 5.0 * length ** 4 / (384.0 * et * depth ** 3 / 12.0)
    shear = length ** 2 / (8.0 * K_SHEAR * gt * depth)
    kd = length / (bend + shear)
    return {
        "K_d_N_per_m": kd,
        "d_flexure_m": bend,
        "d_shear_m": shear,
        "flexure_share": bend / (bend + shear),
        "shear_share": shear / (bend + shear),
    }


def modal_pair(arch: Archetype) -> dict:
    """Wall period and diaphragm period on elastic cantilevers and the Timoshenko chain.

    T_w is the uncracked fundamental period of the lateral system with the
    whole floor mass on a rigid diaphragm and no flexible diaphragm. T_d is
    the in-plane period of one floor with the end supports fixed. Both are
    OpenSees eigenvalues. K_d is the closed-form Timoshenko stiffness.
    """
    kd = kd_variant(arch.length, arch.depth, "s8r_uncracked")
    kw = k_wall_group(arch.height) if arch.walls else _frame_k(arch)
    # Uncracked cantilever. The whole floor mass is on the lateral system.
    ops.wipe()
    ops.model("basic", "-ndm", 2, "-ndf", 3)
    inertia, area_s = wall_cantilever_k()
    g_mod = EC / (2.0 * (1.0 + NU))
    ops.node(1, 0.0, 0.0)
    ops.fix(1, 1, 1, 1)
    for lev in range(1, arch.n_storey + 1):
        ops.node(lev + 1, 0.0, lev * STOREY_H)
    ops.geomTransf("Linear", 1)
    if arch.walls:
        av = area_s * WALLS_PER_END * 2.0
        a_ax = WALL_TW * WALL_LW * WALLS_PER_END * 2.0
        inertia = inertia * WALLS_PER_END * 2.0
    else:
        n_col = (WIDTH_BAYS + 1) * (arch.n_bay + 1)
        inertia = n_col * COL_B * COL_H ** 3 / 12.0
        av = n_col * K_SHEAR * COL_B * COL_H
        a_ax = n_col * COL_B * COL_H
    for lev in range(arch.n_storey):
        ops.element(
            "elasticTimoshenkoBeam", lev + 1, lev + 1, lev + 2,
            EC, g_mod, a_ax, inertia, av, 1,
        )
    if not arch.walls:
        # The bare frame is not a stack of cantilevers. Each floor has the
        # same beam springs the building uses, summed over the frame lines.
        inertia_beam = 0.5 * BEAM_B * BEAM_H ** 3 / 12.0
        k_rot = (arch.n_bay + 1) * 12.0 * WIDTH_BAYS * EC * inertia_beam / BAY
        ops.uniaxialMaterial("Elastic", 1, k_rot)
        for lev in range(1, arch.n_storey + 1):
            fixed = 100 + lev
            ops.node(fixed, 0.0, lev * STOREY_H)
            ops.fix(fixed, 1, 1, 1)
            ops.element("zeroLength", 200 + lev, fixed, lev + 1, "-mat", 1, "-dir", 3)
    mass = floor_seismic_tonne(arch)
    for lev in range(1, arch.n_storey + 1):
        ops.mass(lev + 1, mass, 1.0e-8, 1.0e-8)
    ops.system("FullGeneral")
    ops.numberer("Plain")
    ops.constraints("Plain")
    lam = ops.eigen(1)[0]
    t_w = 2.0 * math.pi / math.sqrt(lam)
    # One floor, end supports fixed. Mass matches the building split.
    ops.wipe()
    parts = _kd_parts(arch.length, arch.depth)
    t_d, k_mesh = _diaphragm_period(arch, seismic_pressure())
    alpha = kd / kw if kw else float("inf")
    hinges = hinge_lengths(arch.n_storey)
    return {
        "name": arch.name,
        "L_m": arch.length,
        "B_m": arch.depth,
        "L_over_B": arch.aspect,
        "n_storey": arch.n_storey,
        "walls": arch.walls,
        "m_floor_t": floor_seismic_tonne(arch),
        "K_d_N_per_m": kd,
        "K_w_N_per_m": kw,
        "alpha": alpha,
        "T_w_s": t_w,
        "T_d_s": t_d,
        "omega_d_over_omega_w": t_w / t_d,
        "K_mesh_over_formula": k_mesh,
        "flexure_share": parts["flexure_share"],
        "shear_share": parts["shear_share"],
        "K_d_formula_over_call": parts["K_d_N_per_m"] / kd,
        "Lp_column_m": hinges["Lp_column_m"],
        "Lp_wall_m": hinges["Lp_wall_code_m"],
    }


def _frame_k(arch: Archetype) -> float:
    """Fixed-free stiffness of every bare-frame column, N/m. Beam springs are extra, so this is a lower bound and alpha stays high."""
    n_col = (arch.n_bay + 1) * (WIDTH_BAYS + 1)
    inertia = n_col * COL_B * COL_H ** 3 / 12.0
    # Same unit step as k_wall_group: EC gives kN/m, the audit ratio uses N/m.
    return 1000.0 * 3.0 * EC * inertia / arch.height ** 3


def _diaphragm_period(arch: Archetype, pressure: float) -> tuple[float, float]:
    factor = diaphragm_discretization_factor(arch.n_bay)
    ops.wipe()
    ei, ga, kd = _dia_properties(arch, "s8r_uncracked")
    ei *= factor
    ga *= factor
    ops.model("basic", "-ndm", 3, "-ndf", 6)
    xs = [0.0]
    x = 0.0
    for _i in range(arch.n_bay):
        x_mid = x + 0.5 * BAY
        x = x + BAY
        xs.append(x_mid)
        xs.append(x)
    for i, xv in enumerate(xs):
        ops.node(i + 1, xv, 0.0, 0.0)
        if i == 0 or i == len(xs) - 1:
            ops.fix(i + 1, 1, 1, 1, 1, 1, 1)
        else:
            ops.fix(i + 1, 1, 0, 1, 1, 1, 0)
            # i odd is mid-bay, i even is an interior frame line.
            # Same split as the building: half of each bay on the frame line and
            # half on the mid-bay node. One floor. Ends are fixed, so their
            # quarter-bay is not a free mass. Interior lines also carry the
            # column and beam mass of that storey.
            line = i // 2
            area = 0.5 * BAY * arch.depth
            mass = area * pressure / G_GRAV
            if i % 2 == 0:
                mass += _member_weight(arch, line, 1) / G_GRAV
            ops.mass(i + 1, 0.0, mass, 0.0, 0.0, 0.0, mass * (0.5 * BAY) ** 2 / 12.0)
    e_mod = EC
    g_mod = EC / (2.0 * (1.0 + NU))
    ops.geomTransf("Linear", 1, 0.0, 0.0, 1.0)
    for i in range(len(xs) - 1):
        ops.element(
            "elasticTimoshenkoBeam", i + 1, i + 1, i + 2,
            e_mod, g_mod, 1.0e-3, 1.0, ei / e_mod, ei / e_mod, ga / g_mod, ga / g_mod, 1,
        )
    ops.system("FullGeneral")
    ops.numberer("RCM")
    ops.constraints("Transformation")
    lam = ops.eigen(1)[0]
    t_d = 2.0 * math.pi / math.sqrt(lam)
    # Static check of K on this same mesh is already inside the factor.
    ops.wipe()
    return t_d, factor


def two_dof_check(length: float = 36.0, depth: float = 18.0, height: float = 3.3) -> dict:
    """Analytical 2DOF frequencies against an elastic OpenSees storey.

    Both walls move together in the symmetric subspace. The diaphragm is two
    springs of stiffness K_d/2 from the walls to the mid-span mass.
    """
    kd = kd_variant(length, depth, "s8r_uncracked")
    # k_wall_group is both ends, in N/m. One end is half. OpenSees springs are kN/m.
    kw_end = k_wall_group(height) / 2.0
    area = length * depth
    mass_total = area * seismic_pressure() / G_GRAV
    m_d = 0.5 * mass_total
    m_w = 0.25 * mass_total
    k_link = kd / 2.0 / 1000.0
    kw_kn = kw_end / 1000.0
    # Symmetric 2DOF: coordinate u_w (both walls) and u_d.
    # Mass diag(2*m_w, m_d). Stiffness
    # [2*kw + 2*kl, -2*kl; -2*kl, 2*kl] but kw here is one end, and there are two ends,
    # so wall term is 2*kw_end. Link term: two links each kl = K_d/2, so 2*kl = K_d.
    mmat = np.array([[2.0 * m_w, 0.0], [0.0, m_d]])
    kmat = np.array([
        [2.0 * kw_kn + 2.0 * k_link, -2.0 * k_link],
        [-2.0 * k_link, 2.0 * k_link],
    ])
    eig = np.linalg.eigvals(np.linalg.solve(mmat, kmat))
    eig = np.sort(np.real(eig))
    t_exact = [2.0 * math.pi / math.sqrt(v) for v in eig if v > 0]

    ops.wipe()
    ops.model("basic", "-ndm", 2, "-ndf", 3)
    ops.node(1, 0.0, 0.0)
    ops.node(2, 0.0, height)
    ops.node(3, length, 0.0)
    ops.node(4, length, height)
    ops.node(5, length / 2.0, height)
    ops.fix(1, 1, 1, 1)
    ops.fix(3, 1, 1, 1)
    # Cantilever: lateral X and rotation free, vertical fixed. Mid mass: lateral only.
    ops.fix(2, 0, 1, 0)
    ops.fix(4, 0, 1, 0)
    ops.fix(5, 0, 1, 1)
    ops.mass(2, m_w, 1.0e-9, 1.0e-9)
    ops.mass(4, m_w, 1.0e-9, 1.0e-9)
    ops.mass(5, m_d, 1.0e-9, 1.0e-9)
    inertia, area_s = wall_cantilever_k()
    # Two walls per end: double I and Av by two elements.
    g_mod = EC / (2.0 * (1.0 + NU))
    ops.geomTransf("Linear", 1)
    for end, (n1, n2) in enumerate(((1, 2), (3, 4))):
        for copy in range(WALLS_PER_END):
            ops.element(
                "elasticTimoshenkoBeam", 10 + end * 2 + copy, n1, n2,
                EC, g_mod, WALL_TW * WALL_LW, inertia, area_s, 1,
            )
    ops.uniaxialMaterial("Elastic", 1, k_link)
    ops.element("twoNodeLink", 30, 2, 5, "-mat", 1, "-dir", 1)
    ops.element("twoNodeLink", 31, 4, 5, "-mat", 1, "-dir", 1)
    ops.system("FullGeneral")
    ops.numberer("Plain")
    ops.constraints("Plain")
    values = ops.eigen(2)
    ops.wipe()
    t_ops = sorted((2.0 * math.pi / math.sqrt(v) for v in values), reverse=True)
    rel = max(abs(a - b) / a for a, b in zip(t_exact, t_ops))
    return {
        "T_exact_s": t_exact,
        "T_opensees_s": t_ops,
        "rel": rel,
        "K_d_N_per_m": kd,
        "K_end_N_per_m": kw_end,
    }


def prepare_case(name: str, variant: str) -> tuple[Built, list[float]]:
    arch = archetype_by_name(name)
    scale = 1.0 if variant == "rigid" else diaphragm_discretization_factor(arch.n_bay)
    model = build(arch, variant, scale)
    gravity()
    return model, periods(3)


def worker(payload: dict) -> dict:
    """One NLTHA. Safe to call inside a process pool: OpenSees state starts clean."""
    for _key in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
        os.environ[_key] = "1"
    model, modes = prepare_case(payload["name"], payload["variant"])
    # gravity() already ran and loadConst reset the clock. Eigen too, via prepare.
    # periods() wipes the analysis but not the model. Rebuild the transient on `model`.
    del modes
    result = run_nltha(model, payload["accel_g"], payload["dt"])
    result["name"] = payload["name"]
    result["variant"] = payload["variant"]
    result["alpha"] = payload.get("alpha")
    ops.wipe()
    return result
