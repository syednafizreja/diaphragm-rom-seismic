"""Publication figures for the wall-frame NLTHA matrix.

PNG at 300 dpi and a vector PDF. PDF date stamps are removed after save.
Ordinates come from the result files.
"""
from __future__ import annotations

import csv
import json
import math
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, Rectangle
import numpy as np

from partC_building.coupling_regime import K_WLOCK, K_XSTRUT
from partC_building.error_law import appendage_error, two_dof_error
from partC_building.ground_motions import ec8_se, load_suite, response_spectrum

RESULTS = ROOT / "results"
FIGURES = ROOT / "paper" / "figures"
SUBMIT = ROOT / "paper" / "submission"

plt.rcParams.update({
    "font.family": "serif",
    "font.serif": ["Times New Roman", "STIX", "DejaVu Serif"],
    "mathtext.fontset": "stix",
    "axes.labelsize": 9,
    "axes.titlesize": 9,
    "xtick.labelsize": 7.5,
    "ytick.labelsize": 7.5,
    "legend.fontsize": 7,
    "axes.linewidth": 0.6,
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
    "axes.unicode_minus": False,
    "figure.constrained_layout.use": True,
})

MODEL_COLOR = {
    "rigid": "#4c4c4c",
    "s8r_uncracked": "#1f4e79",
    "s8r_cracked": "#5b8fad",
    "rom_xstrut": "#c47b2b",
    "rom_wlock": "#b3402e",
}
MODEL_LABEL = {
    "rigid": "Rigid",
    "s8r_uncracked": "S8R uncracked",
    "s8r_cracked": "S8R cracked",
    "rom_xstrut": "X-strut",
    "rom_wlock": "w-lock",
}
ARCH_ORDER = (
    "bare_3s", "dual_L2_3s", "dual_L2_6s", "dual_L3_3s",
    "dual_L3_6s", "dual_L4_3s", "dual_L4_6s",
)


def _read(name: str) -> list[dict]:
    with (RESULTS / name).open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def _f(row: dict, key: str) -> float:
    value = row.get(key, "")
    if value is None or value == "":
        return float("nan")
    return float(value)


def _save(fig: plt.Figure, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path.with_suffix(".png"), dpi=300)
    fig.savefig(path.with_suffix(".pdf"))
    plt.close(fig)
    _strip_pdf_dates(path.with_suffix(".pdf"))


def _blank_pdf_date(kind: bytes, inner: bytes) -> bytes:
    # Keep the byte length. A shorter date moves every xref offset and XeTeX
    # then refuses the file.
    return b"/" + kind + b" (" + (b" " * len(inner)) + b")"


def _strip_pdf_dates(path: Path) -> None:
    data = path.read_bytes()
    cleaned = re.sub(
        rb"/(CreationDate)\s*\(([^)]*)\)",
        lambda match: _blank_pdf_date(match.group(1), match.group(2)),
        data,
    )
    cleaned = re.sub(
        rb"/(ModDate)\s*\(([^)]*)\)",
        lambda match: _blank_pdf_date(match.group(1), match.group(2)),
        cleaned,
    )
    if len(cleaned) != len(data):
        raise RuntimeError(f"date strip changed the length of {path.name}")
    if cleaned != data:
        path.write_bytes(cleaned)


def _arch_label(name: str) -> str:
    if name == "bare_3s":
        return "Bare\n3 storeys"
    aspect = name.split("_")[1][1]
    storeys = "6" if name.endswith("6s") else "3"
    return f"L/B = {aspect}\n{storeys} storeys"


def fig1(modal: list[dict]) -> None:
    by_name = {row["archetype"]: row for row in modal}
    fig = plt.figure(figsize=(7.4, 6.4))
    outer = fig.add_gridspec(2, 1, height_ratios=(1.35, 0.7))
    grid = outer[0].subgridspec(2, 4)
    names = (
        "bare_3s", "dual_L2_3s", "dual_L3_3s", "dual_L4_3s",
        "dual_L2_6s", "dual_L3_6s", "dual_L4_6s",
    )
    for index, name in enumerate(names):
        ax = fig.add_subplot(grid[index // 4, index % 4])
        row = by_name[name]
        length = float(row["L_m"])
        depth = float(row["B_m"])
        ax.add_patch(Rectangle((0, 0), length, depth, fill=False, lw=0.8, ec="#1f4e79"))
        walls = name != "bare_3s"
        if walls:
            ax.plot([0, 0], [0, depth], color="#b3402e", lw=2.4, solid_capstyle="butt")
            ax.plot([length, length], [0, depth], color="#b3402e", lw=2.4, solid_capstyle="butt")
        n_line = int(round(length / 6.0)) + 1
        for line in range(n_line):
            x = line * 6.0
            ax.plot(x, depth / 2.0, "o", ms=2.2, color="#4c4c4c")
        ax.set_aspect("equal")
        ax.set_xlim(-3, length + 3)
        ax.set_ylim(-6, depth + 8)
        ax.axis("off")
        ax.set_title(
            f"{_arch_label(name).replace(chr(10), ', ')}\n"
            f"Td/Tw = {float(row['Td_over_Tw']):.3f},  "
            f"$\\alpha$ = {float(row['alpha']):.3g}",
            fontsize=7.5,
        )
    pipe = fig.add_subplot(outer[1])
    pipe.axis("off")
    pipe.set_xlim(0, 12)
    pipe.set_ylim(0, 2)
    boxes = (
        (0.3, "CalculiX 2.23\nS8R cell"),
        (3.3, "Recorded Et, Gt\nand S8R ratio"),
        (6.3, f"Factors 1, 0.50,\n{K_XSTRUT:.3f}, {K_WLOCK:.3f}"),
        (9.3, "OpenSees fiber\nwall-frame"),
    )
    for x, text in boxes:
        pipe.add_patch(FancyBboxPatch(
            (x, 0.45), 2.4, 1.15, boxstyle="round,pad=0.04,rounding_size=0.08",
            fc="#f4f7fb", ec="#1f4e79", lw=0.7,
        ))
        pipe.text(x + 1.2, 1.02, text, ha="center", va="center", fontsize=8)
    for x in (2.7, 5.7, 8.7):
        pipe.annotate("", xy=(x + 0.55, 1.02), xytext=(x, 1.02),
                      arrowprops={"arrowstyle": "->", "color": "#1f4e79", "lw": 0.8})
    _save(fig, FIGURES / "fig1_archetypes_methodology")


def fig2(modal: list[dict], periods: list[dict]) -> None:
    suite = load_suite()
    grid = np.linspace(0.02, 4.0, 240)
    spectra = np.vstack([response_spectrum(row["accel_g"], float(row["dt"]), grid) for row in suite])
    target = np.asarray(ec8_se(grid, 0.25), dtype=float)
    t1 = [
        _f(row, "T1_s") for row in periods
        if row["diaphragm_model"] == "s8r_uncracked" and np.isfinite(_f(row, "T1_s"))
    ]
    if not t1:
        t1 = [float(row["Tw_s"]) for row in modal]
    t_lo, t_hi = 0.2 * min(t1), 2.0 * max(t1)
    fig, ax = plt.subplots(figsize=(7.2, 4.4))
    for spectrum in spectra:
        ax.plot(grid, spectrum, color="#9aa6b2", lw=0.6)
    ax.plot(grid, spectra.mean(axis=0), color="#1f4e79", lw=1.6, label="Suite mean")
    ax.plot(grid, target, color="#111111", lw=1.3, label="EN 1998-1 Type 1, soil B")
    ax.plot(grid, 0.90 * target, color="#111111", lw=1.0, ls="--", label=r"0.90 $S_e(T)$")
    ax.axvspan(t_lo, t_hi, color="#1f4e79", alpha=0.08, label="Archetype period band")
    ax.set_xlim(0.0, 2.5)
    ax.set_ylim(0.0, max(2.2, float(spectra.max()) * 1.05))
    ax.set_xlabel("Period (s)")
    ax.set_ylabel(r"Pseudo-acceleration (g), $a_g = 0.25$ g")
    ax.legend(frameon=False, loc="upper right")
    _save(fig, FIGURES / "fig2_gm_spectra")


def fig3(audit: list[dict]) -> None:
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
    chosen = [by_key[key] for key in order]
    labels = [f"{row['test_model']} vs {row['ref_model']}" for row in chosen]
    values = [float(row["deflection_diff_pct"]) for row in chosen]
    colors = ["#3d6b4f" if abs(value) <= 5.0 else "#b3402e" for value in values]
    fig, ax = plt.subplots(figsize=(7.4, 4.8))
    y = np.arange(len(values))
    ax.barh(y, values, color=colors, height=0.7)
    ax.axvline(5, color="#4c4c4c", lw=0.6, ls="--")
    ax.axvline(-5, color="#4c4c4c", lw=0.6, ls="--")
    ax.axvline(0, color="#111111", lw=0.5)
    ax.set_yticks(y)
    ax.set_yticklabels(labels, fontsize=7)
    span = max(abs(min(values)), abs(max(values)))
    ax.set_xlim(-span * 1.85, span * 1.55)
    for index, (row, value) in enumerate(zip(chosen, values)):
        ratio = row["stiffness_ratio_Ktest_over_Kref"]
        positive = value >= 0
        ax.annotate(
            f"{value:+.2f}%   K {ratio}",
            xy=(value, index),
            xytext=(10 if positive else -10, 0),
            textcoords="offset points",
            va="center",
            ha="left" if positive else "right",
            fontsize=6.5,
            color=colors[index],
            annotation_clip=False,
            bbox={"facecolor": "white", "edgecolor": "none", "pad": 0.15},
        )
    ax.set_xlabel(r"Deflection difference $(u_{\mathrm{test}} - u_{\mathrm{ref}}) / u_{\mathrm{ref}}$ (%)")
    ax.invert_yaxis()
    _save(fig, FIGURES / "fig3_rom_stiffness_audit")


def _ensure_curves() -> None:
    needed = ("bare_3s_pushover.csv", "bare_3s_cyclic.csv", "wall_moment_curvature.csv")
    if all((RESULTS / name).exists() for name in needed):
        return
    from partC_building.verification_curves import main as curves
    curves()


def fig4() -> None:
    _ensure_curves()
    push = _read("bare_3s_pushover.csv")
    cyclic = _read("bare_3s_cyclic.csv")
    wall = _read("wall_moment_curvature.csv")
    fig, axes = plt.subplots(1, 2, figsize=(7.4, 3.6))
    if push:
        drift = np.array([_f(row, "roof_drift") for row in push])
        shear = np.array([_f(row, "base_shear_kN") for row in push])
        if np.nanmedian(shear) < 0.0 and np.nanmedian(drift) > 0.0:
            shear = -shear
        axes[0].plot(drift * 100.0, shear, color="#1f4e79", lw=1.2, label="Pushover")
    if cyclic:
        drift = np.array([_f(row, "roof_drift") for row in cyclic]) * 100.0
        shear = np.array([_f(row, "base_shear_kN") for row in cyclic])
        if push and np.nanmedian(shear) * np.nanmedian(drift) < 0.0:
            shear = -shear
        axes[0].plot(drift, shear, color="#c47b2b", lw=0.8, label="Reversed cyclic")
    axes[0].set_xlabel("Roof drift (%)")
    axes[0].set_ylabel("Base shear (kN)")
    axes[0].set_title("Bare 3-storey frame")
    axes[0].legend(frameon=False)
    if wall:
        phi = np.array([_f(row, "curvature_1_per_m") for row in wall])
        moment = np.array([_f(row, "moment_kNm") for row in wall])
        phi_y = _f(wall[0], "phi_y")
        axes[1].plot(phi, moment, color="#1f4e79", lw=1.0)
        if np.isfinite(phi_y):
            axes[1].axvline(phi_y, color="#4c4c4c", lw=0.6, ls="--")
            axes[1].axvline(-phi_y, color="#4c4c4c", lw=0.6, ls="--")
    axes[1].set_xlabel(r"Curvature (1/m)")
    axes[1].set_ylabel("Moment (kN·m)")
    axes[1].set_title("One wall, zero axial force")
    _save(fig, FIGURES / "fig4_nonlinear_calibration")


def _groups(summary: list[dict], intensity: float) -> dict[str, list[dict]]:
    out = {name: [] for name in ARCH_ORDER}
    for row in summary:
        if abs(float(row["intensity_ag"]) - intensity) > 1.0e-9:
            continue
        out.setdefault(row["archetype"], []).append(row)
    return out


def fig5(summary: list[dict]) -> None:
    intensities = sorted({float(row["intensity_ag"]) for row in summary})
    fig, axes = plt.subplots(len(intensities), 2, figsize=(7.6, 3.2 * len(intensities)), sharex=True)
    if len(intensities) == 1:
        axes = np.array([axes])
    models = list(MODEL_COLOR)
    for row_index, intensity in enumerate(intensities):
        grouped = _groups(summary, intensity)
        for ax, edp, ylabel in (
            (axes[row_index, 0], "peak_midspan_drift", "Mid-span drift"),
            (axes[row_index, 1], "drift_amp_ratio", "Mid-span / wall drift"),
        ):
            span_lo, span_hi = [], []
            for offset, model in enumerate(models):
                xs, med, lo, hi = [], [], [], []
                for index, name in enumerate(ARCH_ORDER):
                    match = [row for row in grouped.get(name, []) if row["diaphragm_model"] == model]
                    if not match:
                        continue
                    xs.append(index + (offset - 2) * 0.12)
                    med.append(_f(match[0], f"{edp}_median") * (100.0 if edp == "peak_midspan_drift" else 1.0))
                    lo.append(_f(match[0], f"{edp}_p16") * (100.0 if edp == "peak_midspan_drift" else 1.0))
                    hi.append(_f(match[0], f"{edp}_p84") * (100.0 if edp == "peak_midspan_drift" else 1.0))
                if not xs:
                    continue
                span_lo.extend(lo)
                span_hi.extend(hi)
                y = np.array(med)
                ax.vlines(xs, lo, hi, color=MODEL_COLOR[model], lw=0.8, clip_on=True)
                ax.plot(xs, y, "o", ms=3.5, color=MODEL_COLOR[model], label=MODEL_LABEL[model])
            lo_a = np.asarray(span_lo, dtype=float)
            hi_a = np.asarray(span_hi, dtype=float)
            ok = np.isfinite(lo_a) & np.isfinite(hi_a)
            if ok.any():
                bot = float(lo_a[ok].min())
                top = float(hi_a[ok].max())
                pad = 0.08 * (top - bot if top > bot else 1.0)
                ax.set_ylim(bot - pad, top + pad)
            ax.set_ylabel(ylabel if edp == "drift_amp_ratio" else "Mid-span drift (%)")
            ax.set_title(f"$a_g$ = {intensity:.2f} g")
    for ax in axes[-1, :]:
        ax.set_xticks(range(len(ARCH_ORDER)))
        ax.set_xticklabels([_arch_label(name) for name in ARCH_ORDER], fontsize=6.5)
    handles, labels = axes[0, 0].get_legend_handles_labels()
    fig.legend(handles, labels, frameon=False, loc="outside upper center", ncol=5)
    _save(fig, FIGURES / "fig5_nltha_midspan_drift")


def fig6(summary: list[dict], errors: list[dict]) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(7.6, 4.2))
    intensities = sorted({float(row["intensity_ag"]) for row in summary})
    for intensity, marker in zip(intensities, ("o", "s")):
        grouped = _groups(summary, intensity)
        for offset, model in enumerate(MODEL_COLOR):
            xs, ys = [], []
            for index, name in enumerate(ARCH_ORDER):
                match = [row for row in grouped.get(name, []) if row["diaphragm_model"] == model]
                if not match:
                    continue
                xs.append(index + (offset - 2) * 0.12)
                ys.append(_f(match[0], "diaphragm_accel_amp_median"))
            axes[0].plot(
                xs, ys, marker, ms=3.5, color=MODEL_COLOR[model],
                label=f"{MODEL_LABEL[model]}, {intensity:.2f} g",
            )
    axes[0].set_ylabel(r"$\Omega_d = \mathrm{PFA}_{mid}/\mathrm{PFA}_{wall}$")
    axes[0].set_xticks(range(len(ARCH_ORDER)))
    axes[0].set_xticklabels([_arch_label(name) for name in ARCH_ORDER], fontsize=6.5)
    wanted = ("rigid", "rom_xstrut", "rom_wlock")
    width = 0.22
    for offset, model in enumerate(wanted):
        xs, drift, shear = [], [], []
        for index, name in enumerate(ARCH_ORDER):
            drift_row = _error_row(errors, name, 0.25, model, "midspan_drift")
            shear_row = _error_row(errors, name, 0.25, model, "wall_base_shear")
            if drift_row is None:
                continue
            xs.append(index + (offset - 1) * width)
            drift.append(_f(drift_row, "median_pct"))
            shear.append(_f(shear_row, "median_pct") if shear_row else float("nan"))
        axes[1].bar(xs, drift, width=width * 0.9, color=MODEL_COLOR[model], label=f"{MODEL_LABEL[model]} drift")
        axes[1].plot(xs, shear, "D", ms=3.5, color=MODEL_COLOR[model], markerfacecolor="white")
    axes[1].plot([], [], "D", ms=3.5, color="#4c4c4c", markerfacecolor="white", label="Wall shear")
    axes[1].axhline(0.0, color="#111111", lw=0.5)
    axes[1].set_ylabel("Median error vs uncracked S8R at 0.25 g (%)")
    axes[1].set_xticks(range(len(ARCH_ORDER)))
    axes[1].set_xticklabels([_arch_label(name) for name in ARCH_ORDER], fontsize=6.5)
    axes[0].legend(frameon=False, fontsize=6, ncol=2, loc="upper left")
    axes[1].legend(frameon=False, fontsize=6, loc="best")
    _save(fig, FIGURES / "fig6_diaphragm_accel_shear")


def _error_row(errors, archetype, intensity, model, edp):
    for row in errors:
        if (
            row["archetype"] == archetype
            and abs(float(row["intensity_ag"]) - intensity) < 1.0e-9
            and row["diaphragm_model"] == model
            and row["reference"] == "s8r_uncracked"
            and row["edp"] == edp
        ):
            return row
    return None


def fig7(document: dict) -> None:
    chosen = document["chosen_law"]
    points = document["points"]
    fig, axes = plt.subplots(1, 2, figsize=(7.6, 4.0))
    key = {
        "appendage": "appendage_pct",
        "two_dof_code": "two_dof_code_pct",
        "two_dof_ductility": "two_dof_ductility_pct",
    }.get(chosen, "two_dof_pct")
    for model in ("rigid", "s8r_cracked", "rom_xstrut", "rom_wlock"):
        subset = [row for row in points if row["diaphragm_model"] == model and abs(row["intensity_ag"] - 0.25) < 1.0e-9]
        subset.sort(key=lambda row: row["Td_over_Tw"])
        axes[0].plot(
            [row["Td_over_Tw"] for row in subset],
            [row[key] for row in subset],
            color=MODEL_COLOR[model], lw=1.1, label=MODEL_LABEL[model],
        )
    for model, marker in (("rigid", "o"), ("s8r_cracked", "D"), ("rom_xstrut", "^"), ("rom_wlock", "v")):
        for intensity, face in ((0.25, True), (0.35, False)):
            subset = [
                row for row in points
                if row["diaphragm_model"] == model and abs(row["intensity_ag"] - intensity) < 1.0e-9
            ]
            if not subset:
                continue
            axes[0].plot(
                [row["Td_over_Tw"] for row in subset],
                [row["observed_median_pct"] for row in subset],
                marker, ms=4.5, color=MODEL_COLOR[model],
                mfc=MODEL_COLOR[model] if face else "white",
                linestyle="none",
            )
            axes[1].plot(
                [row["alpha"] for row in subset],
                [row["observed_median_pct"] for row in subset],
                marker, ms=4.5, color=MODEL_COLOR[model],
                mfc=MODEL_COLOR[model] if face else "white",
                linestyle="none",
                label=f"{MODEL_LABEL[model]}, {intensity:.2f} g",
            )
    rigid_rho = document["analytical_thresholds_vs_Td_over_Tw"]["rigid"]["rho_at_minus_10"]
    rom_rho = document["analytical_thresholds_vs_Td_over_Tw"]["wlock"]["rho_at_plus_10"]
    crack_rho = document["analytical_thresholds_vs_Td_over_Tw"]["cracked"]["rho_at_minus_10"]
    if rigid_rho:
        axes[0].axvspan(0.05, rigid_rho, color="#3d6b4f", alpha=0.08)
    if rom_rho:
        axes[0].axvspan(rom_rho, 2.2, color="#b3402e", alpha=0.08)
    if crack_rho:
        axes[0].axvline(crack_rho, color="#5b8fad", lw=0.7, ls="--")
    score = document["scores"][chosen]
    axes[0].text(
        0.02, 0.02,
        f"{chosen}  $R^2$ = {score['r2']:.3f}\nRMSE = {score['rmse']:.2f} %",
        transform=axes[0].transAxes, fontsize=7, va="bottom",
    )
    axes[0].axhline(0.0, color="#111111", lw=0.4)
    axes[1].axhline(0.0, color="#111111", lw=0.4)
    axes[0].set_xlabel(r"$T_d/T_w$")
    axes[1].set_xlabel(r"$\alpha = K_d/K_w$")
    axes[0].set_ylabel("Median mid-span drift error (%)")
    axes[1].set_xscale("log")
    axes[0].legend(frameon=False, fontsize=6.5)
    axes[1].legend(frameon=False, fontsize=6, loc="best")
    _save(fig, FIGURES / "fig7_dimensionless_law")


def graphical_abstract(document: dict) -> None:
    fig = plt.figure(figsize=(2650 / 300, 1060 / 300))
    grid = fig.add_gridspec(1, 2, width_ratios=(1.0, 1.35))
    left = fig.add_subplot(grid[0])
    right = fig.add_subplot(grid[1])
    left.axis("off")
    left.set_xlim(0, 10)
    left.set_ylim(0, 10)
    left.add_patch(Rectangle((1, 3.2), 8, 3.2, fill=False, lw=1.0, ec="#1f4e79"))
    left.plot([1, 1], [3.2, 6.4], color="#b3402e", lw=3)
    left.plot([9, 9], [3.2, 6.4], color="#b3402e", lw=3)
    left.text(5, 8.4, "Seven wall-frame plans", ha="center", fontsize=9)
    left.text(5, 7.5, r"L/B = 1 to 4,  3 and 6 storeys", ha="center", fontsize=8)
    score = document["scores"][document["chosen_law"]]
    left.text(
        5, 1.6,
        f"11 ESM records, site class B\n{document['chosen_law']} law\n"
        f"$R^2$ = {score['r2']:.3f}, RMSE = {score['rmse']:.2f} %",
        ha="center", va="center", fontsize=8,
    )
    chosen = document["chosen_law"]
    rho = np.linspace(0.05, 2.0, 200)
    alpha_ref = float(document["analytical_thresholds_vs_Td_over_Tw"]["alpha_ref"])
    for model, scale in (("rigid", math.inf), ("rom_wlock", K_WLOCK), ("rom_xstrut", K_XSTRUT)):
        if chosen == "appendage":
            curve = [appendage_error(float(r), scale) for r in rho]
        else:
            curve = [two_dof_error(alpha_ref, float(r), scale) for r in rho]
        right.plot(rho, curve, color=MODEL_COLOR[model], lw=1.3, label=MODEL_LABEL[model])
    subset = [row for row in document["points"] if abs(row["intensity_ag"] - 0.25) < 1.0e-9]
    for model in ("rigid", "rom_xstrut", "rom_wlock"):
        rows = [row for row in subset if row["diaphragm_model"] == model]
        right.plot(
            [row["Td_over_Tw"] for row in rows],
            [row["observed_median_pct"] for row in rows],
            "o", ms=4, color=MODEL_COLOR[model],
        )
    right.axhline(0.0, color="#111111", lw=0.4)
    right.set_xlabel(r"$T_d/T_w$")
    right.set_ylabel("Mid-span drift error (%)")
    right.legend(frameon=False, fontsize=7)
    _save(fig, SUBMIT / "graphical_abstract")


def main() -> None:
    modal = _read("archetype_modal.csv")
    periods = _read("nltha_t1.csv") if (RESULTS / "nltha_t1.csv").exists() else []
    summary = _read("nltha_summary_by_archetype.csv")
    errors = _read("nltha_rom_errors.csv")
    audit = _read("diaphragm_stiffness_audit.csv")
    document = json.loads((RESULTS / "error_law_fit.json").read_text(encoding="utf-8"))
    fig1(modal)
    fig2(modal, periods)
    fig3(audit)
    fig4()
    fig5(summary)
    fig6(summary, errors)
    fig7(document)
    graphical_abstract(document)
    print("figures written", flush=True)


if __name__ == "__main__":
    main()
