"""Three figures from the result files. No typed ordinates.

Writes PNG at 300 dpi and a vector PDF beside it.
"""
from __future__ import annotations

import csv
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results"
FIGURES = ROOT / "figures"

plt.rcParams.update({
    "font.family": "serif",
    "font.serif": ["Times New Roman", "STIX", "DejaVu Serif"],
    "mathtext.fontset": "stix",
    "axes.labelsize": 11,
    "axes.titlesize": 11,
    "xtick.labelsize": 8,
    "ytick.labelsize": 8,
    "legend.fontsize": 8,
    "axes.linewidth": 0.7,
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
    "savefig.bbox": "tight",
    "savefig.pad_inches": 0.04,
})

MISS = "#b3402e"
PASS = "#3d6b4f"
NEUTRAL = "#3c4a59"
ACCENT = "#1f4e79"


def _read_csv(name: str) -> list[dict]:
    with (RESULTS / name).open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def _save(fig: plt.Figure, stem: str) -> None:
    FIGURES.mkdir(exist_ok=True)
    fig.savefig(FIGURES / f"{stem}.png", dpi=300)
    fig.savefig(FIGURES / f"{stem}.pdf")
    plt.close(fig)


def _short(case: str) -> str:
    text = case.replace("equal V ", "").replace("equal t ", "")
    if len(text) > 42:
        return text[:40] + "..."
    return text


def fig1() -> None:
    rows = _read_csv("diaphragm_stiffness_audit.csv")
    rung4 = [row for row in rows if row["record"] == "rung4"]
    outside = [row for row in rung4 if row["within_5pct"] == "no"]
    wlock = [
        row for row in rows
        if row["record"] == "wlock" and row.get("deflection_diff_pct")
    ]
    xstrut = [
        row for row in rows
        if row["record"] == "xstrut" and "panel" in row["case"]
    ]
    selected = rung4 + wlock + xstrut

    def _bar(row: dict) -> float:
        if row["record"] == "rung4" and row["error_pct_printed"] not in ("", None):
            return float(row["error_pct_printed"])
        return float(row["deflection_diff_pct"])

    errors = [_bar(row) for row in selected]
    labels = []
    colors = []
    for row in rung4:
        labels.append(_short(row["case"]))
        colors.append(PASS if row["within_5pct"] == "yes" else MISS)
    for row in wlock:
        labels.append(f"{row['test_model']} vs {row['ref_model']}")
        colors.append(MISS if abs(float(row["deflection_diff_pct"])) > 5.0 else PASS)
    for row in xstrut:
        labels.append(f"{row['test_model']} vs {row['ref_model']}")
        colors.append(MISS if row["within_5pct"] == "no" else PASS)

    fig_h = 0.36 * len(selected) + 1.3
    fig, ax = plt.subplots(figsize=(7.4, fig_h))
    y = np.arange(len(selected))
    ax.barh(y, errors, color=colors, height=0.72, zorder=2)
    ax.axvline(0.0, color="black", linewidth=0.6)
    ax.axvline(5.0, color=NEUTRAL, linewidth=0.6, linestyle="--")
    ax.axvline(-5.0, color=NEUTRAL, linewidth=0.6, linestyle="--")
    ax.set_yticks(y)
    ax.set_yticklabels(labels)
    ax.invert_yaxis()
    ax.set_xlabel("Deflection difference (%)")
    ax.set_title(
        f"Printed rung-4 error, and (u_test - u_ref) / u_ref for the ROM rows"
        f"\n{len(outside)} of {len(rung4)} rung-4 rows are outside 5%"
    )
    span = max(abs(min(errors)), abs(max(errors)))
    ax.set_xlim(-span * 1.72, span * 1.45)
    for index, (row, error) in enumerate(zip(selected, errors)):
        ratio = row.get("stiffness_ratio_Ktest_over_Kref", "")
        if row["record"] not in {"wlock", "xstrut"} or not ratio:
            continue
        x = error + (1.2 if error >= 0 else -1.2)
        align = "left" if error >= 0 else "right"
        ax.text(
            x, index, f"{error:+.2f}%  K {ratio}",
            va="center", ha=align, fontsize=7, color=colors[index],
        )
    ax.grid(axis="x", color="#d5d5d5", linewidth=0.4, zorder=0)
    fig.subplots_adjust(left=0.58, right=0.98, top=0.88, bottom=0.1)
    _save(fig, "fig1_rom_stiffness_error")


def _metrics() -> dict:
    return json.loads((RESULTS / "pushover_metrics.json").read_text(encoding="utf-8"))


def fig2() -> None:
    curves = _read_csv("pushover_curves.csv")
    hyst = _read_csv("cyclic_hysteresis.csv")
    energy = _read_csv("cyclic_energy.csv")
    metrics = _metrics()
    case = "rigid"
    push = [row for row in curves if row["case"] == case]
    drift = [float(row["roof_drift"]) * 100.0 for row in push]
    shear = [float(row["base_shear_kN"]) for row in push]
    card = metrics["cases"][case]
    peak = card["peak_base_shear_kN"]
    mu = card["bilinear"]["mu"]
    stop = card["achieved_roof_drift"] * 100.0
    fig, axes = plt.subplots(1, 2, figsize=(9.6, 4.15))

    ax = axes[0]
    for name, style in (
        ("cracked_ec8", {"color": "#9aa4ad", "linewidth": 1.0, "zorder": 2}),
        ("continuum_s8r", {"color": "#6d7c8a", "linewidth": 1.15, "zorder": 3}),
        ("naive_rom", {"color": "#4d6478", "linewidth": 1.15, "zorder": 3}),
        ("rigid", {"color": ACCENT, "linewidth": 1.6, "zorder": 4}),
    ):
        series = [row for row in curves if row["case"] == name]
        ax.plot(
            [float(row["roof_drift"]) * 100.0 for row in series],
            [float(row["base_shear_kN"]) for row in series],
            label=name,
            **style,
        )
    for key, text in (
        ("0.0050", "0.50% h"),
        ("0.0075", "0.75% h"),
        ("0.0100", "1.0% h"),
    ):
        roof = card["idr_thresholds"][key]["roof_drift"] * 100.0
        ax.axvline(roof, color="#b7b1a6", linewidth=0.6, linestyle=":")
        ax.text(roof + 0.02, peak * 0.18, text, rotation=90, va="bottom", ha="left", fontsize=7, color="#6b645c")
    ax.plot(stop, card["bilinear"]["Vu_kN"], marker="o", color=MISS, markersize=4.5, zorder=5)
    ax.annotate(
        f"peak {peak:.0f} kN\n"
        f"80% at {stop:.2f}% drift\n"
        f"mu = {mu:.3f}",
        xy=(stop, card["bilinear"]["Vu_kN"]),
        xytext=(0.42, 0.55),
        textcoords="axes fraction",
        fontsize=8,
        color=NEUTRAL,
        arrowprops={"arrowstyle": "-", "color": MISS, "linewidth": 0.6},
    )
    ax.set_xlabel("Roof drift (%)")
    ax.set_ylabel("Base shear (kN)")
    ax.set_title("Monotonic pushover")
    ax.set_xlim(0.0, max(drift) * 1.04)
    ax.set_ylim(0.0, peak * 1.12)
    ax.legend(frameon=False, loc="upper left")
    ax.grid(color="#e4e4e4", linewidth=0.4)

    ax = axes[1]
    loops = [row for row in energy if row["case"] == case and row["reached"] == "True"]
    series = [row for row in hyst if row["case"] == case]
    colors = {1: "#8aa0b4", 2: "#3d6d8c", 3: ACCENT}
    for loop in loops:
        cycle = int(loop["cycle"])
        block = [row for row in series if int(row["cycle"]) == cycle]
        earlier = [row for row in series if int(row["cycle"]) < cycle]
        path = ([earlier[-1]] if earlier else []) + block
        ax.plot(
            [float(row["roof_drift"]) * 100.0 for row in path],
            [float(row["base_shear_kN"]) for row in path],
            color=colors.get(cycle, NEUTRAL),
            linewidth=1.15,
        )
    last = loops[-1]
    secant = float(last["secant_ratio"])
    energies = ", ".join(f"{float(loop['energy_kN_m']):.1f}" for loop in loops)
    ax.text(
        0.03,
        0.97,
        f"secant at +/-{float(last['drift_amp']) * 100:.1f}%: {secant:.3f}\n"
        f"loop energy (kN m): {energies}",
        transform=ax.transAxes,
        va="top",
        ha="left",
        fontsize=8,
        color=NEUTRAL,
    )
    ax.axhline(0.0, color="black", linewidth=0.4)
    ax.axvline(0.0, color="black", linewidth=0.4)
    ax.set_xlabel("Roof drift (%)")
    ax.set_ylabel("Base shear (kN)")
    ax.set_title(f"Reversed cycles, {case}")
    ax.grid(color="#e4e4e4", linewidth=0.4)
    fig.tight_layout(w_pad=2.2)
    _save(fig, "fig2_rc_pushover_hysteresis")


def fig3() -> None:
    rows = [row for row in _read_csv("coupling_regime_sweep.csv") if row["kind"] != "rigid"]
    rows.sort(key=lambda row: float(row["alpha"]))
    threshold = json.loads((RESULTS / "coupling_threshold.json").read_text(encoding="utf-8"))
    alpha = np.array([float(row["alpha"]) for row in rows])
    share = np.array([float(row["share_int_1p0"]) for row in rows])
    half = np.array([float(row["shift_half_pct"]) for row in rows])

    def _filled(key: str) -> tuple[np.ndarray, np.ndarray]:
        picked = [(float(row["alpha"]), float(row[key])) for row in rows if row[key] != ""]
        return np.array([item[0] for item in picked]), np.array([item[1] for item in picked])

    w_alpha, wlock = _filled("shift_wlock_pct")
    x_alpha, xstrut = _filled("shift_xstrut_pct")
    period = np.array([float(row["T1_s"]) for row in rows])
    crit = threshold["alpha_crit"]
    floor = threshold.get("alpha_floor")
    anchors = threshold["anchors"]

    fig, axes = plt.subplots(2, 1, figsize=(7.3, 6.4), sharex=True)
    ax = axes[0]
    if crit is not None:
        left = floor if floor is not None else alpha[0] / 1.15
        ax.axvspan(left, crit, color="#f4d6d0", zorder=0, label="50% error above 5%")
    ax.axvspan(min(anchors), max(anchors), color="#d9e4ef", zorder=0, label="anchor band")
    ax.semilogx(alpha, share, color=ACCENT, marker="o", markersize=3.5, linewidth=1.2, label="interior share at 1% drift")
    ax.set_ylabel("Interior shear share")
    ax.set_title("Coupling regime, alpha = K_d / K_f")
    ax.grid(True, which="both", color="#e4e4e4", linewidth=0.4)
    ax.legend(frameon=False, loc="best")

    ax = axes[1]
    ax.semilogx(alpha, half, color=MISS, marker="o", markersize=3.5, linewidth=1.2, label="50% K_d error")
    ax.semilogx(
        w_alpha, wlock, color="#c47b2b", marker="s", markersize=3.2, linewidth=1.0,
        label=f"w-lock, {float(threshold['wlock_factor']):.3f} K",
    )
    ax.semilogx(
        x_alpha, xstrut, color=PASS, marker="^", markersize=3.5, linewidth=1.0,
        label=f"X-strut, {float(threshold['xstrut_factor']):.3f} K",
    )
    ax.axhline(5.0, color=NEUTRAL, linewidth=0.7, linestyle="--", label="5% shift")
    if crit is not None:
        ax.axvline(crit, color=MISS, linewidth=0.8)
        ax.text(crit * 1.08, max(half) * 0.72, f"alpha_crit = {crit:.3g}", color=MISS, fontsize=8)
    ax.set_xlabel("alpha = K_d / K_f")
    ax.set_ylabel("Largest |shear or drift shift| (%)")
    t_note = f"T1 from {period.min():.4f} s to {period.max():.4f} s"
    ax.set_title(t_note)
    ax.grid(True, which="both", color="#e4e4e4", linewidth=0.4)
    ax.legend(frameon=False, loc="best")
    fig.tight_layout(h_pad=1.4)
    _save(fig, "fig3_coupling_regime_map")


def main() -> None:
    fig1()
    fig2()
    fig3()
    print("figures written")


if __name__ == "__main__":
    main()
