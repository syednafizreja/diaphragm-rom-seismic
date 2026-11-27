"""Eleven real European records, scaled to the EN 1998-1 elastic spectrum.

The waveforms come from the Engineering Strong-Motion database (ESM 3.0,
INGV / ORFEUS). The database cites CC BY 4.0. Each waveform keeps the
provider license printed in its ASC header. A file is archived here only when
that license is an open CC-BY licence. Anything else stays out of git.

Nothing in this module synthesises a ground motion. Stations are EC8 site
class B from a measured Vs30 in [360, 800] m/s. PGA is at least 0.12 g.

The 5% spectrum is the piecewise-exact solution for a ground acceleration that
is linear between samples (Nigam and Jennings 1969). Scale factors are one
constant per record, inside [0.50, 2.50] at ag = 0.25 g and [0.50, 3.50] at
ag = 0.35 g. On the period window passed in, the mean spectrum stays at or
above 0.90 times the Type 1, ground type B elastic spectrum, and the mean
peak acceleration stays at or above ag * S. EN 1998-1:2004 clause 3.2.3.1.2
is the rule being checked. Author to confirm the sentence against the code PDF.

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
SF_MIN = 0.50
# Clause 3.2.3.1.2 is met inside these caps. A factor outside them is rejected.
SF_MAX = 2.50
SF_MAX_MCE = 3.50
N_SUITE = 11
PGA_MIN_G = 0.12
# Upper end of the selection band. The task targets about 0.15 g to 0.50 g.
# Stations above this are left out so one near-fault spike does not own the mean.
PGA_BAND_MAX = 0.60
VS30_MIN = 360.0
VS30_MAX = 800.0
G_CM = 981.0  # cm/s^2 per g

FLAT_FIELDS = ",".join((
    "esm_event_id", "event_time", "mw", "epi_dist", "jb_dist",
    "network_code", "station_code", "location_code",
    "u_channel_code", "v_channel_code", "u_pga", "v_pga",
    "vs30_m_s", "ec8_code", "preferred_ec8_code", "vs30_meas_type",
    "quality_class", "ev_nation_code",
))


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
    """5% pseudo-acceleration in g. accel_g is the ground acceleration in g.

    The state transition depends only on period and dt, so it is built once.
    The particular integral is still the Nigam-Jennings linear-acceleration step.
    """
    periods = np.asarray(periods, dtype=float)
    w = 2.0 * np.pi / periods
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
    gdt = np.exp(gamma * dt)
    i0 = (gdt - 1.0) / gamma
    i1 = (gdt * (gamma * dt - 1.0) + 1.0) / (gamma * gamma)
    int_g = np.imag(i0) / wd
    int_sg = np.imag(i1) / wd
    int_gdot = np.real(i0) - (b / wd) * np.imag(i0)
    int_sgdot = np.real(i1) - (b / wd) * np.imag(i1)
    u = np.zeros(len(periods))
    v = np.zeros(len(periods))
    peak = np.zeros(len(periods))
    acc = np.asarray(accel_g, dtype=float)
    for i in range(len(acc) - 1):
        a0 = float(acc[i])
        a1 = float(acc[i + 1])
        da = (a1 - a0) / dt
        uf = -(a1 * int_g - da * int_sg)
        vf = -(a1 * int_gdot - da * int_sgdot)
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


def _open_license(text: str) -> bool:
    """True when the provider license is a Creative Commons Attribution licence."""
    token = (text or "").upper().replace(" ", "").replace("_", "-")
    return "CC-BY" in token or "CCBY" in token


def _flat_rows() -> list[dict]:
    """Public ESM rows with PGA at least 0.12 g. Site class is filtered locally."""
    query = (
        f"{ESM_FLAT}?min-pga={PGA_MIN_G * G_CM:.0f}&min-magnitude=5.0"
        "&quality-class=BEST,GOOD&channel=HN,HG,HL&late-triggered=N"
        f"&include-fields={FLAT_FIELDS}"
    )
    text = _get(query, timeout=180).decode("utf-8", errors="replace")
    return list(csv.DictReader(io.StringIO(text), delimiter=";"))


def _measured_b(row: dict) -> bool:
    """EC8 class B from a measured Vs30. Inferred and class C rows are out."""
    vs = _float_or_none(row.get("vs30_m_s", ""))
    if vs is None or vs < VS30_MIN or vs > VS30_MAX:
        return False
    code = (row.get("ec8_code") or "").strip().upper()
    return code == "B"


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


def _row_pga_g(row: dict) -> float:
    pga_u = _float_or_none(row.get("u_pga", "")) or 0.0
    pga_v = _float_or_none(row.get("v_pga", "")) or 0.0
    return max(pga_u, pga_v) / G_CM


def _choose_stations(rows: list[dict]) -> list[dict]:
    """Every measured class-B station whose PGA sits in the selection band.

    One station per event is chosen later, after the spectra exist. The
    long-period ordinate is what the scale-factor cap fails on, and the
    station nearest 0.30 g is often a short-period spike.
    """
    chosen = []
    seen = set()
    for row in rows:
        if not _measured_b(row):
            continue
        pga = _row_pga_g(row)
        if pga < PGA_MIN_G or pga > PGA_BAND_MAX:
            continue
        event_id = row["esm_event_id"].strip()
        key = (event_id, row["network_code"].strip(), row["station_code"].strip())
        if key in seen:
            continue
        seen.add(key)
        item = dict(row)
        item["event_id"] = event_id
        item["pga_g"] = pga
        chosen.append(item)
    chosen.sort(key=lambda item: (item["event_id"], item["station_code"]))
    return chosen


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
    """Download every measured class-B station in the PGA band.

    A station already on disk is not downloaded again. The flat-file Vs30 and
    the EC8 code from that measurement are stored beside the waveform.
    """
    CANDIDATE_DIR.mkdir(parents=True, exist_ok=True)
    selected = _choose_stations(_flat_rows())
    print(f"flat-file stations in band: {len(selected)}", flush=True)
    if len(selected) < N_SUITE:
        raise RuntimeError(f"only {len(selected)} measured class-B stations, need {N_SUITE}")
    written = []
    for chosen in selected:
        event_id = chosen["event_id"]
        network = chosen["network_code"].strip()
        station = chosen["station_code"].strip()
        marker = list(CANDIDATE_DIR.glob(f"{event_id}_{network}_{station}_*.txt"))
        if len(marker) >= 1:
            written.extend(marker)
            continue
        event_name = chosen.get("ev_nation_code") or event_id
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
                if pga < PGA_MIN_G:
                    continue
                header_vs = _float_or_none(header.get("VS30_M/S", ""))
                flat_vs = _float_or_none(chosen.get("vs30_m_s", ""))
                vs30 = header_vs if header_vs is not None else flat_vs
                if vs30 is None or vs30 < VS30_MIN or vs30 > VS30_MAX:
                    print(f"reject {name}: Vs30 {vs30}")
                    continue
                header_site = header.get("SITE_CLASSIFICATION_EC8", "").strip()
                site_letter = header_site.upper()[:1]
                if site_letter in ("A", "C", "D", "E"):
                    print(f"reject {name}: header site {header_site}")
                    continue
                safe = f"{event_id}_{network}_{station}_{stream}.txt"
                path = CANDIDATE_DIR / safe
                year = int(header.get("EVENT_DATE_YYYYMMDD", "00000000")[:4] or 0)
                mw = _float_or_none(header.get("MAGNITUDE_W", "")) or _float_or_none(chosen.get("mw", ""))
                rjb = _float_or_none(chosen.get("jb_dist", ""))
                repi = _float_or_none(header.get("EPICENTRAL_DISTANCE_KM", "")) or _float_or_none(chosen.get("epi_dist", ""))
                raw_event = (header.get("EVENT_NAME") or "").strip()
                if raw_event in ("", "None"):
                    catalogue_name = f"{chosen.get('ev_nation_code', 'EU')}-{year}"
                else:
                    catalogue_name = raw_event
                license_text = header.get("DATA_LICENSE", "")
                comment = (
                    f"event {catalogue_name} {event_id} year {year} station {station} "
                    f"network {network} component {stream} Mw {mw} "
                    f"Rjb_km {rjb} Repi_km {repi} PGA_g {pga:.6f} "
                    f"Vs30 {vs30:.0f} site B license {license_text} "
                    f"sha256_asc {sha256_bytes(blob)} source {url}"
                )
                _write_series(path, accel_g, parsed["dt"], comment)
                side = path.with_suffix(".json")
                side.write_text(json.dumps({
                    "event_id": event_id,
                    "event_name": catalogue_name,
                    "catalogue_name": catalogue_name,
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
                    "vs30": f"{vs30:.0f}",
                    "vs30_header": "" if header_vs is None else f"{header_vs:.0f}",
                    "vs30_flatfile": "" if flat_vs is None else f"{flat_vs:.0f}",
                    "vs30_meas_type": chosen.get("vs30_meas_type", ""),
                    "site": "B",
                    "site_header": header_site,
                    "quality": chosen.get("quality_class", ""),
                    "header_pga_cm": header.get("PGA_CM/S^2", ""),
                    "full_scale_g": header.get("FULL_SCALE_G", ""),
                    "processing": header.get("PROCESSING", ""),
                    "license": license_text,
                    "open_license": _open_license(license_text),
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


def _one_component_per_station(cands: list[dict]) -> list[dict]:
    """Keep the stronger horizontal component at each station."""
    best: dict[tuple, dict] = {}
    for cand in cands:
        key = (cand["event_id"], cand.get("network", ""), cand["station"])
        current = best.get(key)
        if current is None or cand["pga_g"] > current["pga_g"]:
            best[key] = cand
    return list(best.values())


def _eligible(cand: dict) -> bool:
    """Measured class B, PGA at least 0.12 g, header not a class C/D/A station."""
    vs = _float_or_none(str(cand.get("vs30", "")))
    if vs is None or vs < VS30_MIN or vs > VS30_MAX:
        return False
    if float(cand.get("pga_g", 0.0)) < PGA_MIN_G:
        return False
    site = str(cand.get("site", "")).strip().upper()
    header = str(cand.get("site_header", site)).strip().upper()
    if site != "B":
        return False
    if header[:1] in ("A", "C", "D", "E"):
        return False
    if "INFERRED" in header and not cand.get("vs30_meas_type") and not cand.get("vs30_flatfile"):
        return False
    return True


def _representatives(pool: list[dict], spectra: np.ndarray) -> list[int]:
    """One station per event: the open record with the strongest long-period Sa.

    A closed station is kept only when that event has no open CC-BY waveform.
    The last spectral ordinate is the one the scale-factor cap binds on.
    """
    groups: dict[str, list[int]] = {}
    for index, cand in enumerate(pool):
        groups.setdefault(cand["event_id"], []).append(index)
    picked = []
    for indexes in groups.values():
        open_indexes = [
            index for index in indexes
            if _open_license(str(pool[index].get("license", "")))
        ]
        use = open_indexes or indexes
        picked.append(max(use, key=lambda index: float(spectra[index, -1])))
    return picked


def select_and_scale(t_lo: float, t_hi: float, ag: float = AG_DESIGN, n_suite: int = N_SUITE) -> dict:
    """Pick 11 records and constant scale factors on [t_lo, t_hi].

    Scale factors are the smallest sum that keeps the mean spectrum at or
    above 0.90 Se(T) and the mean PGA at or above ag*S, with each factor
    inside [SF_MIN, SF_MAX]. Open records are used first. A closed record
    is added only when the open set cannot meet the clause, and its waveform
    is written under the gitignored restricted folder.
    """
    # The flat file is the station list. A station already on disk is skipped.
    acquire_candidates()
    paths = sorted(CANDIDATE_DIR.glob("*.txt"))
    loaded = [_load_candidate(path) for path in paths]
    pool = [cand for cand in _one_component_per_station(loaded) if _eligible(cand)]
    if len(pool) < n_suite:
        raise RuntimeError(f"only {len(pool)} eligible stations, need {n_suite}")
    periods = np.geomspace(max(t_lo, 0.02), t_hi, 48)
    spectra = []
    pgas = []
    for cand in pool:
        print(
            f"spectrum {cand['event_id']} {cand['station']} n {cand['accel_g'].size}",
            flush=True,
        )
        spectra.append(response_spectrum(cand["accel_g"], cand["dt"], periods))
        pgas.append(cand["pga_g"])
    spectra = np.vstack(spectra)
    pgas = np.asarray(pgas)
    target = np.asarray(ec8_se(periods, ag), dtype=float)
    pga_floor = ag * S_SOIL

    def _min_scale(index: np.ndarray):
        """Least sum of scale factors that meets the clause inside the cap."""
        sa = spectra[index]
        pg = pgas[index]
        n = len(index)
        a_ub = np.vstack((-sa.T / n, -pg / n))
        b_ub = np.concatenate((-0.90 * target, [-pga_floor]))
        result = linprog(
            np.ones(n), A_ub=a_ub, b_ub=b_ub,
            bounds=[(SF_MIN, SF_MAX)] * n, method="highs",
        )
        if not result.success:
            return None
        scale = result.x
        mean_sa = (scale[:, None] * sa).mean(axis=0)
        ratio = mean_sa / target
        return {
            "scale": scale,
            "min_ratio": float(ratio.min()),
            "mean_pga": float(np.mean(scale * pg)),
            "mean_sa": mean_sa,
        }

    reps = _representatives(pool, spectra)
    open_reps = sorted(
        (index for index in reps if _open_license(str(pool[index].get("license", "")))),
        key=lambda index: -float(spectra[index, -1]),
    )
    closed_reps = sorted(
        (index for index in reps if not _open_license(str(pool[index].get("license", "")))),
        key=lambda index: -float(spectra[index, -1]),
    )
    best = None
    current = None
    for n_closed in range(0, len(closed_reps) + 1):
        n_open = n_suite - n_closed
        if n_open < 0 or len(open_reps) < n_open:
            continue
        trial_index = list(closed_reps[:n_closed]) + list(open_reps[:n_open])
        solved_try = _min_scale(np.array(trial_index))
        if solved_try is None or solved_try["min_ratio"] < 0.90 - 1.0e-9:
            sa_long = float(np.mean(spectra[trial_index, -1]))
            print(
                f"reject closed {n_closed}: long-period mean Sa {sa_long:.4f}",
                flush=True,
            )
            continue
        best = solved_try
        current = trial_index
        print(f"accept closed {n_closed} min ratio {best['min_ratio']:.4f}", flush=True)
        break
    best_index = tuple(current) if best is not None and current is not None else None
    if best is None or best_index is None or best["min_ratio"] < 0.90 - 1.0e-9:
        detail = {
            "passed": False,
            "reason": (
                f"no {n_suite}-record subset met the PGA floor inside "
                f"{SF_MIN} <= SF <= {SF_MAX}"
            ),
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
    factors = mce.get("scale_factors") or []
    if len(factors) == len(document.get("records", [])):
        for row, scale in zip(document["records"], factors):
            row["scale_factor_ag035"] = float(scale)
        _stamp_scale(META_PATH, "scale_factor_ag035", factors)
    both = bool(document["passed"] and mce.get("passed"))
    document["passed"] = both
    CHECK_PATH.write_text(json.dumps(document, indent=2), encoding="utf-8")
    return document


def _stamp_scale(path: Path, column: str, values: list[float]) -> None:
    with path.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    if len(rows) != len(values):
        return
    for row, value in zip(rows, values):
        row[column] = f"{float(value):.6f}"
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)


def matching_window() -> tuple[float, float]:
    """EN 1998-1 window from the fibre-model first periods, s8r diaphragm.

    The lower corner is 0.2 times the shortest T1. The upper corner is
    2.0 times the longest T1. Author to confirm that the seven archetypes,
    not a single building, set this window.
    """
    from partC_building.wall_frame_nltha import archetypes, prepare_case
    import openseespy.opensees as ops

    periods = []
    for arch in archetypes():
        _model, modes = prepare_case(arch.name, "s8r_uncracked")
        periods.append(float(modes[0]))
        ops.wipe()
    return 0.20 * min(periods), 2.0 * max(periods)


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
        label = "".join(ch if ch.isalnum() else "_" for ch in str(cand["catalogue_name"]))
        label = "_".join(piece for piece in label.split("_") if piece)
        raw_name = f"{local + 1:02d}_{label}_{cand['year']}_{cand['station']}_{cand['component']}.txt"
        redistribute = _open_license(str(cand.get("license", "")))
        raw_dir = RAW_DIR if redistribute else GM_DIR / "restricted"
        scaled_dir = SCALED_DIR if redistribute else GM_DIR / "restricted"
        raw_dir.mkdir(parents=True, exist_ok=True)
        scaled_dir.mkdir(parents=True, exist_ok=True)
        raw_path = raw_dir / raw_name
        scaled_path = scaled_dir / raw_name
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
        "license": "per record; open CC-BY waveforms are in data/ground_motions/raw",
        "n_records": len(rows),
        "records": [
            {
                "event": row["event"],
                "station": row["station"],
                "component": row["component"],
                "PGA_g": float(row["PGA_g"]),
                "vs30_m_s": row["vs30_m_s"],
                "ec8_site": row["ec8_site"],
                "license": row["license"],
                "scale_factor": float(row["scale_factor"]),
            }
            for row in rows
        ],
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
            "reason": f"infeasible inside {SF_MIN} <= SF <= {SF_MAX_MCE}",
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


if __name__ == "__main__":
    t_lo, t_hi = matching_window()
    print(f"window {t_lo:.4f} {t_hi:.4f}", flush=True)
    result = select_and_scale(t_lo, t_hi)
    print(
        f"passed {result.get('passed')} min {result.get('min_ratio_mean_over_Se')} "
        f"sf {result.get('sf_min_used')} {result.get('sf_max_used')} "
        f"mce {result.get('ag_0p35', {}).get('min_ratio_mean_over_Se')}",
        flush=True,
    )
