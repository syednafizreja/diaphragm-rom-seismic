"""Continuum and reduced-order diaphragm stiffness from the recorded prints.

Reads the CalculiX S8R and reduced-order tables already on disk. Does not call
CalculiX. K_d = q L / d, with d the mid-span deflection in the print.
alpha = K_d / K_f uses the printed ground-storey K_f in alpha_star.txt.
"""
from __future__ import annotations

import csv
import re
from pathlib import Path

from partA_mechanics.reduced import K_SHEAR, kd_timoshenko

ROOT = Path(__file__).resolve().parents[1]
VAL = ROOT / "partE_validation" / "out"
GEN = ROOT / "partB_generator" / "out"
OUT = ROOT / "results" / "diaphragm_stiffness_audit.csv"

# Floor concrete of the recorded cells. The prints state E = 3.3e+10 Pa and nu = 0.2.
# T = 0.06 m is the equal-volume flat plate in vault_rib.txt.
E_FLOOR = 33e9
NU = 0.2
T_PLATE = 0.06
G_FLOOR = E_FLOOR / (2.0 * (1.0 + NU))
FLOOR_DEPTH = 21.0
ANCHOR_BAYS = (6.0, 6.6, 6.6, 6.6, 6.6, 6.0)
# Smooth rise 0.60 m cell used for the frame springs. Ratios from vault_rib.txt.
SHELL_ET = 0.40763
SHELL_GT = 0.46892
Q_PATCH = 1.0e4
PATCH = 3.0

PERCENT = re.compile(r"([+-]\d+\.\d+)\s*%")
FLOATS = re.compile(r"[+-]?(?:\d+\.\d+|\d+\.\d*e[+-]\d+)", re.IGNORECASE)
KF_LINE = re.compile(r"K_f ground storey h=4\.55 m, beam I factor 2\.0:\s*(\S+)\s*N/m")
CELL = re.compile(
    r"^(smooth rise 0|cross rise 0|smooth 0\.30|cross 0\.30|smooth 0\.60|cross 0\.60)\s+"
    r"(\d+\.\d+)\s+(\d+\.\d+)\s+(\d+\.\d+)\s+(\d+\.\d+)\s+(\d+\.\d+)\s+(\d+\.\d+)"
)
ET_GT = re.compile(r"Et/\(E T\)\s+([0-9.]+)\s+Gt/\(G T\)\s+([0-9.]+)")


def _kf() -> float:
    text = (VAL / "alpha_star.txt").read_text(encoding="utf-8")
    match = KF_LINE.search(text)
    if not match:
        raise RuntimeError("alpha_star.txt has no ground-storey K_f")
    return float(match.group(1))


def _kd(q: float, length: float, deflection_mm: float) -> float:
    d = float(deflection_mm) * 1.0e-3
    if d <= 0:
        raise RuntimeError("deflection must be positive")
    return q * length / d


def _blank(**extra) -> dict:
    row = {
        "record": "",
        "source": "",
        "case": "",
        "L_m": "",
        "D_m": "",
        "q_N_per_m": "",
        "Et_over_ET": "",
        "Gt_over_GT": "",
        "d_continuum_mm": "",
        "d_rom_mm": "",
        "error_pct_printed": "",
        "within_5pct": "",
        "K_d_continuum_N_per_m": "",
        "K_d_rom_N_per_m": "",
        "K_f_N_per_m": "",
        "alpha_continuum": "",
        "alpha_rom": "",
        "notes": "",
        "ref_model": "",
        "test_model": "",
        "u_ref_mm": "",
        "u_test_mm": "",
        "deflection_diff_pct": "",
        "stiffness_ratio_Ktest_over_Kref": "",
    }
    row.update(extra)
    return row


def _comparison(ref_model: str, test_model: str, u_ref: str, u_test: str) -> dict:
    """(u_test - u_ref) / u_ref, and K_test / K_ref = u_ref / u_test."""
    if u_ref == "" or u_test == "":
        return {
            "ref_model": ref_model,
            "test_model": test_model,
            "u_ref_mm": "",
            "u_test_mm": "",
            "deflection_diff_pct": "",
            "stiffness_ratio_Ktest_over_Kref": "",
        }
    ref = float(u_ref)
    test = float(u_test)
    diff = 100.0 * (test / ref - 1.0)
    ratio = ref / test
    return {
        "ref_model": ref_model,
        "test_model": test_model,
        "u_ref_mm": u_ref,
        "u_test_mm": u_test,
        "deflection_diff_pct": f"{diff:+.2f}",
        "stiffness_ratio_Ktest_over_Kref": f"{ratio:.8f}",
    }


def _stiffness_row(
    source, case, length, depth, q, et, gt, d_fe, d_rom, err, kf, notes, record,
    ref_model="S8R continuum", test_model="Timoshenko beam", u_ref=None, u_test=None,
):
    k_fe = _kd(q, length, d_fe) if d_fe != "" else ""
    k_rom = _kd(q, length, d_rom) if d_rom != "" else ""
    err_f = float(err)
    if u_ref is None:
        u_ref = d_fe
    if u_test is None:
        u_test = d_rom
    row = _blank(
        record=record,
        source=source,
        case=case,
        L_m=f"{length:.4g}",
        D_m=f"{depth:.4g}",
        q_N_per_m=f"{q:.6g}",
        Et_over_ET=et,
        Gt_over_GT=gt,
        d_continuum_mm=d_fe,
        d_rom_mm=d_rom,
        error_pct_printed=err,
        within_5pct="yes" if abs(err_f) <= 5.0 else "no",
        K_d_continuum_N_per_m=f"{k_fe:.8e}" if k_fe != "" else "",
        K_d_rom_N_per_m=f"{k_rom:.8e}" if k_rom != "" else "",
        K_f_N_per_m=f"{kf:.8e}",
        alpha_continuum=f"{k_fe / kf:.6g}" if k_fe != "" else "",
        alpha_rom=f"{k_rom / kf:.6g}" if k_rom != "" else "",
        notes=notes,
    )
    row.update(_comparison(ref_model, test_model, str(u_ref), str(u_test)))
    return row


def _beam_rows(path: Path, record: str, kf: float) -> list[dict]:
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        match = PERCENT.search(line)
        if not match:
            continue
        nums = re.findall(r"\d+\.\d+", line[: match.start()])
        if len(nums) < 4:
            continue
        et, gt, fe, timo = nums[-4:]
        prefix = line[: match.start()]
        for _ in range(4):
            prefix = re.sub(r"[+-]?\d+\.\d+\s*$", "", prefix).rstrip()
        name = re.sub(r"\s+", " ", prefix).strip()
        # Drop a trailing thickness / mesh token run so the case name stays readable.
        if record == "wlock":
            risen = "0.60" in name
            ref_model = "Timoshenko beam"
            test_model = "w-locked S8R" if risen else "w-locked flat plate"
            u_ref, u_test = timo, fe
            note = "3 m square bay, q = 1e4 N/m, K_d = q L / d"
            if risen:
                note += (
                    "; reference is the Timoshenko beam, not free S8R. "
                    "u_Timoshenko = 0.01743 mm, u_wlock = 0.00841 mm, "
                    "printed (u_wlock - u_Timoshenko) / u_Timoshenko = -51.75%, "
                    "K_wlock / K_Timoshenko = 2.0725"
                )
        else:
            ref_model = "S8R continuum"
            test_model = "Timoshenko beam"
            u_ref, u_test = fe, timo
            note = "3 m square bay, q = 1e4 N/m, K_d = q L / d"
        rows.append(
            _stiffness_row(
                path.name,
                name,
                PATCH,
                PATCH,
                Q_PATCH,
                et,
                gt,
                fe,
                timo,
                match.group(1),
                kf,
                note,
                record,
                ref_model=ref_model,
                test_model=test_model,
                u_ref=u_ref,
                u_test=u_test,
            )
        )
    if not rows:
        raise RuntimeError(f"no deflection rows in {path.name}")
    return rows


def _rung2(kf: float) -> list[dict]:
    rows = []
    text = (VAL / "rung2_deep_beam.txt").read_text(encoding="utf-8")
    for line in text.splitlines():
        match = re.search(
            r"L/D\s+(\d+)\s+FE\s+(\d+\.\d+)\s+mm.*Timoshenko\s+(\d+\.\d+)\s+\(\s*([+-]?\d+\.\d+)\s*%\)",
            line,
        )
        if not match:
            continue
        ratio = float(match.group(1))
        fe, timo, err = match.group(2), match.group(3), match.group(4)
        depth = 6.0
        length = ratio * depth
        rows.append(
            _stiffness_row(
                "rung2_deep_beam.txt",
                f"flat L/D {match.group(1)}",
                length,
                depth,
                Q_PATCH,
                "1.00000",
                "1.00000",
                fe,
                timo,
                f"{float(err):+.2f}",
                kf,
                "passing flat deep beam, D = 6 m, t = 0.06 m",
                "rung2",
            )
        )
    if len(rows) != 5:
        raise RuntimeError(f"expected 5 rung-2 rows, got {len(rows)}")
    return rows


def _xstrut(kf: float) -> list[dict]:
    text = (VAL / "xstrut_check.txt").read_text(encoding="utf-8")
    shell = re.search(r"shell mid-span\s+(\d+\.\d+)\s+mm,\s+Timoshenko\s+(\d+\.\d+)\s+mm", text)
    if not shell:
        raise RuntimeError("xstrut_check.txt has no shell mid-span")
    rows = [
        _stiffness_row(
            "xstrut_check.txt",
            "flat shell vs Timoshenko",
            12.0,
            6.0,
            Q_PATCH,
            "1",
            "1",
            shell.group(1),
            shell.group(2),
            f"{100.0 * (float(shell.group(1)) / float(shell.group(2)) - 1.0):+.2f}",
            kf,
            "L = 12 m, D = 6 m; printed error is shell against Timoshenko, not the X-strut panel",
            "xstrut",
            ref_model="free S8R shell",
            test_model="Timoshenko beam",
            u_ref=shell.group(1),
            u_test=shell.group(2),
        )
    ]
    for line in text.splitlines():
        match = re.search(
            r"^\s*(1\.00|0\.50)\s+\S+\s+\S+\s+\S+\s+\S+\s+(\d+\.\d+)\s+([+-]\d+\.\d+)\s*%",
            line,
        )
        if not match:
            continue
        panel, dx, err = match.group(1), match.group(2), match.group(3)
        rows.append(
            _stiffness_row(
                "xstrut_check.txt",
                f"X-strut panel {panel} m",
                12.0,
                6.0,
                Q_PATCH,
                "1",
                "1",
                shell.group(1),
                dx,
                err,
                kf,
                (
                    "ROM deflection is the X-strut grid; continuum deflection is the shell mid-span. "
                    "K_xstrut/K_S8R = u_S8R/u_xstrut. The 0.50 m panel is the building factor 0.88699471. "
                    "A deflection error of +12.74% is not a stiffness factor of 1.1274."
                ),
                "xstrut",
                ref_model="free S8R shell",
                test_model=f"X-strut panel {panel} m",
                u_ref=shell.group(1),
                u_test=dx,
            )
        )
    if len(rows) != 3:
        raise RuntimeError(f"expected 3 X-strut rows, got {len(rows)}")
    return rows


def _alpha_cells(kf: float) -> list[dict]:
    rows = []
    for line in (VAL / "alpha_star.txt").read_text(encoding="utf-8").splitlines():
        match = CELL.match(line.strip())
        if not match:
            continue
        label, et, gt, alpha, excess, alpha_c, excess_c = match.groups()
        Et = float(et) * E_FLOOR * T_PLATE
        Gt = float(gt) * G_FLOOR * T_PLATE
        length = max(ANCHOR_BAYS)
        k_rom = kd_timoshenko(length, FLOOR_DEPTH, Et, Gt, K_SHEAR)
        rows.append(
            _blank(
                record="alpha_star_cell",
                source="alpha_star.txt",
                case=label,
                L_m=f"{length:.4g}",
                D_m=f"{FLOOR_DEPTH:.4g}",
                q_N_per_m="1",
                Et_over_ET=et,
                Gt_over_GT=gt,
                K_d_rom_N_per_m=f"{k_rom:.8e}",
                K_f_N_per_m=f"{kf:.8e}",
                alpha_rom=f"{k_rom / kf:.6g}",
                notes=(
                    f"printed alpha {alpha}, excess {excess}, "
                    f"cracked alpha {alpha_c}, cracked excess {excess_c}"
                ),
            )
        )
    if len(rows) != 6:
        raise RuntimeError(f"expected 6 alpha cells, got {len(rows)}")
    return rows


def shell_ratios() -> tuple[float, float, float]:
    """Et/ET, Gt/GT, and d_rom/d_fe for the 21x21 smooth rise 0.60 m shell."""
    smooth = None
    for row in _beam_rows(VAL / "rung4_cross.txt", "rung4", _kf()):
        if row["case"].startswith("smooth") and row["Et_over_ET"] == f"{SHELL_ET:.5f}":
            smooth = row
    if smooth is None:
        for row in _beam_rows(VAL / "rung4_cross.txt", "rung4", _kf()):
            if "smooth" in row["case"]:
                smooth = row
                break
    if smooth is None:
        raise RuntimeError("rung4_cross.txt has no smooth shell row")
    ratio = float(smooth["d_rom_mm"]) / float(smooth["d_continuum_mm"])
    return float(smooth["Et_over_ET"]), float(smooth["Gt_over_GT"]), ratio


def coupling_kd(case: str, length: float) -> float:
    """In-plane stiffness K_d of one bay, in N/m. Rigid returns infinity.

    naive_rom is the uncorrected Timoshenko K_d of the smooth rise 0.60 m cell.
    continuum_s8r multiplies that K_d by the recorded d_Timoshenko / d_S8R.
    cracked_ec8 is half the S8R value, the 4.3.1(7) half used in alpha_star.py.
    Author to confirm that the 3 m error ratio stands in for the anchor bay.
    """
    if case == "rigid":
        return float("inf")
    et_r, gt_r, corr = shell_ratios()
    Et = et_r * E_FLOOR * T_PLATE
    Gt = gt_r * G_FLOOR * T_PLATE
    k_rom = kd_timoshenko(length, FLOOR_DEPTH, Et, Gt, K_SHEAR)
    k_s8r = k_rom * corr
    if case == "naive_rom":
        return k_rom
    if case == "continuum_s8r":
        return k_s8r
    if case == "cracked_ec8":
        return 0.5 * k_s8r
    raise KeyError(case)


def _coupling_rows(kf: float) -> list[dict]:
    et_r, gt_r, corr = shell_ratios()
    notes = {
        "rigid": "equalDOF across frame lines; K_d is unbounded",
        "naive_rom": (
            "uncorrected Timoshenko K_d of the smooth rise 0.60 m cell; "
            "X-strut panel errors stay on the xstrut rows"
        ),
        "continuum_s8r": (
            f"Timoshenko K_d times recorded d_rom/d_S8R = {corr:.6g} "
            "from rung4_cross.txt smooth"
        ),
        "cracked_ec8": "0.5 * K_d of continuum_s8r; EN 1998-1 4.3.1(7) half, author to confirm",
    }
    rows = []
    for case in ("rigid", "naive_rom", "continuum_s8r", "cracked_ec8"):
        for length in (6.0, 6.6):
            if case == "rigid":
                k = ""
                alpha = ""
            else:
                k_val = coupling_kd(case, length)
                k = f"{k_val:.8e}"
                alpha = f"{k_val / kf:.6g}"
            rows.append(
                _blank(
                    record="coupling",
                    source="rung4_cross.txt+alpha_star.txt",
                    case=case,
                    L_m=f"{length:.1f}",
                    D_m=f"{FLOOR_DEPTH:.1f}",
                    Et_over_ET=f"{et_r:.5f}",
                    Gt_over_GT=f"{gt_r:.5f}",
                    K_d_continuum_N_per_m=k if case != "naive_rom" else "",
                    K_d_rom_N_per_m=k if case == "naive_rom" else "",
                    K_f_N_per_m=f"{kf:.8e}",
                    alpha_continuum=alpha if case != "naive_rom" else "",
                    alpha_rom=alpha if case == "naive_rom" else "",
                    notes=notes[case],
                )
            )
    return rows


def _partb_rows(kf: float, rung4: list[dict]) -> list[dict]:
    rows = []
    for path in sorted(GEN.glob("*.txt")):
        text = path.read_text(encoding="utf-8")
        found = ET_GT.findall(text)
        if path.name == "reproduce_bay.txt":
            for line in text.splitlines():
                parts = line.split()
                if len(parts) == 5 and parts[0] in ("smooth", "cross"):
                    found.append((parts[1], parts[3]))
        for et, gt in found:
            match = None
            for item in rung4:
                if item["Et_over_ET"] == et and item["Gt_over_GT"] == gt:
                    match = item
                    break
            note = "membrane ratios printed by the generator"
            d_fe = d_rom = err = ""
            k_fe = ""
            if match is not None:
                d_fe = match["d_continuum_mm"]
                d_rom = match["d_rom_mm"]
                err = match["error_pct_printed"]
                k_fe = match["K_d_continuum_N_per_m"]
                note += f"; continuum deflection taken from {match['source']} {match['case']}"
            Et = float(et) * E_FLOOR * T_PLATE
            Gt = float(gt) * G_FLOOR * T_PLATE
            k_rom = kd_timoshenko(PATCH, PATCH, Et, Gt, K_SHEAR)
            rows.append(
                _blank(
                    record="partB_membrane",
                    source=path.name,
                    case=f"Et {et} Gt {gt}",
                    L_m="3",
                    D_m="3",
                    q_N_per_m=f"{Q_PATCH:.6g}",
                    Et_over_ET=et,
                    Gt_over_GT=gt,
                    d_continuum_mm=d_fe,
                    d_rom_mm=d_rom,
                    error_pct_printed=err,
                    within_5pct="" if err == "" else ("yes" if abs(float(err)) <= 5.0 else "no"),
                    K_d_continuum_N_per_m=k_fe,
                    K_d_rom_N_per_m=f"{k_rom:.8e}",
                    K_f_N_per_m=f"{kf:.8e}",
                    alpha_rom=f"{k_rom / kf:.6g}",
                    notes=note,
                )
            )
    return rows


def build_rows() -> list[dict]:
    kf = _kf()
    rung4 = []
    rung4 += _beam_rows(VAL / "rung4_storey.txt", "rung4", kf)
    rung4 += _beam_rows(VAL / "rung4_cross.txt", "rung4", kf)
    rung4 += _beam_rows(VAL / "rung4_layouts.txt", "rung4", kf)
    if len(rung4) != 11:
        raise RuntimeError(f"expected 11 rung-4 rows, got {len(rung4)}")
    wlock = _beam_rows(VAL / "rung4_wlock.txt", "wlock", kf)
    for row in rung4:
        if row["d_continuum_mm"] == "0.02018" and row["d_rom_mm"] == "0.01743":
            row.update(_comparison("free S8R continuum", "Timoshenko beam", "0.02018", "0.01743"))
            row["notes"] += (
                "; free S8R continuum u = 0.02018 mm, Timoshenko beam u = 0.01743 mm. "
                "Printed error +15.80% is (u_S8R - u_Timoshenko) / u_Timoshenko."
            )
    locked = next(row for row in wlock if row["test_model"] == "w-locked S8R")
    free_vs_lock = _blank(
        record="wlock",
        source="rung4_storey.txt+rung4_wlock.txt",
        case="w-locked S8R against free S8R",
        L_m="3",
        D_m="3",
        q_N_per_m=f"{Q_PATCH:.6g}",
        d_continuum_mm="0.02018",
        d_rom_mm=locked["u_test_mm"],
        within_5pct="no",
        notes=(
            "Same 0.60 m rise, t = 54.9 mm, 3 m shell. "
            "Free S8R continuum u = 0.02018 mm from rung4_storey.txt. "
            "w-locked S8R u = 0.00841 mm from rung4_wlock.txt. "
            "Deflection difference (u_wlock - u_free) / u_free = -58.33%. "
            "K_wlock/K_S8R = 0.02018/0.00841 = 2.39952438. "
            "This is the building factor. "
            "The printed -51.75% is u_wlock against the Timoshenko beam 0.01743 mm, "
            "and K_wlock/K_Timoshenko = 2.0725. That printed row stays beside this one."
        ),
    )
    free_vs_lock.update(_comparison(
        "free S8R continuum", "w-locked S8R", "0.02018", locked["u_test_mm"],
    ))
    rows = []
    rows.extend(rung4)
    rows.extend(wlock)
    rows.append(free_vs_lock)
    rows.extend(_xstrut(kf))
    rows.extend(_rung2(kf))
    rows.extend(_alpha_cells(kf))
    rows.extend(_coupling_rows(kf))
    rows.extend(_partb_rows(kf, rung4))
    outside = [row for row in rung4 if row["within_5pct"] == "no"]
    rows.append(
        _blank(
            record="summary",
            source="rung4_storey.txt+rung4_cross.txt+rung4_layouts.txt",
            case="rung4_tally",
            notes=(
                f"{len(outside)} of {len(rung4)} rung-4 rows are outside 5%. "
                "The flat 12x12 row and the rise 0.30 m cross are inside. "
                "The w-lock rise is a separate row at the printed -51.75%. "
                "The X-strut panels are separate rows at the printed +9.83% and +12.74%. "
                "Building stiffness ratios are K_xstrut/K_S8R = 0.88699471 and "
                "K_wlock/K_S8R = 2.39952438. "
                "Free S8R on the rise 0.60 m shell is 0.02018 mm, w-locked S8R is 0.00841 mm, "
                "and the Timoshenko beam is 0.01743 mm. "
                "K_wlock/K_Timoshenko = 2.0725."
            ),
        )
    )
    # The printed cell alpha is two decimals. The recomputed Timoshenko alpha has to meet it.
    for row in rows:
        if row["record"] != "alpha_star_cell":
            continue
        printed = float(row["notes"].split()[2].rstrip(","))
        got = float(row["alpha_rom"])
        if abs(got - printed) > 0.02:
            raise RuntimeError(f"{row['case']} alpha {got:.4f} disagrees with printed {printed}")
    return rows


def write_audit(path: Path | None = None) -> Path:
    path = OUT if path is None else path
    rows = build_rows()
    path.parent.mkdir(parents=True, exist_ok=True)
    fields = list(rows[0])
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    return path


def main() -> None:
    path = write_audit()
    rows = list(csv.DictReader(path.open(encoding="utf-8")))
    summary = next(row["notes"] for row in rows if row["record"] == "summary")
    print(summary)
    print(path)


if __name__ == "__main__":
    main()
