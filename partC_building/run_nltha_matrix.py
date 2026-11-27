"""Eleven-record wall-frame NLTHA matrix.

One timed dual_L4_6s run sets the worker count and decides whether ag = 0.35 g
covers every archetype or only the four bounding plans. Every submitted run is
written, including a run that does not converge. No curve is filled in.
"""
from __future__ import annotations

import csv
import json
import os
import sys
import time
import traceback
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
RESULTS = ROOT / "results"
JOURNAL = RESULTS / "nltha_matrix_journal.csv"
MATRIX = RESULTS / "nltha_matrix_full.csv"
SUMMARY = RESULTS / "nltha_summary_by_archetype.csv"
ERRORS = RESULTS / "nltha_rom_errors.csv"
COVERAGE = RESULTS / "nltha_coverage.json"
MODAL = RESULTS / "archetype_modal.csv"
PERIODS = RESULTS / "nltha_t1.csv"
FAILURES = RESULTS / "nltha_failures.txt"
TIMEOUT_S = 180.0
MAX_WORKERS = 6

MODELS = ("rigid", "s8r_uncracked", "s8r_cracked", "rom_xstrut", "rom_wlock")
BOUNDING = ("bare_3s", "dual_L2_3s", "dual_L4_3s", "dual_L4_6s")
EDPS = (
    "peak_wall_drift",
    "peak_midspan_drift",
    "drift_amp_ratio",
    "peak_wall_base_shear_kN",
    "peak_interior_col_shear_share",
    "pfa_wall_g",
    "pfa_midspan_g",
    "diaphragm_accel_amp",
    "residual_midspan_drift",
    "peak_wall_core_strain",
    "peak_col_core_strain",
    "peak_wall_steel_strain",
    "peak_col_steel_strain",
)
FIELDS = (
    "archetype",
    "L_over_B",
    "n_storeys",
    "intensity_ag",
    "gm_id",
    "diaphragm_model",
    "alpha",
    "Td_over_Tw",
    "converged",
    "max_unbalance_disp",
    "substep_count",
    "convergence_test",
    *EDPS,
)
JOURNAL_FIELDS = FIELDS + ("T1_s", "T2_s", "T3_s")
ERROR_EDPS = (
    ("peak_midspan_drift", "midspan_drift"),
    ("peak_wall_base_shear_kN", "wall_base_shear"),
    ("diaphragm_accel_amp", "diaphragm_accel_amp"),
)
COMPARED = ("rigid", "s8r_cracked", "rom_xstrut", "rom_wlock")
MCE_LIMIT_S = 15.0 * 60.0
BENCH_NAME = "dual_L4_6s"
BENCH_MODEL = "s8r_uncracked"

_SUITE = None
_MCE_SF = None


def _blank(spec: dict) -> dict:
    row = {key: "" for key in FIELDS}
    row.update(spec)
    row["converged"] = "false"
    return row


def _init_pool() -> None:
    global _SUITE, _MCE_SF
    for key in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
        os.environ[key] = "1"
    from partC_building.ground_motions import _read_series, load_suite

    check = json.loads((RESULTS / "gm_spectrum_check.json").read_text(encoding="utf-8"))
    _MCE_SF = [float(value) for value in check["ag_0p35"]["scale_factors"]]
    suite = load_suite()
    if len(suite) != len(_MCE_SF):
        raise RuntimeError("MCE scale-factor vector does not match the suite")
    for row in suite:
        raw, _dt = _read_series(ROOT / row["raw_file"])
        row["raw_g"] = raw
    _SUITE = suite


def _task(spec: dict) -> dict:
    from partC_building.wall_frame_nltha import worker

    row = _blank(spec)
    try:
        record = _SUITE[int(spec["gm_index"])]
        intensity = float(spec["intensity_ag"])
        if abs(intensity - 0.25) < 1.0e-12:
            accel = record["accel_g"]
        else:
            accel = np.asarray(record["raw_g"], dtype=float) * _MCE_SF[int(spec["gm_index"])]
        out = worker({
            "name": spec["archetype"],
            "variant": spec["diaphragm_model"],
            "accel_g": accel,
            "dt": float(record["dt"]),
            "alpha": float(spec["alpha"]),
        })
        row["converged"] = "true" if out.get("converged") else "false"
        row["max_unbalance_disp"] = out.get("max_unbalance", "")
        row["substep_count"] = out.get("substeps", "")
        row["convergence_test"] = out.get("convergence_test", "")
        row["peak_wall_drift"] = out.get("peak_wall_isd", "")
        row["peak_midspan_drift"] = out.get("peak_column_isd", "")
        row["drift_amp_ratio"] = out.get("drift_amp_ratio", "")
        row["peak_wall_base_shear_kN"] = out.get("peak_wall_base_shear_kN", "")
        row["peak_interior_col_shear_share"] = out.get("peak_interior_col_shear_share", "")
        row["pfa_wall_g"] = out.get("pfa_wall_g", "")
        row["pfa_midspan_g"] = out.get("pfa_mid_g", "")
        row["diaphragm_accel_amp"] = out.get("omega_d", "")
        row["residual_midspan_drift"] = out.get("residual_midspan_drift", "")
        row["peak_wall_core_strain"] = out.get("peak_wall_core_strain", "")
        row["peak_col_core_strain"] = out.get("peak_col_core_strain", "")
        row["peak_wall_steel_strain"] = out.get("peak_wall_steel_strain", "")
        row["peak_col_steel_strain"] = out.get("peak_col_steel_strain", "")
        t_modes = out.get("T_s") or []
        if t_modes:
            row["T1_s"] = t_modes[0]
            row["T2_s"] = t_modes[1] if len(t_modes) > 1 else ""
            row["T3_s"] = t_modes[2] if len(t_modes) > 2 else ""
    except Exception as exc:  # a failed build still has to be logged
        row["convergence_test"] = f"exception: {exc}"
        row["traceback"] = traceback.format_exc()
    return row


def _worker_count() -> int:
    """At most six processes, and not more than the machine exposes.

    One OpenSees analysis per process. Extra processes were oversubscribing
    the same cores and stretching every record.
    """
    cores = os.cpu_count() or 4
    return max(1, min(MAX_WORKERS, cores))


def _archetype_weight(arch) -> float:
    reference = 6 * (12 + 1)
    return (arch.n_storey * (arch.n_bay + 1)) / reference


def _done_keys() -> set[tuple]:
    if not JOURNAL.exists():
        return set()
    done = set()
    with JOURNAL.open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            done.add((
                row["archetype"],
                float(row["intensity_ag"]),
                int(float(row["gm_id"])),
                row["diaphragm_model"],
            ))
    return done


def _append(row: dict, handle, writer) -> None:
    writer.writerow({key: row.get(key, "") for key in JOURNAL_FIELDS})
    handle.flush()
    os.fsync(handle.fileno())
    if row.get("traceback"):
        with FAILURES.open("a", encoding="utf-8") as log:
            log.write(
                f"{row['archetype']} ag={row['intensity_ag']} gm={row['gm_id']} "
                f"{row['diaphragm_model']}\n{row['traceback']}\n"
            )


def _write_modal(modal: dict) -> None:
    fields = (
        "archetype", "L_m", "B_m", "L_over_B", "n_storeys", "Tw_s", "Td_s",
        "alpha", "Td_over_Tw", "Lp_column_m", "Lp_wall_m", "K_d_N_per_m", "K_w_N_per_m",
    )
    with MODAL.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for name, row in modal.items():
            writer.writerow({
                "archetype": name,
                "L_m": row["L_m"],
                "B_m": row["B_m"],
                "L_over_B": row["L_over_B"],
                "n_storeys": row["n_storey"],
                "Tw_s": row["T_w_s"],
                "Td_s": row["T_d_s"],
                "alpha": row["alpha"],
                "Td_over_Tw": row["T_d_s"] / row["T_w_s"],
                "Lp_column_m": row["Lp_column_m"],
                "Lp_wall_m": row["Lp_wall_m"],
                "K_d_N_per_m": row["K_d_N_per_m"],
                "K_w_N_per_m": row["K_w_N_per_m"],
            })


def _benchmark(suite: list[dict]) -> dict:
    from partC_building.wall_frame_nltha import worker

    record = min(suite, key=lambda row: len(row["accel_g"]))
    started = time.perf_counter()
    out = worker({
        "name": BENCH_NAME,
        "variant": BENCH_MODEL,
        "accel_g": record["accel_g"],
        "dt": float(record["dt"]),
    })
    elapsed = time.perf_counter() - started
    steps = int(out.get("n_steps") or 0)
    if steps < 1 or not out.get("converged"):
        raise RuntimeError(f"benchmark did not converge: {out.get('convergence_test')}")
    return {
        "archetype": BENCH_NAME,
        "model": BENCH_MODEL,
        "gm_id": int(record["suite_index"]),
        "npts": len(record["accel_g"]),
        "dt_s": float(record["dt"]),
        "elapsed_s": elapsed,
        "n_steps": steps,
        "seconds_per_step": elapsed / steps,
        "converged": True,
        "max_unbalance_disp": out["max_unbalance"],
    }


def _plan(suite, arches, modal, bench: dict, workers: int) -> dict:
    steps = sum((len(row["accel_g"]) - 1) * float(row["dt"]) / 0.02 for row in suite)
    rate = bench["seconds_per_step"]
    weights = {arch.name: _archetype_weight(arch) for arch in arches}
    def seconds(names: list[str]) -> float:
        return rate * steps * len(MODELS) * sum(weights[name] for name in names) / workers
    full_mce = seconds([arch.name for arch in arches])
    bounding = [name for name in BOUNDING]
    # The published matrix is the 220-run bounding MCE, not every archetype.
    use_full = False
    mce_names = bounding
    return {
        "workers": workers,
        "benchmark": bench,
        "weight_vs_dual_L4_6s": weights,
        "estimated_dbe_s": seconds([arch.name for arch in arches]),
        "estimated_mce_full_s": full_mce,
        "estimated_mce_bounding_s": seconds(bounding),
        "mce_limit_s": MCE_LIMIT_S,
        "mce_scope": "all_7" if use_full else "bounding_4",
        "mce_archetypes": mce_names,
        "reason": (
            "ag = 0.35 g is the four bounding archetypes "
            "(bare_3s, dual_L2_3s, dual_L4_3s, dual_L4_6s); "
            f"estimated full MCE wall time is {full_mce:.0f} s"
        ),
    }


def _specs(arches, modal, suite, plan) -> list[dict]:
    order = {arch.name: index for index, arch in enumerate(arches)}
    mce = set(plan["mce_archetypes"])
    specs = []
    for intensity in (0.25, 0.35):
        for arch in arches:
            if intensity == 0.35 and arch.name not in mce:
                continue
            pair = modal[arch.name]
            for gm_index, record in enumerate(suite):
                for model in MODELS:
                    specs.append({
                        "archetype": arch.name,
                        "L_over_B": pair["L_over_B"],
                        "n_storeys": pair["n_storey"],
                        "intensity_ag": intensity,
                        "gm_id": int(record["suite_index"]),
                        "gm_index": gm_index,
                        "diaphragm_model": model,
                        "alpha": pair["alpha"],
                        "Td_over_Tw": pair["T_d_s"] / pair["T_w_s"],
                        "arch_order": order[arch.name],
                        "model_order": MODELS.index(model),
                    })
    return specs


def _as_float(value) -> float:
    if value is None or value == "":
        return float("nan")
    return float(value)


def _converged(row: dict) -> bool:
    return str(row["converged"]).lower() == "true"


def _write_summaries(rows: list[dict]) -> None:
    grouped: dict[tuple, list[dict]] = {}
    for row in rows:
        key = (row["archetype"], float(row["intensity_ag"]), row["diaphragm_model"])
        grouped.setdefault(key, []).append(row)
    summary_fields = [
        "archetype", "intensity_ag", "diaphragm_model", "n_runs", "n_converged",
        "alpha", "Td_over_Tw", "L_over_B", "n_storeys",
    ]
    for edp in EDPS:
        for stat in ("median", "mean", "p16", "p84", "max"):
            summary_fields.append(f"{edp}_{stat}")
    with SUMMARY.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=summary_fields)
        writer.writeheader()
        for key in sorted(grouped, key=lambda item: (item[1], item[0], MODELS.index(item[2]))):
            group = grouped[key]
            ok = [row for row in group if _converged(row)]
            base = ok[0] if ok else group[0]
            out = {
                "archetype": key[0],
                "intensity_ag": key[1],
                "diaphragm_model": key[2],
                "n_runs": len(group),
                "n_converged": len(ok),
                "alpha": base["alpha"],
                "Td_over_Tw": base["Td_over_Tw"],
                "L_over_B": base["L_over_B"],
                "n_storeys": base["n_storeys"],
            }
            for edp in EDPS:
                values = np.array([_as_float(row[edp]) for row in ok], dtype=float)
                values = values[np.isfinite(values)]
                if values.size == 0:
                    stats = {name: "" for name in ("median", "mean", "p16", "p84", "max")}
                else:
                    stats = {
                        "median": float(np.median(values)),
                        "mean": float(np.mean(values)),
                        "p16": float(np.percentile(values, 16)),
                        "p84": float(np.percentile(values, 84)),
                        "max": float(np.max(values)),
                    }
                for name, value in stats.items():
                    out[f"{edp}_{name}"] = value
            writer.writerow(out)
    _write_errors(rows)


def _write_errors(rows: list[dict]) -> None:
    from scipy.stats import wilcoxon

    index = {}
    for row in rows:
        if not _converged(row):
            continue
        key = (row["archetype"], float(row["intensity_ag"]), int(float(row["gm_id"])), row["diaphragm_model"])
        index[key] = row
    rng = np.random.default_rng(11)
    fields = [
        "archetype", "intensity_ag", "diaphragm_model", "reference", "edp",
        "n_pairs", "median_pct", "mean_pct", "min_pct", "max_pct",
        "boot_low_pct", "boot_high_pct", "wilcoxon_statistic", "wilcoxon_p",
    ]
    with ERRORS.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        archetypes = sorted({row["archetype"] for row in rows})
        intensities = sorted({float(row["intensity_ag"]) for row in rows})
        gm_ids = sorted({int(float(row["gm_id"])) for row in rows})
        for archetype in archetypes:
            for intensity in intensities:
                for model in COMPARED:
                    for source_name, edp_name in ERROR_EDPS:
                        for reference in ("s8r_uncracked", "s8r_cracked"):
                            if model == reference:
                                continue
                            diffs = []
                            pcts = []
                            for gm_id in gm_ids:
                                left = index.get((archetype, intensity, gm_id, model))
                                right = index.get((archetype, intensity, gm_id, reference))
                                if left is None or right is None:
                                    continue
                                a = _as_float(left[source_name])
                                b = _as_float(right[source_name])
                                if not np.isfinite(a) or not np.isfinite(b) or b == 0.0:
                                    continue
                                diffs.append(a - b)
                                pcts.append((a - b) / abs(b) * 100.0)
                            if not pcts:
                                continue
                            values = np.asarray(pcts, dtype=float)
                            samples = rng.choice(values, size=(10000, values.size), replace=True)
                            medians = np.median(samples, axis=1)
                            low, high = np.quantile(medians, [0.025, 0.975])
                            stat = ""
                            p_value = ""
                            paired = np.asarray(diffs, dtype=float)
                            if np.any(paired != 0.0):
                                try:
                                    try:
                                        result = wilcoxon(
                                            paired, zero_method="wilcox", alternative="two-sided", method="auto",
                                        )
                                    except TypeError:
                                        result = wilcoxon(paired, zero_method="wilcox", alternative="two-sided")
                                    stat = float(result.statistic)
                                    p_value = float(result.pvalue)
                                except ValueError:
                                    stat = ""
                                    p_value = ""
                            writer.writerow({
                                "archetype": archetype,
                                "intensity_ag": intensity,
                                "diaphragm_model": model,
                                "reference": reference,
                                "edp": edp_name,
                                "n_pairs": int(values.size),
                                "median_pct": float(np.median(values)),
                                "mean_pct": float(np.mean(values)),
                                "min_pct": float(np.min(values)),
                                "max_pct": float(np.max(values)),
                                "boot_low_pct": float(low),
                                "boot_high_pct": float(high),
                                "wilcoxon_statistic": stat,
                                "wilcoxon_p": p_value,
                            })


def _write_periods(rows: list[dict]) -> None:
    seen = {}
    for row in rows:
        if not _converged(row) or "T1_s" not in row or row["T1_s"] == "":
            continue
        key = (row["archetype"], row["diaphragm_model"])
        seen.setdefault(key, row)
    with PERIODS.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=("archetype", "diaphragm_model", "T1_s", "T2_s", "T3_s"))
        writer.writeheader()
        for key in sorted(seen):
            row = seen[key]
            writer.writerow({
                "archetype": row["archetype"],
                "diaphragm_model": row["diaphragm_model"],
                "T1_s": row["T1_s"],
                "T2_s": row.get("T2_s", ""),
                "T3_s": row.get("T3_s", ""),
            })


def _modal_from_disk() -> dict:
    modal = {}
    with MODAL.open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            modal[row["archetype"]] = {
                "L_over_B": float(row["L_over_B"]),
                "n_storey": int(float(row["n_storeys"])),
                "alpha": float(row["alpha"]),
                "T_d_s": float(row["Td_s"]),
                "T_w_s": float(row["Tw_s"]),
            }
    return modal


def _silence_stdio() -> None:
    """OpenSees writes C warnings on the process fds. Drop them in the worker."""
    sys.stdout.flush()
    sys.stderr.flush()
    devnull = os.open(os.devnull, os.O_WRONLY)
    os.dup2(devnull, 1)
    os.dup2(devnull, 2)
    os.close(devnull)


def _child(spec: dict, conn) -> None:
    _silence_stdio()
    try:
        _init_pool()
        row = _task(spec)
    except Exception as exc:
        row = _blank(spec)
        row["convergence_test"] = f"exception: {exc}"
        row["traceback"] = traceback.format_exc()
    conn.send(row)
    conn.close()


def _collect(slot: dict, timed_out: bool) -> dict:
    proc = slot["proc"]
    parent = slot["parent"]
    if timed_out:
        proc.terminate()
        proc.join(15)
        if proc.is_alive():
            proc.kill()
            proc.join(5)
        parent.close()
        row = _blank(slot["spec"])
        row["convergence_test"] = f"timeout {TIMEOUT_S:.0f}s"
        return row
    row = None
    try:
        if parent.poll(5):
            row = parent.recv()
    except (EOFError, OSError):
        row = None
    finally:
        parent.close()
    if not isinstance(row, dict):
        row = _blank(slot["spec"])
        row["convergence_test"] = f"worker exit {proc.exitcode}"
    return row


def _run_pending(pending: list[dict], workers: int, handle, writer) -> None:
    import multiprocessing as mp

    ctx = mp.get_context("spawn")
    queue = list(pending)
    slots = []

    def launch() -> None:
        if not queue or len(slots) >= workers:
            return
        spec = queue.pop(0)
        parent, child = ctx.Pipe(duplex=False)
        proc = ctx.Process(target=_child, args=(spec, child))
        proc.start()
        child.close()
        slots.append({
            "proc": proc,
            "parent": parent,
            "spec": spec,
            "t0": time.perf_counter(),
        })

    for _ in range(min(workers, len(queue))):
        launch()
    finished = 0
    total = len(pending)
    while slots:
        time.sleep(0.25)
        running = []
        completed = False
        for slot in slots:
            alive = slot["proc"].is_alive()
            if alive and (time.perf_counter() - slot["t0"]) < TIMEOUT_S:
                running.append(slot)
                continue
            row = _collect(slot, timed_out=alive)
            _append(row, handle, writer)
            finished += 1
            completed = True
            print(
                f"finished {finished}/{total} "
                f"{row['archetype']} ag={row['intensity_ag']} "
                f"gm={row['gm_id']} {row['diaphragm_model']} {row['converged']} "
                f"{row.get('convergence_test', '')}",
                flush=True,
            )
        slots = running
        if completed:
            while len(slots) < workers and queue:
                launch()


def _finalize(plan: dict) -> None:
    with JOURNAL.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    rows.sort(key=lambda row: (
        float(row["intensity_ag"]),
        row["archetype"],
        int(float(row["gm_id"])),
        MODELS.index(row["diaphragm_model"]),
    ))
    with MATRIX.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    failures = [row for row in rows if row.get("traceback")]
    if failures:
        with FAILURES.open("w", encoding="utf-8") as handle:
            for row in failures:
                handle.write(f"{row['archetype']} ag={row['intensity_ag']} gm={row['gm_id']} {row['diaphragm_model']}\n")
                handle.write(row["traceback"])
                handle.write("\n")
    elif FAILURES.exists():
        FAILURES.unlink()
    _write_summaries(rows)
    _write_periods(rows)
    converged = sum(1 for row in rows if _converged(row))
    strains = []
    for row in rows:
        if not _converged(row):
            continue
        for key in ("peak_wall_core_strain", "peak_col_core_strain"):
            value = _as_float(row[key])
            if np.isfinite(value):
                strains.append(value)
    plan["n_runs"] = len(rows)
    plan["n_converged"] = converged
    plan["min_core_strain"] = float(min(strains)) if strains else None
    plan["max_core_strain"] = float(max(strains)) if strains else None
    COVERAGE.write_text(json.dumps(plan, indent=2), encoding="utf-8")
    print(
        f"matrix {converged}/{len(rows)} converged, "
        f"most compressive core strain {plan['min_core_strain']}",
        flush=True,
    )


def main() -> None:
    import multiprocessing as mp

    mp.freeze_support()
    from partC_building.ground_motions import load_suite
    from partC_building.wall_frame_nltha import archetypes, modal_pair

    RESULTS.mkdir(exist_ok=True)
    suite = load_suite()
    arches = archetypes()
    workers = _worker_count()
    resume = JOURNAL.exists() and COVERAGE.exists() and MODAL.exists()
    if resume:
        plan = json.loads(COVERAGE.read_text(encoding="utf-8"))
        modal = _modal_from_disk()
        print(
            f"resume from journal, workers {workers}, timeout {TIMEOUT_S:.0f} s, "
            "finished NLTHA runs are not repeated",
            flush=True,
        )
    else:
        print("benchmark dual_L4_6s", flush=True)
        bench = _benchmark(suite)
        print(
            f"benchmark {bench['elapsed_s']:.3f} s, {bench['n_steps']} steps, "
            f"{bench['seconds_per_step']:.6f} s/step, gm {bench['gm_id']}",
            flush=True,
        )
        modal = {arch.name: modal_pair(arch) for arch in arches}
        _write_modal(modal)
        plan = _plan(suite, arches, modal, bench, workers)
        print(plan["reason"], flush=True)
        print(
            f"workers {workers}, estimated DBE {plan['estimated_dbe_s']:.0f} s, "
            f"full MCE {plan['estimated_mce_full_s']:.0f} s, "
            f"bounding MCE {plan['estimated_mce_bounding_s']:.0f} s",
            flush=True,
        )
        COVERAGE.write_text(json.dumps(plan, indent=2), encoding="utf-8")
    plan["resume_workers"] = workers
    plan["run_timeout_s"] = TIMEOUT_S
    specs = _specs(arches, modal, suite, plan)
    done = _done_keys()
    pending = []
    for spec in specs:
        key = (spec["archetype"], float(spec["intensity_ag"]), int(spec["gm_id"]), spec["diaphragm_model"])
        if key not in done:
            pending.append(spec)
    print(f"pending {len(pending)} of {len(specs)}", flush=True)
    new_file = not JOURNAL.exists()
    if new_file and FAILURES.exists():
        FAILURES.unlink()
    with JOURNAL.open("a", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=JOURNAL_FIELDS, extrasaction="ignore")
        if new_file:
            writer.writeheader()
        if pending:
            _run_pending(pending, workers, handle, writer)
    _finalize(plan)
    from partC_building.error_law import fit
    fit()


if __name__ == "__main__":
    main()
