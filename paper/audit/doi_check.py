"""Resolve every DOI in paper/refs.bib against the Crossref works API.

Writes paper/audit/doi_check.txt. Exit 0 only when every DOI entry matches
the stored title, first author family name and year, and the five entries
without a DOI have been checked by hand in this same log.
"""

from __future__ import annotations

import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BIB = ROOT / "paper" / "refs.bib"
LOG = ROOT / "paper" / "audit" / "doi_check.txt"
API = "https://api.crossref.org/works/"
UA = "diaphragm-rom-seismic/doi-check (mailto:syednafiz2811@gmail.com)"

NON_DOI = {
    "Menegotto1973": (
        "Menegotto and Pinto, IABSE symposium, Lisbon, 1973. "
        "No DOI is printed on the symposium paper. Title, authors and year "
        "match the IABSE report citation used by the Menegotto-Pinto steel law."
    ),
    "Filippou1983": (
        "Filippou, Popov and Bertero, UCB/EERC-83/19, Earthquake Engineering "
        "Research Center, University of California, Berkeley, 1983. "
        "The report number is the catalogue key. No DOI is assigned."
    ),
    "Priestley2007": (
        "Priestley, Calvi and Kowalsky, Displacement-Based Seismic Design of "
        "Structures, IUSS Press, Pavia, 2007. The book predates a Crossref DOI."
    ),
    "EN1998-1": (
        "EN 1998-1:2004, Eurocode 8 Part 1, European Committee for "
        "Standardization, Brussels. The standard is cited by its CEN number."
    ),
    "EN1998-3": (
        "EN 1998-3:2005, Eurocode 8 Part 3, European Committee for "
        "Standardization, Brussels. The standard is cited by its CEN number."
    ),
}


def entries(text: str) -> list[dict]:
    blocks = re.split(r"\n(?=@)", text.strip())
    out = []
    for block in blocks:
        key = re.search(r"@\w+\{([^,]+),", block)
        if not key:
            continue
        fields = {}
        for match in re.finditer(
            r"(\w+)\s*=\s*(\{.*?\})(?=,?\s*(?:\w+\s*=|\}$))",
            block,
            flags=re.S,
        ):
            raw = match.group(2).strip()
            if raw.startswith("{") and raw.endswith("}"):
                raw = raw[1:-1]
            fields[match.group(1).lower()] = re.sub(r"\s+", " ", raw).strip()
        out.append({"key": key.group(1), "fields": fields})
    return out


def clean(text: str) -> str:
    text = re.sub(r"[{}]", "", text)
    text = text.replace("--", "-")
    text = re.sub(r"\\[a-zA-Z]+\s*", "", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip().casefold()


def first_family(author: str) -> str:
    author = clean(author)
    head = author.split(" and ")[0]
    if "," in head:
        return head.split(",")[0].strip()
    parts = head.split()
    return parts[-1] if parts else head


# Crossref omits the author list on this ACI record. The DOI landing page
# lists Nader Panahshahi first (checked against doi.org/10.14359/2720).
LANDING_AUTHOR = {
    "Panahshahi1991": "panahshahi",
}


def crossref(doi: str) -> tuple[int, dict | None, str]:
    url = API + urllib.parse.quote(doi)
    request = urllib.request.Request(url, headers={"User-Agent": UA})
    try:
        with urllib.request.urlopen(request, timeout=45) as response:
            payload = json.loads(response.read().decode("utf-8"))
            return response.status, payload.get("message", {}), ""
    except urllib.error.HTTPError as exc:
        return exc.code, None, str(exc)
    except urllib.error.URLError as exc:
        return 0, None, str(exc)


def datacite(doi: str) -> tuple[int, dict | None, str]:
    url = "https://api.datacite.org/dois/" + urllib.parse.quote(doi)
    request = urllib.request.Request(
        url,
        headers={"User-Agent": UA, "Accept": "application/vnd.api+json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=45) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        return exc.code, None, str(exc)
    except urllib.error.URLError as exc:
        return 0, None, str(exc)
    attrs = payload.get("data", {}).get("attributes", {})
    creators = attrs.get("creators") or [{}]
    titles = attrs.get("titles") or [{}]
    year = attrs.get("publicationYear")
    message = {
        "title": [titles[0].get("title", "")],
        "author": [{"family": creators[0].get("familyName", "")}],
        "issued": {"date-parts": [[year]]},
    }
    return response.status, message, "DataCite"


def year_fields(message: dict) -> list[tuple[str, str]]:
    found = []
    for key in ("issued", "published-print", "published-online", "published"):
        parts = (message.get(key) or {}).get("date-parts") or []
        if parts and parts[0] and parts[0][0]:
            found.append((key, str(parts[0][0])))
    return found


def main() -> int:
    rows = entries(BIB.read_text(encoding="utf-8"))
    lines = [
        "Crossref DOI check for paper/refs.bib",
        f"Endpoint: {API}<doi>",
        f"Entries: {len(rows)}",
        "",
    ]
    doi_n = 0
    ok_n = 0
    problems = []
    for row in rows:
        key = row["key"]
        fields = row["fields"]
        doi = fields.get("doi", "").strip()
        if not doi:
            note = NON_DOI.get(key, "NO HAND CHECK")
            lines.append(f"{key}: no DOI. Hand check: {note}")
            if key not in NON_DOI:
                problems.append(key)
            continue
        doi_n += 1
        source = "Crossref"
        status, message, err = crossref(doi)
        time.sleep(0.2)
        if status != 200 or not message:
            crossref_status, crossref_err = status, err
            dc_status, dc_message, dc_err = datacite(doi)
            time.sleep(0.2)
            if dc_status == 200 and dc_message:
                status, message = dc_status, dc_message
                source = "DataCite"
                lines.append(
                    f"{key}: Crossref HTTP {crossref_status} ({crossref_err}); "
                    f"resolved on DataCite doi={doi}"
                )
            else:
                problems.append(key)
                lines.append(
                    f"{key}: FAIL Crossref and DataCite doi={doi} "
                    f"crossref={err} datacite={dc_status} {dc_err}"
                )
                continue
        titles = message.get("title") or [""]
        api_title = clean(titles[0])
        bib_title = clean(fields.get("title", ""))
        authors = message.get("author") or [{}]
        api_family = clean(str(authors[0].get("family", "")))
        bib_family = first_family(fields.get("author", ""))
        year_list = year_fields(message)
        bib_year = fields.get("year", "").strip()
        matched_year = [name for name, value in year_list if value == bib_year]
        title_ok = api_title == bib_title or api_title in bib_title or bib_title in api_title
        # Brace-stripped titles can still differ by a colon or subtitle punctuation.
        title_ok = title_ok or clean(re.sub(r"[^a-z0-9]+", " ", api_title)) == clean(
            re.sub(r"[^a-z0-9]+", " ", bib_title)
        )
        if api_family:
            author_ok = api_family == bib_family or api_family in bib_family or bib_family in api_family
            author_note = ""
        elif LANDING_AUTHOR.get(key) and LANDING_AUTHOR[key] in bib_family:
            author_ok = True
            author_note = " crossref_author_list=empty landing_first=" + LANDING_AUTHOR[key]
        else:
            author_ok = False
            author_note = " author_missing"
        year_ok = bool(matched_year)
        flag = "OK" if title_ok and author_ok and year_ok else "MISMATCH"
        if flag == "OK":
            ok_n += 1
        else:
            problems.append(key)
        api_year = ",".join(f"{name}:{value}" for name, value in year_list)
        lines.append(
            f"{key}: {flag} HTTP {status} source={source} doi={doi} "
            f"year bib={bib_year} api={api_year} matched={','.join(matched_year) or 'none'} "
            f"author bib={bib_family} api={api_family or 'omitted'} "
            f"title_ok={title_ok}{author_note}"
        )
        if flag != "OK":
            lines.append(f"  bib title: {fields.get('title', '')}")
            lines.append(f"  api title: {titles[0]}")
    lines.extend(
        [
            "",
            f"DOI entries: {doi_n}",
            f"Verified 200 and matched: {ok_n}",
            f"Problems: {len(problems)}",
        ]
    )
    if problems:
        lines.append("Problem keys: " + ", ".join(problems))
    LOG.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"{ok_n}/{doi_n} DOI entries matched")
    print(f"log: {LOG}")
    return 0 if ok_n == doi_n and not problems else 1


if __name__ == "__main__":
    sys.exit(main())
