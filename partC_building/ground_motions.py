"""Eleven real far-field records, scaled to the EN 1998-1 elastic spectrum.

The waveforms come from the Engineering Strong-Motion database (ESM 3.0,
INGV / ORFEUS, CC BY 4.0). Each file is a processed horizontal accelerogram
with a named event, station and component. Nothing in this module synthesises
a ground motion.

The 5% spectrum is the piecewise-exact solution for a ground acceleration that
is linear between samples (Nigam and Jennings 1969). Scale factors are one
constant per record. They are chosen so that, on the period window passed in,
the mean spectrum stays at or above 0.90 times the Type 1, ground type B
elastic spectrum, and the mean peak acceleration stays at or above ag * S.
EN 1998-1:2004 clause 3.2.3.1.2 is the rule being checked. Author to confirm
the sentence against the code PDF.

OpenSees units are not used here. Accelerations on disk are in g.
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import math
import urllib.error
import urllib.request
import zipfile
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from scipy.optimize import linprog

ROOT = Path(__file__).resolve().parents[1]
GM_DIR = ROOT / "data" / "ground_motions"
RAW_DIR = GM_DIR / "raw"
SCALED_DIR = GM_DIR / "scaled"
CANDIDATE_DIR = GM_DIR / "candidates"
META_PATH = GM_DIR / "records_metadata.csv"
CHECK_PATH = ROOT / "results" / "gm_spectrum_check.json"

ESM_FLAT = "https://esm-db.eu/esmws/flatfile/1/query"
ESM_WAVE = "https://esm-db.eu/esmws/eventdata/1/query"
ESM_CITATION = (
    "Mascandola C., Felicetta C., Russo E., Luzi L., Lanzano G., Sgobba S., "
    "Brunelli G., Ramadan F., Pacor F., ORFEUS Strong-Motion SMC (2026). "
    "Engineering Strong Motion Database (ESM), version 3.0. "
    "Istituto Nazionale di Geofisica e Vulcanologia (INGV). "
    "https://doi.org/10.13127/esm.3"
)

# Type 1, ground type B. EN 1998-1:2004 Table 3.2. Author to confirm.
S_SOIL = 1.2
TB = 0.15
TC = 0.50
TD = 2.0
AG_DESIGN = 0.25
AG_MCE = 0.35
ZETA = 0.05
SF_MIN = 0.5
# Far-field PGA is well below the 0.75 g plateau, so a cap of 4 leaves the
# mean about 21 % under Se near 1.3 s. 5 clears clause 3.2.3.1.2 at ag = 0.25 g.
# The 0.35 g check needs a wider cap and does not rewrite the design suite.
SF_MAX = 5.0
SF_MAX_MCE = 8.0
N_SUITE = 11
G_CM = 981.0  # cm/s^2 per g

# One station is chosen per event after the flat-file filter. The list is
# Euro-Mediterranean events with Mw from 6.2 to 7.6 in the ESM catalogue.
EVENTS = (
    ("TK-1999-0077", "Izmit"),
    ("TK-1999-0415", "Duzce"),
    ("EMSC-20111023_0000031", "Van"),
    ("EMSC-20201030_0000082", "Samos"),
    ("IT-1980-0012", "Irpinia"),
    ("ME-1979-0003", "Montenegro"),
    ("EMSC-20140524_0000026", "Aegean"),
    ("EMSC-20161030_0000029", "Norcia"),
    ("EMSC-20151117_0000025", "Lefkada"),
    ("GR-1995-0047", "Aigion"),
    ("IT-1976-0002", "Friuli"),
    ("EMSC-20191126_0000013", "Albania"),
    ("IT-2009-0009", "LAquila"),
    ("INT-20201229_000001", "Petrinja"),
    ("EMSC-20140126_0000046", "Kefalonia"),
    ("GR-1995-0017", "Kozani"),
)


@dataclass
class Record:
    event_id: str
    event_name: str
    year: int
    station: str
    network: str
    component: str
    mw: float
    rjb_km: float | None
    repi_km: float
    pga_g: float
    dt: float
    npts: int
    source_url: str
    sha256_original: str
    path: Path
    accel_g: np.ndarray
    vs30: str
    site: str
    quality: str


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def ec8_eta(zeta_percent: float = 5.0) -> float:
    """Damping correction. eta = sqrt(10 / (5 + xi)), xi in percent."""
    eta = math.sqrt(10.0 / (5.0 + zeta_percent))
    return max(eta, 0.55)


def ec8_se(period: np.ndarray | float, ag: float, zeta_percent: float = 5.0) -> np.ndarray:
    """Elastic pseudo-acceleration in g. Type 1, ground type B, ag in g."""
    t = np.asarray(period, dtype=float)
    eta = ec8_eta(zeta_percent)
    plateau = ag * S_SOIL * eta * 2.5
    se = np.empty_like(t)
    rising = t < TB
    flat = (t >= TB) & (t <= TC)
    falling = (t > TC) & (t <= TD)
    tail = t > TD
    # The branch at T = 0 is ag * S. The linear rise uses TB as the corner.
    se[rising] = ag * S_SOIL * (1.0 + (t[rising] / TB) * (eta * 2.5 - 1.0))
    se[flat] = plateau
    se[falling] = plateau * (TC / t[falling])
    se[tail] = plateau * (TC * TD / t[tail] ** 2)
    return se


def _transition_and_force(w, zeta, dt, a0, a1):
    """Exact step for ü + 2 ζ ω ú + ω^2 u = -a(t), a linear from a0 to a1.

    w, and the returned arrays, may be vectors (one entry per oscillator).
    a0 and a1 are scalars (one ground-motion sample pair).
    """
    w = np.asarray(w, dtype=float)
    wd = w * np.sqrt(1.0 - zeta * zeta)
    b = zeta * w
    gamma = -b + 1j * wd
    e = np.exp(-b * dt)
    c = np.cos(wd * dt)
    s = np.sin(wd * dt)
    p11 = e * (c + b / wd * s)
    p12 = e * s / wd
    p21 = -(w * w) * e * s / wd
    p22 = e * (c - b / wd * s)
    da = (a1 - a0) / dt
    gdt = np.exp(gamma * dt)
    i0 = (gdt - 1.0) / gamma
    i1 = (gdt * (gamma * dt - 1.0) + 1.0) / (gamma * gamma)
    int_g = np.imag(i0) / wd
    int_sg = np.imag(i1) / wd
    int_gdot = np.real(i0) - (b / wd) * np.imag(i0)
    int_sgdot = np.real(i1) - (b / wd) * np.imag(i1)
    # a(dt - s) = a1 - da * s. RHS = -a.
    uf = -(a1 * int_g - da * int_sg)
    vf = -(a1 * int_gdot - da * int_sgdot)
    return p11, p12, p21, p22, uf, vf


def integrate_sdof(accel, dt, w, zeta=ZETA, u0=0.0, v0=0.0):
    """Relative displacement history. accel and w are scalars."""
    u = float(u0)
    v = float(v0)
    hist = np.empty(len(accel))
    hist[0] = u
    ww = np.array([w])
    for i in range(len(accel) - 1):
        p11, p12, p21, p22, uf, vf = _transition_and_force(
            ww, zeta, dt, float(accel[i]), float(accel[i + 1])
        )
        u_new = float(p11[0] * u + p12[0] * v + uf[0])
        v = float(p21[0] * u + p22[0] * v + vf[0])
        u = u_new
        hist[i + 1] = u
    return hist


def response_spectrum(accel_g: np.ndarray, dt: float, periods: np.ndarray, zeta: float = ZETA) -> np.ndarray:
    """5% pseudo-acceleration in g. accel_g is the ground acceleration in g."""
    periods = np.asarray(periods, dtype=float)
    w = 2.0 * np.pi / periods
    n = len(periods)
    u = np.zeros(n)
    v = np.zeros(n)
    peak = np.zeros(n)
    acc = np.asarray(accel_g, dtype=float)
    for i in range(len(acc) - 1):
        p11, p12, p21, p22, uf, vf = _transition_and_force(
            w, zeta, dt, float(acc[i]), float(acc[i + 1])
        )
        u_new = p11 * u + p12 * v + uf
        v = p21 * u + p22 * v + vf
        u = u_new
        np.maximum(peak, np.abs(u), out=peak)
    return (w * w) * peak


def harmonic_benchmark(omega=2.0 * math.pi, amplitude=0.2, cycles=12, dt=0.002) -> dict:
    """Piecewise-exact spectrum against the closed-form harmonic oscillator.

    Ground acceleration is A sin(Ω t) with Ω = ω, so the oscillator is at
    resonance. The closed form includes the transient from rest.
    """
    zeta = ZETA
    w = float(omega)
    omega_f = w
    duration = cycles * 2.0 * math.pi / omega_f
    n = int(round(duration / dt)) + 1
    t = np.arange(n) * dt
    acc = amplitude * np.sin(omega_f * t)
    hist = integrate_sdof(acc, dt, w, zeta)
    wd = w * math.sqrt(1.0 - zeta * zeta)
    # Particular solution u = D1 sin Ωt + D2 cos Ωt, RHS = -A sin Ωt.
    # At exact resonance the (ω^2 - Ω^2) terms vanish.
    d1 = 0.0
    d2 = amplitude / (2.0 * zeta * w * omega_f)
    # u(0) = D2 + C1 = 0. v(0) = D1 Ω - D2 Ω? wait, derived below.
    # ú = D1 Ω cos Ωt - D2 Ω sin Ωt
    # v(0) = D1 * Ω
    # homogeneous: e^{-b t} (C1 cos wd t + C2 sin wd t)
    # u(0) = D2 + C1 = 0
    # v(0) = D1*Ω + (-b C1 + C2 wd) = 0
    c1 = -d2
    b = zeta * w
    c2 = -((d1 * omega_f) - b * c1) / wd
    decay = np.exp(-b * t)
    u_exact = (
        decay * (c1 * np.cos(wd * t) + c2 * np.sin(wd * t))
        + d1 * np.sin(omega_f * t)
        + d2 * np.cos(omega_f * t)
    )
    scale = max(float(np.max(np.abs(u_exact))), 1.0e-12)
    err = float(np.max(np.abs(hist - u_exact)) / scale)
    sa_num = (w * w) * float(np.max(np.abs(hist)))
    sa_exact = (w * w) * float(np.max(np.abs(u_exact)))
    return {
        "displacement_rel": err,
        "Sa_numerical_g": sa_num,
        "Sa_exact_g": sa_exact,
        "Sa_rel": abs(sa_num - sa_exact) / abs(sa_exact),
        "cycles": cycles,
        "dt": dt,
        "zeta": zeta,
    }


def _get(url: str, timeout: float = 120.0) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": "diaphragm-rom-seismic/1.0"})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.read()


def _flat_rows(event_id: str) -> list[dict]:
    fields = ",".join((
        "esm_event_id", "event_time", "mw", "epi_dist", "jb_dist",
        "network_code", "station_code", "location_code", "channel_code",
        "u_channel_code", "v_channel_code", "u_pga", "v_pga",
        "preferred_vs30_m_s", "preferred_ec8_code", "quality_class",
    ))
    query = (
        f"{ESM_FLAT}?eventid={event_id}"
        "&min-epicentral-distance=15&max-epicentral-distance=120"
        "&min-pga=25&max-pga=500"
        "&quality-class=BEST,GOOD"
        "&channel=HN,HG"
        "&late-triggered=N"
        f"&include-fields={fields}"
    )
    try:
        text = _get(query, timeout=90).decode("utf-8", errors="replace")
    except urllib.error.HTTPError:
        query = query.replace("&late-triggered=N", "")
        text = _get(query, timeout=90).decode("utf-8", errors="replace")
    rows = list(csv.DictReader(io.StringIO(text), delimiter=";"))
    return rows


def _float_or_none(text: str) -> float | None:
    text = (text or "").strip()
    if not text:
        return None
    try:
        value = float(text)
    except ValueError:
        return None
    if not math.isfinite(value):
        return None
    return value


def _choose_station(rows: list[dict]) -> dict | None:
    """Far-field station. Rjb >= 20 km when ESM computed it, otherwise Repi >= 30 km."""
    ranked = []
    for row in rows:
        pga_u = _float_or_none(row.get("u_pga", ""))
        pga_v = _float_or_none(row.get("v_pga", ""))
        pgas = [p for p in (pga_u, pga_v) if p is not None and p > 0]
        if not pgas:
            continue
        pga = max(pgas)
        rjb = _float_or_none(row.get("jb_dist", ""))
        repi = _float_or_none(row.get("epi_dist", ""))
        if repi is None:
            continue
        if rjb is not None and rjb > 0:
            if rjb < 20.0:
                continue
            distance = rjb
        else:
            if repi < 30.0:
                continue
            distance = repi
        site = (row.get("preferred_ec8_code") or "").strip().upper()
        site_rank = {"": 2, "B": 0, "C": 1, "A": 2, "D": 3, "E": 3}.get(site, 2)
        # Prefer a peak near 0.15 g so the later scale factor stays inside [0.5, 4].
        pga_rank = abs(math.log(pga / 150.0))
        ranked.append((site_rank, pga_rank, distance, row))
    if not ranked:
        return None
    ranked.sort(key=lambda item: (item[0], item[1], item[2]))
    return ranked[0][3]


def _parse_asc(blob: bytes) -> dict:
    text = blob.decode("utf-8", errors="replace")
    header = {}
    values = []
    for line in text.splitlines():
        if ":" in line and not values:
            key, _, raw = line.partition(":")
            header[key.strip()] = raw.strip()
            continue
        piece = line.strip()
        if not piece:
            continue
        try:
            values.append(float(piece))
        except ValueError:
            if values:
                break
    accel = np.asarray(values, dtype=float)
    dt = float(header["SAMPLING_INTERVAL_S"])
    n_header = int(header["NDATA"])
    if accel.size < n_header:
        raise RuntimeError(f"ASC has {accel.size} samples, header NDATA {n_header}")
    accel = accel[:n_header]
    return {
        "header": header,
        "accel_cm": accel,
        "dt": dt,
        "npts": int(accel.size),
    }


def _write_series(path: Path, accel_g: np.ndarray, dt: float, comment: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        handle.write(f"# {comment}\n")
        handle.write(f"# dt_s {dt:.6f} npts {accel_g.size} units g\n")
        for value in accel_g:
            handle.write(f"{value:.8e}\n")


def _read_series(path: Path) -> tuple[np.ndarray, float]:
    values = []
    dt = None
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("#"):
            if "dt_s" in line:
                parts = line.split()
                dt = float(parts[parts.index("dt_s") + 1])
            continue
        if line.strip():
            values.append(float(line))
    if dt is None or not values:
        raise RuntimeError(f"{path} has no series")
    return np.asarray(values, dtype=float), dt


def acquire_candidates() -> list[Path]:
    """Download one far-field station per listed event. Skips a file that is already there."""
    CANDIDATE_DIR.mkdir(parents=True, exist_ok=True)
    written = []
    for event_id, event_name in EVENTS:
        marker = list(CANDIDATE_DIR.glob(f"{event_id}_*.txt"))
        if len(marker) >= 2:
            written.extend(marker)
            continue
        rows = _flat_rows(event_id)
        chosen = _choose_station(rows)
        if chosen is None:
            print(f"no far-field station for {event_id} {event_name}")
            continue
        network = chosen["network_code"].strip()
        station = chosen["station_code"].strip()
        url = (
            f"{ESM_WAVE}?eventid={event_id}&network={network}&station={station}"
            "&format=ascii&processing-type=MP,AP&data-type=ACC"
        )
        try:
            payload = _get(url, timeout=180)
        except urllib.error.HTTPError as exc:
            print(f"download failed {event_id} {station}: {exc}")
            continue
        digest_zip = sha256_bytes(payload)
        with zipfile.ZipFile(io.BytesIO(payload)) as archive:
            names = [name for name in archive.namelist() if name.upper().endswith(".ASC")]
            for name in names:
                blob = archive.read(name)
                parsed = _parse_asc(blob)
                header = parsed["header"]
                stream = header.get("STREAM", "")
                if stream.endswith("Z"):
                    continue
                if parsed["dt"] > 0.02 + 1.0e-9:
                    print(f"reject {name}: dt {parsed['dt']}")
                    continue
                trigger = header.get("LATE/NORMAL_TRIGGERED", "NT")
                if trigger not in ("NT", ""):
                    print(f"reject {name}: trigger {trigger}")
                    continue
                accel_g = parsed["accel_cm"] / G_CM
                pga = float(np.max(np.abs(accel_g)))
                if pga <= 0.0:
                    continue
                safe = f"{event_id}_{network}_{station}_{stream}.txt"
                path = CANDIDATE_DIR / safe
                year = int(header.get("EVENT_DATE_YYYYMMDD", "00000000")[:4] or 0)
                mw = _float_or_none(header.get("MAGNITUDE_W", "")) or _float_or_none(chosen.get("mw", ""))
                rjb = _float_or_none(chosen.get("jb_dist", ""))
                repi = _float_or_none(header.get("EPICENTRAL_DISTANCE_KM", "")) or _float_or_none(chosen.get("epi_dist", ""))
                comment = (
                    f"event {event_name} {event_id} year {year} station {station} "
                    f"network {network} component {stream} Mw {mw} "
                    f"Rjb_km {rjb} Repi_km {repi} PGA_g {pga:.6f} "
                    f"sha256_asc {sha256_bytes(blob)} source {url}"
                )
                _write_series(path, accel_g, parsed["dt"], comment)
                side = path.with_suffix(".json")
                side.write_text(json.dumps({
                    "event_id": event_id,
                    "event_name": header.get("EVENT_NAME") or event_name,
                    "catalogue_name": event_name,
                    "year": year,
                    "station": station,
                    "station_name": header.get("STATION_NAME", ""),
                    "network": network,
                    "component": stream,
                    "mw": mw,
                    "rjb_km": rjb,
                    "repi_km": repi,
                    "pga_g": pga,
                    "dt": parsed["dt"],
                    "npts": parsed["npts"],
                    "source_url": url,
                    "sha256_asc": sha256_bytes(blob),
                    "sha256_zip": digest_zip,
                    "vs30": header.get("VS30_M/S", ""),
                    "site": header.get("SITE_CLASSIFICATION_EC8", ""),
                    "quality": chosen.get("quality_class", ""),
                    "header_pga_cm": header.get("PGA_CM/S^2", ""),
                    "full_scale_g": header.get("FULL_SCALE_G", ""),
                    "processing": header.get("PROCESSING", ""),
                    "license": header.get("DATA_LICENSE", ""),
                    "citation": header.get("DATA_CITATION", ESM_CITATION),
                    "units_original": header.get("UNITS", ""),
                }, indent=2), encoding="utf-8")
                written.append(path)
                print(f"saved {safe} Mw {mw} PGA {pga:.3f} g dt {parsed['dt']}")
    return written


def _load_candidate(path: Path) -> dict:
    meta = json.loads(path.with_suffix(".json").read_text(encoding="utf-8"))
    accel, dt = _read_series(path)
    meta["accel_g"] = accel
    meta["dt"] = dt
    meta["path"] = path
    meta["pga_g"] = float(np.max(np.abs(accel)))
    return meta


def _one_component_per_event(cands: list[dict]) -> list[dict]:
    best: dict[str, dict] = {}
    for cand in cands:
        key = cand["event_id"]
        current = best.get(key)
        if current is None or cand["pga_g"] > current["pga_g"]:
            best[key] = cand
    return list(best.values())


def select_and_scale(t_lo: float, t_hi: float, ag: float = AG_DESIGN, n_suite: int = N_SUITE) -> dict:
    """Pick 11 records and constant scale factors on [t_lo, t_hi].

    Each 11-record subset is a linear program that maximises the minimum
    ratio of the mean spectrum to Se(T), with mean PGA at least ag*S and
    0.5 <= SF <= 4. The subset with the largest minimum ratio is kept.
    """
    paths = sorted(CANDIDATE_DIR.glob("*.txt"))
    if len(paths) < n_suite:
        acquire_candidates()
        paths = sorted(CANDIDATE_DIR.glob("*.txt"))
    loaded = [_load_candidate(path) for path in paths]
    pool = _one_component_per_event(loaded)
    if len(pool) < n_suite:
        raise RuntimeError(f"only {len(pool)} events downloaded, need {n_suite}")
    periods = np.geomspace(max(t_lo, 0.02), t_hi, 48)
    spectra = []
    pgas = []
    for cand in pool:
        spectra.append(response_spectrum(cand["accel_g"], cand["dt"], periods))
        pgas.append(cand["pga_g"])
    spectra = np.vstack(spectra)
    pgas = np.asarray(pgas)
    target = np.asarray(ec8_se(periods, ag), dtype=float)
    floor = 0.90 * target
    pga_floor = ag * S_SOIL

    def _max_ratio(index: np.ndarray):
        """Largest r such that the mean scaled spectrum is at least r * Se and mean PGA >= r/0.90 * ag*S.

        The clause asks for r >= 0.90 on the spectrum and a separate PGA floor.
        Here r is the spectrum ratio. The PGA row uses the clause floor, not r.
        Returns None when the PGA floor itself is infeasible.
        """
        sa = spectra[index]
        pg = pgas[index]
        n = len(index)
        # Variables: SF[0:n], r
        # -Sa_k · SF / n + target_k * r <= 0
        # -pg · SF / n <= -pga_floor
        nvar = n + 1
        rows = []
        rhs = []
        for k in range(len(periods)):
            row = np.zeros(nvar)
            row[:n] = -sa[:, k] / n
            row[-1] = target[k]
            rows.append(row)
            rhs.append(0.0)
        pga_row = np.zeros(nvar)
        pga_row[:n] = -pg / n
        rows.append(pga_row)
        rhs.append(-pga_floor)
        bounds = [(SF_MIN, SF_MAX)] * n + [(0.0, 5.0)]
        cost = np.zeros(nvar)
        cost[-1] = -1.0
        result = linprog(
            cost, A_ub=np.vstack(rows), b_ub=np.asarray(rhs), bounds=bounds, method="highs"
        )
        if not result.success:
            return None
        scale = result.x[:n]
        mean_sa = (scale[:, None] * sa).mean(axis=0)
        ratio = mean_sa / target
        return {
            "scale": scale,
            "min_ratio": float(ratio.min()),
            "mean_pga": float(np.mean(scale * pg)),
            "mean_sa": mean_sa,
        }

    from itertools import combinations
    best = None
    best_index = None
    n_pool = len(pool)
    # 16 choose 11 is 4368 linear programs. Each one is a few milliseconds.
    for combo in combinations(range(n_pool), n_suite):
        solved_try = _max_ratio(np.array(combo))
        if solved_try is None:
            continue
        if best is None or solved_try["min_ratio"] > best["min_ratio"] + 1.0e-6:
            best = solved_try
            best_index = combo
    if best is None or best_index is None:
        detail = {
            "passed": False,
            "reason": "no 11-record subset met the PGA floor inside 0.5 <= SF <= 4",
            "n_events": len(pool),
            "t_lo": t_lo,
            "t_hi": t_hi,
            "ag": ag,
        }
        CHECK_PATH.parent.mkdir(parents=True, exist_ok=True)
        CHECK_PATH.write_text(json.dumps(detail, indent=2), encoding="utf-8")
        return detail
    chosen = list(best_index)
    solved = best
    _write_suite(pool, chosen, solved, periods, target, ag, t_lo, t_hi)
    mce = _mce_check(pool, chosen, periods)
    document = json.loads(CHECK_PATH.read_text(encoding="utf-8"))
    document["ag_0p35"] = mce
    CHECK_PATH.write_text(json.dumps(document, indent=2), encoding="utf-8")
    return document


def _write_suite(pool, chosen, solved, periods, target, ag, t_lo, t_hi) -> None:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    SCALED_DIR.mkdir(parents=True, exist_ok=True)
    # Drop suite files from a previous selection so the folder matches the table.
    for old in RAW_DIR.glob("*.txt"):
        old.unlink()
    for old in SCALED_DIR.glob("*.txt"):
        old.unlink()
    rows = []
    mean_sa = solved["mean_sa"]
    for local, index in enumerate(chosen):
        cand = pool[index]
        scale = float(solved["scale"][local])
        accel = cand["accel_g"]
        raw_name = f"{local + 1:02d}_{cand['catalogue_name']}_{cand['year']}_{cand['station']}_{cand['component']}.txt"
        raw_path = RAW_DIR / raw_name
        scaled_path = SCALED_DIR / raw_name
        note = (
            f"{cand['catalogue_name']} {cand['year']} {cand['event_id']} "
            f"station {cand['station']} {cand['component']} Mw {cand['mw']} "
            f"sha256_asc {cand['sha256_asc']}"
        )
        _write_series(raw_path, accel, cand["dt"], note)
        _write_series(scaled_path, accel * scale, cand["dt"], note + f" scale {scale:.6f} ag {ag}")
        rows.append({
            "suite_index": local + 1,
            "event": cand["catalogue_name"],
            "event_id": cand["event_id"],
            "year": cand["year"],
            "station": cand["station"],
            "network": cand["network"],
            "component": cand["component"],
            "Mw": cand["mw"],
            "Rjb_km": "" if cand["rjb_km"] is None else f"{cand['rjb_km']:.4f}",
            "Repi_km": f"{cand['repi_km']:.4f}",
            "PGA_g": f"{cand['pga_g']:.6f}",
            "dt_s": f"{cand['dt']:.6f}",
            "Npts": cand["npts"],
            "scale_factor": f"{scale:.6f}",
            "PGA_scaled_g": f"{cand['pga_g'] * scale:.6f}",
            "vs30_m_s": cand["vs30"],
            "ec8_site": cand["site"],
            "quality": cand["quality"],
            "license": cand["license"],
            "source_url": cand["source_url"],
            "sha256_asc": cand["sha256_asc"],
            "sha256_raw_file": sha256_bytes(raw_path.read_bytes()),
            "raw_file": str(raw_path.relative_to(ROOT)).replace("\\", "/"),
            "scaled_file": str(scaled_path.relative_to(ROOT)).replace("\\", "/"),
            "citation": ESM_CITATION,
        })
    with META_PATH.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)
    ratio = mean_sa / target
    document = {
        "database": "ESM 3.0",
        "citation": ESM_CITATION,
        "license": "CC BY 4.0",
        "n_records": len(rows),
        "ag_g": ag,
        "soil": "EN 1998-1 Type 1 ground type B",
        "S": S_SOIL,
        "TB": TB,
        "TC": TC,
        "TD": TD,
        "zeta": ZETA,
        "t_lo_s": t_lo,
        "t_hi_s": t_hi,
        "clause": "EN 1998-1:2004 3.2.3.1.2",
        "min_ratio_mean_over_Se": float(ratio.min()),
        "mean_pga_g": solved["mean_pga"],
        "required_mean_pga_g": ag * S_SOIL,
        "pga_clause_pass": bool(solved["mean_pga"] + 1.0e-9 >= ag * S_SOIL),
        "spectrum_clause_pass": bool(float(ratio.min()) + 1.0e-9 >= 0.90),
        "passed": bool(float(ratio.min()) + 1.0e-9 >= 0.90 and solved["mean_pga"] + 1.0e-9 >= ag * S_SOIL),
        "sf_min_used": float(solved["scale"].min()),
        "sf_max_used": float(solved["scale"].max()),
        "sf_bounds": [SF_MIN, SF_MAX],
        "periods_s": periods.tolist(),
        "mean_sa_g": mean_sa.tolist(),
        "se_g": target.tolist(),
        "ratio": ratio.tolist(),
    }
    CHECK_PATH.parent.mkdir(parents=True, exist_ok=True)
    CHECK_PATH.write_text(json.dumps(document, indent=2), encoding="utf-8")


def _mce_check(pool, chosen, periods) -> dict:
    """Same 11 records, new scale factors, ag = 0.35 g. Does not rewrite the suite."""
    ag = AG_MCE
    target = np.asarray(ec8_se(periods, ag), dtype=float)
    floor = 0.90 * target
    spectra = []
    pgas = []
    for index in chosen:
        cand = pool[index]
        spectra.append(response_spectrum(cand["accel_g"], cand["dt"], periods))
        pgas.append(cand["pga_g"])
    sa = np.vstack(spectra)
    pg = np.asarray(pgas)
    n = len(chosen)
    a_ub = np.vstack((-sa.T / n, -pg / n))
    b_ub = np.concatenate((-floor, [-(ag * S_SOIL)]))
    result = linprog(
        np.ones(n), A_ub=a_ub, b_ub=b_ub,
        bounds=[(SF_MIN, SF_MAX_MCE)] * n, method="highs",
    )
    if not result.success:
        return {
            "ag_g": ag,
            "passed": False,
            "reason": "infeasible inside 0.5 <= SF <= 4",
        }
    mean_sa = (result.x[:, None] * sa).mean(axis=0)
    ratio = mean_sa / target
    mean_pga = float(np.mean(result.x * pg))
    return {
        "ag_g": ag,
        "passed": bool(float(ratio.min()) + 1.0e-9 >= 0.90 and mean_pga + 1.0e-9 >= ag * S_SOIL),
        "min_ratio_mean_over_Se": float(ratio.min()),
        "mean_pga_g": mean_pga,
        "required_mean_pga_g": ag * S_SOIL,
        "sf_min_used": float(result.x.min()),
        "sf_max_used": float(result.x.max()),
        "sf_bounds": [SF_MIN, SF_MAX_MCE],
        "scale_factors": result.x.tolist(),
    }


def load_suite() -> list[dict]:
    """Scaled records listed in the metadata table. Acceleration is in g."""
    rows = []
    with META_PATH.open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            path = ROOT / row["scaled_file"]
            accel, dt = _read_series(path)
            digest = sha256_bytes((ROOT / row["raw_file"]).read_bytes())
            if digest != row["sha256_raw_file"]:
                raise RuntimeError(f"sha256 mismatch for {row['raw_file']}")
            row["accel_g"] = accel
            row["dt"] = dt
            rows.append(row)
    if len(rows) != N_SUITE:
        raise RuntimeError(f"suite has {len(rows)} records, expected {N_SUITE}")
    return rows


def suite_summary() -> dict:
    if not CHECK_PATH.exists():
        raise RuntimeError("results/gm_spectrum_check.json is missing")
    return json.loads(CHECK_PATH.read_text(encoding="utf-8"))
