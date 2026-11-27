"""Eleven real European records, scaled to the EN 1998-1 elastic spectrum.

The waveforms come from the Engineering Strong-Motion database (ESM 3.0,
INGV / ORFEUS). The database cites CC BY 4.0. Each waveform keeps the
provider license printed in its ASC header. A file is archived here only when
that license is an open CC-BY licence. Anything else stays out of git.

Nothing in this module synthesises a ground motion. Stations are EC8 site
class B from a measured Vs30 in [360, 800] m/s. PGA is at least 0.12 g.

The 5% spectrum is the piecewise-exact solution for a ground acceleration that
is linear between samples (Nigam and Jennings 1969). Each record has its own
scale factor, the value that minimises the squared log error against Se(T)
on the matching band, clipped to [0.50, 2.50]. One suite factor c >= 1 then
lifts every record by the same amount if clause 3.2.3.1.2 is short. The
ag = 0.35 g factor is exactly 1.40 times the ag = 0.25 g factor.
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
SF_DBE_CONFIRM = 2.75
MCE_OVER_DBE = AG_MCE / AG_DESIGN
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


def _log_mse_factor(sa: np.ndarray, target: np.ndarray) -> float:
    """SF minimising sum (ln(SF * Sa) - ln(Se))^2. Closed form, unclipped."""
    safe = np.maximum(sa, 1.0e-12)
    goal = np.maximum(target, 1.0e-12)
    return float(np.exp(np.mean(np.log(goal) - np.log(safe))))


def _clip_sf(factor: float) -> float:
    return float(min(SF_MAX, max(SF_MIN, factor)))


def _hits_bound(factor: float) -> bool:
    return abs(factor - SF_MIN) <= 1.0e-6 or abs(factor - SF_MAX) <= 1.0e-6


def _cand_from_meta(row: dict) -> dict:
    accel, dt = _read_series(ROOT / row["raw_file"])
    rjb = row["Rjb_km"]
    repi = row["Repi_km"]
    return {
        "event_id": row["event_id"],
        "catalogue_name": row["event"],
        "year": int(float(row["year"])),
        "station": row["station"],
        "network": row["network"],
        "component": row["component"],
        "mw": float(row["Mw"]) if row["Mw"] else None,
        "rjb_km": None if rjb == "" else float(rjb),
        "repi_km": None if repi == "" else float(repi),
        "pga_g": float(np.max(np.abs(accel))),
        "dt": dt,
        "npts": int(accel.size),
        "accel_g": accel,
        "vs30": row["vs30_m_s"],
        "site": row["ec8_site"],
        "quality": row["quality"],
        "license": row["license"],
        "source_url": row["source_url"],
        "sha256_asc": row["sha256_asc"],
        "suite_index": int(float(row["suite_index"])),
    }


def _meta_rows() -> list[dict]:
    with META_PATH.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def _open_class_b() -> list[dict]:
    found = []
    for path in sorted(CANDIDATE_DIR.glob("*.txt")):
        cand = _load_candidate(path)
        if not _eligible(cand) or not _open_license(str(cand.get("license", ""))):
            continue
        if "CC-BY3_0-IT" not in str(cand.get("license", "")):
            continue
        found.append(cand)
    return found


def _suite_factor(records: list[dict], target: np.ndarray, ag: float) -> dict | None:
    factors = np.array([float(row["sf"]) for row in records])
    clipped = np.array([_clip_sf(float(value)) for value in factors])
    sa = np.vstack([row["sa"] for row in records])
    pga = np.array([float(row["pga_g"]) for row in records])
    mean = (clipped[:, None] * sa).mean(axis=0)
    ratio = mean / target
    mean_pga = float(np.mean(clipped * pga))
    floor = ag * S_SOIL
    c_suite = 1.0
    if float(ratio.min()) < 0.90:
        c_suite = max(c_suite, 0.90 / float(ratio.min()))
    if mean_pga < floor:
        c_suite = max(c_suite, floor / mean_pga)
    scale = clipped * c_suite
    if float(scale.max()) > SF_DBE_CONFIRM + 1.0e-9:
        return None
    n_clipped = int(sum(_hits_bound(float(value)) for value in clipped))
    if n_clipped > 2:
        return None
    pairs = [(row["event_id"], row["station"]) for row in records]
    if len(set(pairs)) != len(pairs):
        return None
    return {"c_suite": float(c_suite), "max_sf": float(scale.max()), "n_clipped": n_clipped}


def _with_spectrum(row: dict, periods: np.ndarray, target: np.ndarray) -> dict:
    if "sa" not in row:
        row["sa"] = response_spectrum(row["accel_g"], row["dt"], periods)
        row["sf"] = _log_mse_factor(row["sa"], target)
    return row


def _fill_slots(kept: list[dict], periods: np.ndarray, target: np.ndarray, ag: float) -> list[dict] | None:
    """Best class-B fill of the open slots, or None when the scale cap fails."""
    import itertools

    need = N_SUITE - len(kept)
    if need < 0:
        raise RuntimeError("more than 11 records survived the scale screen")
    if need == 0:
        return list(kept) if _suite_factor(kept, target, ag) is not None else None
    blocked_event = {(row["event_id"], row["station"]) for row in kept}
    blocked_comp = {(row["station"], row["component"]) for row in kept}
    options = []
    seen_option = set()
    for cand in _open_class_b():
        key = (cand["event_id"], cand["station"])
        comp = (cand["station"], cand["component"])
        if key in blocked_event or comp in blocked_comp or key in seen_option:
            continue
        _with_spectrum(cand, periods, target)
        if not (SF_MIN < float(cand["sf"]) < SF_MAX):
            continue
        seen_option.add(key)
        options.append(cand)
    options.sort(key=lambda row: abs(math.log(float(row["sf"]))))
    if len(options) > 22:
        print(
            f"scale search uses 22 of {len(options)} in-range class-B records",
            flush=True,
        )
        options = options[:22]
    best = None
    best_key = None
    for combo in itertools.combinations(options, need):
        events = [(row["event_id"], row["station"]) for row in combo]
        comps = [(row["station"], row["component"]) for row in combo]
        if len(set(events)) != len(events) or len(set(comps)) != len(comps):
            continue
        trial = list(kept) + list(combo)
        scored = _suite_factor(trial, target, ag)
        if scored is None:
            continue
        key = (scored["n_clipped"], scored["max_sf"], scored["c_suite"])
        if best_key is None or key < best_key:
            best_key = key
            best = trial
            print(
                f"suite candidate max SF {scored['max_sf']:.3f} "
                f"c {scored['c_suite']:.3f} on-bound {scored['n_clipped']}",
                flush=True,
            )
    return best


def _order_suite(best: list[dict]) -> list[dict]:
    for index, row in enumerate(
        sorted(best, key=lambda item: (item.get("suite_index") or 99, item["event_id"], item["station"])),
        start=1,
    ):
        row["suite_index"] = index
    ordered = sorted(best, key=lambda row: row["suite_index"])
    pairs = [(row["event_id"], row["station"]) for row in ordered]
    if len(set(pairs)) != N_SUITE:
        raise RuntimeError(f"duplicate station-event pair in {pairs}")
    return ordered


def _assemble_suite(periods: np.ndarray, target: np.ndarray, ag: float) -> list[dict]:
    """Keep the archived suite, then replace records that break the scale rules.

    A later copy of the same station and component is a candidate for
    replacement. IT-2016 NRC HGE is the first such pair. A record whose own
    log-MSE factor lies outside (0.50, 2.50) is always replaced: clipping it
    and then lifting the suite pushes another factor above 2.75. If dropping
    every repeated station-component leaves no fill inside the cap, the first
    repeated pair is still replaced and a later pair from a different event
    stays. Station-event pairs stay unique either way.
    """
    current = [_with_spectrum(_cand_from_meta(row), periods, target) for row in _meta_rows()]
    seen_component: set[tuple] = set()
    in_range = []
    later_dup = []
    for row in sorted(current, key=lambda item: item["suite_index"]):
        _with_spectrum(row, periods, target)
        comp = (row["station"], row["component"])
        outside = not (SF_MIN < float(row["sf"]) < SF_MAX)
        if comp in seen_component:
            print(
                f"later copy suite {row['suite_index']} {row['event_id']} "
                f"{row['station']} {row['component']}: log-MSE SF {float(row['sf']):.3f}",
                flush=True,
            )
            later_dup.append(row)
            continue
        seen_component.add(comp)
        if outside:
            print(
                f"drop suite {row['suite_index']} {row['event_id']} {row['station']} "
                f"{row['component']}: log-MSE SF {float(row['sf']):.3f} is outside "
                f"({SF_MIN:.2f}, {SF_MAX:.2f})",
                flush=True,
            )
            continue
        in_range.append(row)
    best = _fill_slots(in_range, periods, target, ag)
    if best is None and later_dup:
        first_comp = (later_dup[0]["station"], later_dup[0]["component"])
        restored = []
        for row in later_dup:
            comp = (row["station"], row["component"])
            if comp == first_comp or not (SF_MIN < float(row["sf"]) < SF_MAX):
                print(
                    f"drop suite {row['suite_index']} {row['event_id']} {row['station']} "
                    f"{row['component']}",
                    flush=True,
                )
                continue
            print(
                f"keep suite {row['suite_index']} {row['event_id']} {row['station']} "
                f"{row['component']}: different event, scale cap needs it",
                flush=True,
            )
            restored.append(row)
        best = _fill_slots(in_range + restored, periods, target, ag)
    if best is None:
        raise RuntimeError(
            f"no replacement keeps max SF <= {SF_DBE_CONFIRM} "
            "with at most 2 records on a clip bound"
        )
    return _order_suite(best)


def _scale_suite(records: list[dict], periods: np.ndarray, target: np.ndarray, ag: float) -> dict:
    spectra = []
    pgas = []
    raw_factors = []
    for cand in records:
        print(
            f"spectrum {cand['event_id']} {cand['station']} {cand['component']} "
            f"n {cand['accel_g'].size}",
            flush=True,
        )
        spectrum = response_spectrum(cand["accel_g"], cand["dt"], periods)
        spectra.append(spectrum)
        pgas.append(cand["pga_g"])
        raw_factors.append(_log_mse_factor(spectrum, target))
    sa = np.vstack(spectra)
    pg = np.asarray(pgas, dtype=float)
    unclipped = np.asarray(raw_factors, dtype=float)
    clipped = np.array([_clip_sf(float(value)) for value in unclipped])
    mean_sa = (clipped[:, None] * sa).mean(axis=0)
    mean_pga = float(np.mean(clipped * pg))
    ratio = mean_sa / target
    floor = ag * S_SOIL
    c_suite = 1.0
    if float(ratio.min()) < 0.90:
        c_suite = max(c_suite, 0.90 / float(ratio.min()))
    if mean_pga < floor:
        c_suite = max(c_suite, floor / mean_pga)
    scale = clipped * c_suite
    mean_sa = (scale[:, None] * sa).mean(axis=0)
    ratio = mean_sa / target
    return {
        "scale": scale,
        "unclipped": unclipped,
        "clipped": clipped,
        "c_suite": float(c_suite),
        "min_ratio": float(ratio.min()),
        "mean_pga": float(np.mean(scale * pg)),
        "mean_sa": mean_sa,
        "n_clipped": int(sum(_hits_bound(float(value)) for value in clipped)),
    }


def select_and_scale(t_lo: float, t_hi: float, ag: float = AG_DESIGN, n_suite: int = N_SUITE) -> dict:
    """Individual log-MSE scale factors, then one suite factor, then 1.40 for MCE.

    The record list is the suite already on disk. Suite indices 1 and 4 were
    both IT-2016, station NRC, component HGE. The later one is replaced by a
    different station-event from the open CC-BY-3.0-IT class-B candidates.
    """
    del n_suite
    periods = np.geomspace(max(t_lo, 0.02), t_hi, 64)
    target = np.asarray(ec8_se(periods, ag), dtype=float)
    records = _assemble_suite(periods, target, ag)
    solved = _scale_suite(records, periods, target, ag)
    if float(solved["scale"].max()) > SF_DBE_CONFIRM + 1.0e-9:
        raise RuntimeError(
            f"DBE scale {float(solved['scale'].max()):.4f} exceeds {SF_DBE_CONFIRM}"
        )
    if solved["n_clipped"] > 2:
        raise RuntimeError(f"{solved['n_clipped']} records sit on a scale-factor bound")
    pool = records
    chosen = list(range(len(records)))
    _write_suite(pool, chosen, solved, periods, target, ag, t_lo, t_hi)
    mce = _mce_from_dbe(solved, periods)
    document = json.loads(CHECK_PATH.read_text(encoding="utf-8"))
    document["scaling"] = "individual log-MSE, then one suite factor c >= 1"
    document["c_suite"] = solved["c_suite"]
    document["n_records_on_clip_bound"] = solved["n_clipped"]
    document["sf_unclipped"] = solved["unclipped"].tolist()
    document["sf_clipped"] = solved["clipped"].tolist()
    document["ag_0p35"] = mce
    factors = mce["scale_factors"]
    for row, scale in zip(document["records"], factors):
        row["scale_factor_ag035"] = float(scale)
    _stamp_scale(META_PATH, "scale_factor_ag035", factors)
    document["passed"] = bool(document["passed"] and mce["passed"])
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
            "Repi_km": "" if cand["repi_km"] is None else f"{cand['repi_km']:.4f}",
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


def _mce_from_dbe(solved: dict, periods: np.ndarray) -> dict:
    """ag = 0.35 g is 1.40 times each DBE factor. No record is re-solved."""
    ag = AG_MCE
    scale = np.asarray(solved["scale"], dtype=float) * MCE_OVER_DBE
    # Se and Sa both scale by 1.40, so the DBE ratio is the MCE ratio.
    target = np.asarray(ec8_se(periods, ag), dtype=float)
    mean_sa = solved["mean_sa"] * MCE_OVER_DBE
    ratio = mean_sa / target
    mean_pga = float(solved["mean_pga"] * MCE_OVER_DBE)
    frozen = [
        index for index, (dbe, mce) in enumerate(zip(solved["scale"], scale), start=1)
        if abs(mce - MCE_OVER_DBE * dbe) > 1.0e-9
    ]
    return {
        "ag_g": ag,
        "rule": "SF_MCE = 1.40 * SF_DBE",
        "passed": bool(float(ratio.min()) + 1.0e-9 >= 0.90 and mean_pga + 1.0e-9 >= ag * S_SOIL),
        "min_ratio_mean_over_Se": float(ratio.min()),
        "mean_pga_g": mean_pga,
        "required_mean_pga_g": ag * S_SOIL,
        "sf_min_used": float(scale.min()),
        "sf_max_used": float(scale.max()),
        "sf_bounds": [SF_MIN * MCE_OVER_DBE, SF_DBE_CONFIRM * MCE_OVER_DBE],
        "scale_factors": scale.tolist(),
        "frozen_records": frozen,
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
