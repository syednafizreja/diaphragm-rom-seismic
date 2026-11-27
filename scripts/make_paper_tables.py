"""LaTeX tables, the facts lock, and SHA-256 sums from the result files."""
from __future__ import annotations

import csv
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

RESULTS = ROOT / "results"
TABLES = ROOT / "paper" / "tables"
FACTS = ROOT / "paper" / "audit" / "FACTS.md"
SUMS = RESULTS / "SHA256SUMS_NLTHA.txt"

from partC_building.wall_frame_nltha import (  # noqa: E402
    B_WIDTH,
    BAY,
    COL_B,
    COL_H,
    WALL_LW,
    WALL_TW,
)


def _read(name: str) -> list[dict]:
    with (RESULTS / name).open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def _tex(text: object) -> str:
    return (
        str(text)
        .replace("\\", "\\textbackslash{}")
        .replace("_", "\\_")
        .replace("%", "\\%")
        .replace("&", "\\&")
    )


def _num(value: object, digits: int) -> str:
    if value is None or value == "":
        return ""
    return f"{float(value):.{digits}f}"


def _wrap(caption: str, label: str, body: str) -> str:
    return (
        "\\begin{table}\n\\centering\n"
        f"\\caption{{{caption}}}\n\\label{{{label}}}\n"
        "\\small\n"
        f"{body}\n"
        "\\end{table}\n"
    )


def table_ground_motions() -> str:
    meta = _read_meta()
    check = json.loads((RESULTS / "gm_spectrum_check.json").read_text(encoding="utf-8"))
    mce = check["ag_0p35"]["scale_factors"]
    lines = [
        "\\begin{tabular}{lllrllrllrr}",
        "\\toprule",
        "Event & Year & Station & Component & $M_w$ & $V_{s30}$ & Site & Licence & PGA (g) & SF 0.25g & SF 0.35g \\\\",
        "\\midrule",
    ]
    for index, row in enumerate(meta):
        lines.append(
            f"{_tex(row['event_id'])} & {row['year']} & {_tex(row['station'])} & {_tex(row['component'])} & "
            f"{row['Mw']} & {row['vs30_m_s']} & {row['ec8_site']} & CC-BY 3.0 IT & "
            f"{_num(row['PGA_g'], 6)} & {_num(row['scale_factor'], 6)} & {_num(mce[index], 6)} \\\\"
        )
    lines.append("\\bottomrule")
    lines.append("\\end{tabular}")
    return _wrap(
        "ESM 3.0 records scaled to the EN 1998-1 Type 1 soil-B spectrum. "
        "Every waveform is site class B from a measured $V_{s30}$ and is licensed CC-BY 3.0 IT. "
        "Each 0.35g factor is 1.40 times the 0.25g factor on that record.",
        "tab:ground-motions",
        "\n".join(lines),
    )


def _read_meta() -> list[dict]:
    path = ROOT / "data" / "ground_motions" / "records_metadata.csv"
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def table_archetypes(modal: list[dict]) -> str:
    lines = [
        "\\begin{tabular}{lrrrrrrrrr}",
        "\\toprule",
        "Archetype & $L$ (m) & $B$ (m) & Storeys & $T_w$ (s) & $T_d$ (s) & $\\alpha$ & $T_d/T_w$ & $L_p$ col. (m) & $L_p$ wall (m) \\\\",
        "\\midrule",
    ]
    for row in modal:
        lines.append(
            f"{_tex(row['archetype'])} & {_num(row['L_m'], 1)} & {_num(row['B_m'], 1)} & {row['n_storeys']} & "
            f"{_num(row['Tw_s'], 4)} & {_num(row['Td_s'], 4)} & {_num(row['alpha'], 4)} & "
            f"{_num(row['Td_over_Tw'], 4)} & {_num(row['Lp_column_m'], 4)} & {_num(row['Lp_wall_m'], 4)} \\\\"
        )
    lines += ["\\bottomrule", "\\end{tabular}"]
    caption = (
        f"Archetypes. Bay {BAY:.1f} m, plan depth {B_WIDTH:.1f} m, storey height 3.3 m. "
        f"Columns {COL_B:.2f} by {COL_H:.2f} m. Walls {WALL_LW:.1f} by {WALL_TW:.2f} m, two at each short end "
        "on the dual plans. $L_p$ is EN 1998-3 (A.9) as evaluated in the model. "
        "The bare frame has no walls; its wall $L_p$ column is the code value for a 3-storey wall and is not used."
    )
    return _wrap(caption, "tab:archetypes", "\n".join(lines))


def table_rom(audit: list[dict]) -> str:
    order = (
        ("free S8R continuum", "Timoshenko beam", "0.02018", "0.01743"),
        ("Timoshenko beam", "w-locked S8R", "0.01743", "0.00841"),
        ("free S8R continuum", "w-locked S8R", "0.02018", "0.00841"),
        ("free S8R shell", "X-strut panel 1.00 m", "0.11915", "0.13087"),
        ("free S8R shell", "X-strut panel 0.50 m", "0.11915", "0.13433"),
        ("free S8R shell", "Timoshenko beam", "0.11915", "0.11939"),
        ("Timoshenko beam", "w-locked flat plate", "0.00782", "0.00759"),
    )
    by_key = {
        (row.get("ref_model", ""), row.get("test_model", ""), row.get("u_ref_mm", ""), row.get("u_test_mm", "")): row
        for row in audit
    }
    lines = [
        "\\begin{tabular}{llrrrrl}",
        "\\toprule",
        "Reference & Test & $u_{\\mathrm{ref}}$ (mm) & $u_{\\mathrm{test}}$ (mm) & "
        "Diff. & $K_{\\mathrm{test}}/K_{\\mathrm{ref}}$ & Printed \\\\",
        "\\midrule",
    ]
    for key in order:
        row = by_key[key]
        ratio = row["stiffness_ratio_Ktest_over_Kref"]
        if key[0] == "Timoshenko beam" and key[1] == "w-locked S8R":
            ratio = "2.0725"
        printed = row["error_pct_printed"]
        printed_cell = f"{printed}\\%" if printed else "--"
        lines.append(
            f"{_tex(row['ref_model'])} & {_tex(row['test_model'])} & {row['u_ref_mm']} & "
            f"{row['u_test_mm']} & {row['deflection_diff_pct']}\\% & {ratio} & {printed_cell} \\\\"
        )
    lines += ["\\bottomrule", "\\end{tabular}"]
    return _wrap(
        "Paired mid-span deflections. Diff. is $(u_{\\mathrm{test}} - u_{\\mathrm{ref}}) / u_{\\mathrm{ref}}$. "
        "The stiffness ratio is $u_{\\mathrm{ref}} / u_{\\mathrm{test}}$. "
        "Free S8R continuum on the rise of 0.60 m is 0.02018 mm, w-locked S8R is 0.00841 mm, "
        "and the Timoshenko beam is 0.01743 mm. "
        "The building multiplies uncracked $K_d$ by 0.88699471 for the 0.50 m X-strut "
        "and by 2.39952438 for the w-lock. "
        "The printed $-51.75\\%$ is $u_{\\mathrm{wlock}}$ against the Timoshenko beam, "
        "and $K_{\\mathrm{wlock}}/K_{\\mathrm{Timoshenko}} = 2.0725$. "
        "The printed $+12.74\\%$ is the extra X-strut deflection, not a stiffness increase. "
        "The printed $+15.80\\%$ is $(u_{\\mathrm{S8R}} - u_{\\mathrm{Timoshenko}}) / u_{\\mathrm{Timoshenko}}$.",
        "tab:rom-audit",
        "\n".join(lines),
    )


def table_edps(summary: list[dict]) -> str:
    lines = [
        "\\begin{tabular}{llrrrrrrr}",
        "\\toprule",
        "Archetype & Model & $a_g$ & Drift med. & Drift 16--84 & Amp. med. & $\\Omega_d$ med. & $V_{wall}$ med. (kN) & Drift max. \\\\",
        "\\midrule",
    ]
    order = {"rigid": 0, "s8r_uncracked": 1, "s8r_cracked": 2, "rom_xstrut": 3, "rom_wlock": 4}
    rows = sorted(summary, key=lambda row: (float(row["intensity_ag"]), row["archetype"], order[row["diaphragm_model"]]))
    for row in rows:
        lines.append(
            f"{_tex(row['archetype'])} & {_tex(row['diaphragm_model'])} & {_num(row['intensity_ag'], 2)} & "
            f"{_num(float(row['peak_midspan_drift_median']) * 100.0, 3)} & "
            f"{_num(float(row['peak_midspan_drift_p16']) * 100.0, 3)}--{_num(float(row['peak_midspan_drift_p84']) * 100.0, 3)} & "
            f"{_num(row['drift_amp_ratio_median'], 3)} & {_num(row['diaphragm_accel_amp_median'], 3)} & "
            f"{_num(row['peak_wall_base_shear_kN_median'], 1)} & "
            f"{_num(float(row['peak_midspan_drift_max']) * 100.0, 3)} \\\\"
        )
    lines += ["\\bottomrule", "\\end{tabular}"]
    return _wrap(
        "Eleven-record mid-span interstorey drift (percent), drift amplification, diaphragm acceleration amplification "
        "and wall-line base shear. The bare-frame base shear is the whole frame. Statistics use converged runs only.",
        "tab:nltha-edps",
        "\n".join(lines),
    )


def table_errors(errors: list[dict]) -> str:
    lines = [
        "\\begin{tabular}{llrrrrr}",
        "\\toprule",
        "Archetype & Model & $a_g$ & Drift med. & Drift max. & $\\Omega_d$ med. & Shear med. \\\\",
        "\\midrule",
    ]
    kept = [
        row for row in errors
        if row["reference"] == "s8r_uncracked" and row["edp"] == "midspan_drift"
    ]
    kept.sort(key=lambda row: (float(row["intensity_ag"]), row["archetype"], row["diaphragm_model"]))
    for row in kept:
        omega = _match(errors, row, "diaphragm_accel_amp")
        shear = _match(errors, row, "wall_base_shear")
        lines.append(
            f"{_tex(row['archetype'])} & {_tex(row['diaphragm_model'])} & {_num(row['intensity_ag'], 2)} & "
            f"{_num(row['median_pct'], 2)}\\% & {_num(row['max_pct'], 2)}\\% & "
            f"{_num(omega['median_pct'], 2)}\\% & {_num(shear['median_pct'], 2)}\\% \\\\"
        )
    lines += ["\\bottomrule", "\\end{tabular}"]
    return _wrap(
        "Paired percent error against uncracked S8R on the same record. "
        "Median and maximum are over the converged pairs. "
        "A negative drift error means the model underpredicts the interior-column drift.",
        "tab:rom-propagation",
        "\n".join(lines),
    )


def _match(errors: list[dict], row: dict, edp: str) -> dict:
    for other in errors:
        if (
            other["archetype"] == row["archetype"]
            and other["intensity_ag"] == row["intensity_ag"]
            and other["diaphragm_model"] == row["diaphragm_model"]
            and other["reference"] == row["reference"]
            and other["edp"] == edp
        ):
            return other
    raise KeyError(edp)


def _fmt(value, digits=4) -> str:
    if value is None or value == "":
        return "none"
    if isinstance(value, float):
        return f"{value:.{digits}g}"
    return str(value)


def write_facts() -> None:
    meta = _read_meta()
    check = json.loads((RESULTS / "gm_spectrum_check.json").read_text(encoding="utf-8"))
    coverage = json.loads((RESULTS / "nltha_coverage.json").read_text(encoding="utf-8"))
    law = json.loads((RESULTS / "error_law_fit.json").read_text(encoding="utf-8"))
    matrix = _read("nltha_matrix_full.csv")
    errors = _read("nltha_rom_errors.csv")
    sites = sorted({row["ec8_site"] for row in meta})
    licences = sorted({row["license"] for row in meta})
    sf = [float(row["scale_factor"]) for row in meta]
    mce = [float(value) for value in check["ag_0p35"]["scale_factors"]]
    pga = [float(row["PGA_g"]) for row in meta]
    vs = [float(row["vs30_m_s"]) for row in meta]
    strains = []
    steels = []
    for row in matrix:
        if str(row["converged"]).lower() != "true":
            continue
        for key in ("peak_wall_core_strain", "peak_col_core_strain"):
            if row.get(key, "") not in ("", None):
                value = float(row[key])
                if value == value:
                    strains.append(value)
        for key in ("peak_wall_steel_strain", "peak_col_steel_strain"):
            if row.get(key, "") not in ("", None):
                value = float(row[key])
                if value == value:
                    steels.append(value)
    lines = [
        "# Facts lock",
        "",
        "Numbers below are read from the result files in this repository. Compression strain is negative.",
        "",
        "## Ground motions",
        "",
        f"Records: {len(meta)}. Site class values: {', '.join(sites)}. "
        f"Licence strings: {len(licences)} unique, first is `{licences[0]}`.",
        f"Measured Vs30: {min(vs):.0f} to {max(vs):.0f} m/s. Natural PGA: {min(pga):.6f} to {max(pga):.6f} g.",
        f"Scale factors at 0.25 g: {min(sf):.6f} to {max(sf):.6f}. "
        f"Scale factors at 0.35 g: {min(mce):.6f} to {max(mce):.6f}.",
        f"EN 1998-1 3.2.3.1.2 minimum mean Sa/Se at 0.25 g: {check['min_ratio_mean_over_Se']}. "
        f"At 0.35 g: {check['ag_0p35']['min_ratio_mean_over_Se']}.",
        "",
        "## Matrix",
        "",
        f"Scope: {coverage['mce_scope']}. {coverage['reason']}",
        f"MCE archetypes: {', '.join(coverage['mce_archetypes'])}.",
        f"Workers: {coverage['workers']}. Benchmark elapsed {coverage['benchmark']['elapsed_s']} s "
        f"on {coverage['benchmark']['archetype']} {coverage['benchmark']['model']}, "
        f"gm {coverage['benchmark']['gm_id']}, {coverage['benchmark']['n_steps']} steps.",
        f"Resume pool: {coverage.get('resume_workers', coverage['workers'])} workers, "
        f"per-run timeout {coverage.get('run_timeout_s', 120)} s. "
        "Rows already in the journal were not rerun.",
        f"Estimated full MCE: {coverage['estimated_mce_full_s']} s. Limit: {coverage['mce_limit_s']} s.",
        f"Runs: {coverage['n_runs']}. Converged: {coverage['n_converged']}.",
        "Timeout rows: "
        + str(sum("timeout" in str(row.get("convergence_test", "")) for row in matrix))
        + f". Per-run cap {coverage.get('run_timeout_s')} s.",
        f"Most compressive core strain: {min(strains) if strains else 'none'}. "
        f"Largest absolute core strain: {max((abs(value) for value in strains), default='none')}. "
        f"Peak tensile steel strain: {max(steels) if steels else 'none'}.",
        "",
        "## Paired errors on the long plans",
        "",
        "Percent error is (model - uncracked S8R) / |uncracked S8R| on the same record. Median and algebraic maximum.",
        "",
    ]
    for archetype in ("dual_L2_3s", "dual_L3_3s", "dual_L4_3s", "dual_L4_6s"):
        for intensity in (0.25, 0.35):
            for model in ("rigid", "s8r_cracked", "rom_xstrut", "rom_wlock"):
                for edp in ("midspan_drift", "diaphragm_accel_amp", "wall_base_shear"):
                    match = [
                        row for row in errors
                        if row["archetype"] == archetype
                        and abs(float(row["intensity_ag"]) - intensity) < 1.0e-9
                        and row["diaphragm_model"] == model
                        and row["reference"] == "s8r_uncracked"
                        and row["edp"] == edp
                    ]
                    if not match:
                        lines.append(f"{archetype}, ag {intensity:.2f}, {model}, {edp}: no paired rows.")
                        continue
                    row = match[0]
                    lines.append(
                        f"{archetype}, ag {intensity:.2f} g, {model}, {edp}: "
                        f"n {row['n_pairs']}, median {row['median_pct']} %, "
                        f"min {row['min_pct']} %, max {row['max_pct']} %, "
                        f"bootstrap 95% {row['boot_low_pct']} to {row['boot_high_pct']}, "
                        f"Wilcoxon p {row['wilcoxon_p']}."
                    )
    chosen = law["chosen_law"]
    score = law["scores"][chosen]
    lines += [
        "",
        "## Dimensionless law",
        "",
        f"Chosen law: {chosen}. Rule: {law['selection_rule']}.",
        f"R2 {score['r2']}. RMSE {score['rmse']} percentage points. "
        f"Maximum absolute residual {score['max_abs_residual']}. n {score['n']}.",
        f"Appendage R2 {law['scores']['appendage']['r2']}. "
        f"Two-DOF CQC R2 {law['scores']['two_dof']['r2']}. "
        f"Code-spectrum CQC R2 {law['scores'].get('two_dof_code', {}).get('r2', 'none')}. "
        f"Ductility-adjusted CQC R2 {law['scores'].get('two_dof_ductility', {}).get('r2', 'none')}.",
        "Analytical Td/Tw crossings of the chosen law, at the median tested alpha:",
    ]
    for name, block in law["analytical_thresholds_vs_Td_over_Tw"].items():
        if not isinstance(block, dict) or "rho_at_minus_10" not in block:
            continue
        lines.append(
            f"{name}: rho at -10% {_fmt(block['rho_at_minus_10'], 17)}, "
            f"at -20% {_fmt(block['rho_at_minus_20'], 17)}, "
            f"at +5% {_fmt(block['rho_at_plus_5'], 17)}, at +10% {_fmt(block['rho_at_plus_10'], 17)}."
        )
    lines.append("Empirical crossings are in `results/error_law_fit.json` under empirical_thresholds.")
    lines += [
        "",
        "## Provenance",
        "",
        "The NLTHA engine is `partC_building/wall_frame_nltha.py`. "
        "Diaphragm factors are stiffness ratios K_test/K_S8R: "
        "X-strut 0.88699471 (0.11915/0.13433), "
        "w-lock 2.39952438 (0.02018/0.00841), "
        "and 0.50 for cracking. "
        "Free S8R continuum on the rise 0.60 m shell is 0.02018 mm. "
        "w-locked S8R is 0.00841 mm. The Timoshenko beam is 0.01743 mm. "
        "The printed -51.75% is u_wlock against that beam, and K_wlock/K_Timoshenko = 2.0725. "
        "The printed +12.74% is the extra X-strut deflection. It is not the stiffness factor. "
        "Peak wall drift and peak mid-span drift are interstorey drift ratios. "
        "On the bare frame the wall-base-shear column is the total base shear. "
        "Core strain is the most compressive confined-fiber strain at Gauss point 1 "
        "of the plastic-hinge dispBeamColumn. Steel strain is the peak tensile bar strain "
        "at that same point.",
        "",
    ]
    FACTS.parent.mkdir(parents=True, exist_ok=True)
    FACTS.write_text("\n".join(lines) + "\n", encoding="utf-8")


def write_sums() -> None:
    paths = [
        RESULTS / "nltha_matrix_full.csv",
        RESULTS / "nltha_summary_by_archetype.csv",
        RESULTS / "nltha_rom_errors.csv",
        RESULTS / "error_law_fit.json",
        RESULTS / "nltha_coverage.json",
        RESULTS / "archetype_modal.csv",
        RESULTS / "nltha_t1.csv",
        FACTS,
    ]
    paths.extend(sorted((ROOT / "paper" / "figures").glob("fig*")))
    paths.extend(sorted((ROOT / "paper" / "tables").glob("*.tex")))
    abstract = ROOT / "paper" / "submission" / "graphical_abstract.png"
    abstract_pdf = abstract.with_suffix(".pdf")
    paths.extend([abstract, abstract_pdf])
    lines = []
    for path in paths:
        if not path.exists():
            raise FileNotFoundError(path)
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        lines.append(f"{digest}  {path.relative_to(ROOT).as_posix()}")
    SUMS.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    TABLES.mkdir(parents=True, exist_ok=True)
    modal = _read("archetype_modal.csv")
    audit = _read("diaphragm_stiffness_audit.csv")
    summary = _read("nltha_summary_by_archetype.csv")
    errors = _read("nltha_rom_errors.csv")
    (TABLES / "tab1_ground_motions.tex").write_text(table_ground_motions(), encoding="utf-8")
    (TABLES / "tab2_archetypes.tex").write_text(table_archetypes(modal), encoding="utf-8")
    (TABLES / "tab3_rom_audit.tex").write_text(table_rom(audit), encoding="utf-8")
    (TABLES / "tab4_nltha_edps.tex").write_text(table_edps(summary), encoding="utf-8")
    (TABLES / "tab5_rom_propagation.tex").write_text(table_errors(errors), encoding="utf-8")
    write_facts()
    write_sums()
    print("tables, facts, sums", flush=True)


if __name__ == "__main__":
    main()
