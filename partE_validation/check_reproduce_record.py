"""The generator print must match the recorded rib stiffness at five decimals.

The printed columns agree exactly. The file also records a smaller unrounded
difference, and that token has to stay in the README and the methods log.
The rib thickness is the gravity print; the rib file rounds it to one decimal.
The README keeps the generator in the record. The README row for Part C still
says not started: that sentence is the locked bay-record table.
partC_building may also hold the nonlinear frame and the coupling sweep.
partD_optimise and explorer are not in this repository. The X-strut within
5 %, the building loop and NSGA-II stay out of the bay-record sentence.
H1 stays open.
Does not call CalculiX, does not write either file, and does not read the floor page.
"""
from __future__ import annotations

import re
import sys
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPRO = ROOT / "partB_generator" / "out" / "reproduce_bay.txt"
RIB = ROOT / "partE_validation" / "out" / "vault_rib.txt"
GRAVITY = ROOT / "partE_validation" / "out" / "gravity_bay.txt"
README = ROOT / "README.md"
DECISIONS = ROOT / "docs" / "decisions.md"
PREPRINT = ROOT / "docs" / "preprint_v1.md"
PAIR = re.compile(
    r"^(smooth|cross)\s+(\d+\.\d+)\s+(\d+\.\d+)\s+(\d+\.\d+)\s+(\d+\.\d+)\s*$")
THICK = re.compile(r"rib thickness (\d+\.\d+) mm\. Largest absolute difference ([0-9.e+-]+)\.")


def main():
    text = REPRO.read_text(encoding="utf-8")
    rib = RIB.read_text(encoding="utf-8")
    problems = []
    if "PASS" not in text.splitlines():
        problems.append("reproduce_bay.txt does not pass")
    if "H1 stays open." not in text:
        problems.append("reproduce_bay.txt no longer leaves H1 open")
    rows = [PAIR.match(line).groups() for line in text.splitlines() if PAIR.match(line)]
    if [row[0] for row in rows] != ["smooth", "cross"]:
        problems.append("reproduce_bay.txt does not have the smooth shell and the cross")
    for name, got_et, file_et, got_gt, file_gt in rows:
        if got_et != file_et or got_gt != file_gt:
            problems.append(f"{name} got {got_et}, {got_gt} and file {file_et}, {file_gt}")
            continue
        line = next((item for item in rib.splitlines() if item.startswith(f"{name} rise 0.60 equal V")), "")
        if file_et not in line.split() or file_gt not in line.split():
            problems.append(f"vault_rib.txt rise 0.60 m {name} has no {file_et} or {file_gt}")
    thick = THICK.search(text)
    if not thick:
        problems.append("reproduce_bay.txt has no rib thickness or difference")
    else:
        if thick.group(1) not in GRAVITY.read_text(encoding="utf-8"):
            problems.append("the generator rib thickness is not the gravity cross rib")
        rounded = Decimal(thick.group(1)).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
        rib_line = next((item for item in rib.splitlines() if item.startswith("cross rise 0.60 equal V")), "")
        if str(rounded) not in rib_line.split():
            problems.append(f"vault_rib.txt does not round the rib to {rounded} mm")
        docs = (
            ("README", README.read_text(encoding="utf-8")),
            ("decisions", DECISIONS.read_text(encoding="utf-8")),
        )
        for name, body in docs:
            if thick.group(2) not in body:
                problems.append(f"{name} has no generator difference {thick.group(2)}")
    readme = README.read_text(encoding="utf-8")
    decisions = DECISIONS.read_text(encoding="utf-8")
    preprint = PREPRINT.read_text(encoding="utf-8")
    if "The generator, the building loop and the search are not in this record." in readme:
        problems.append("README still leaves the generator out of the record")
    if (
        "The generator reproduces the recorded bay. "
        "The building loop and the search are not in this record."
    ) not in readme:
        problems.append("README no longer keeps the generator in the record")
    for row in (
        "`partB_generator/` | Floor generator | Reproduces the recorded bay.",
        "`partC_building/` | Whole building | Not started",
        "`partD_optimise/` | NSGA-II | Not started.",
    ):
        if row not in readme:
            problems.append(f"README folder table lost '{row}'")
    if (
        "The generator reproduces this bay. "
        "The frame design loop and the search are not started."
    ) not in preprint:
        problems.append("preprint no longer keeps the generator in and the search out")
    if "Parts B\u2013D are marked not started" in decisions or "private repository" in decisions:
        problems.append("the methods log still marks Part B as not started or the repository as private")
    if "The generator reproduces the recorded bay. Part C and Part D are not started." not in decisions:
        problems.append("the methods log no longer keeps Part C and Part D not started")
    part_c = {
        ".gitkeep",
        "__init__.py",
        "coupling_regime.py",
        "diaphragm_audit.py",
        "error_law.py",
        "ground_motions.py",
        "rc_frame_nonlinear.py",
        "run_nltha_matrix.py",
        "verification_curves.py",
        "wall_frame_nltha.py",
    }
    names_c = {path.name for path in (ROOT / "partC_building").iterdir() if path.name != "__pycache__"}
    if ".gitkeep" not in names_c or not names_c <= part_c:
        problems.append(f"partC_building holds {sorted(names_c - part_c) or 'no .gitkeep'}")
    if (ROOT / "partD_optimise").exists():
        problems.append("partD_optimise is back; the carbon search stays in ShellBench")
    if (ROOT / "explorer").exists():
        problems.append("explorer is back; it was an empty placeholder")
    if "The X-strut within 5 %, the building loop, NSGA-II" not in readme:
        problems.append("README no longer keeps the X-strut, the building loop and NSGA-II out of the record")
    if "None of these layouts closes H1" not in readme:
        problems.append("README no longer leaves H1 open")
    if problems:
        print("\n".join(problems))
        return 1
    print("REPRODUCE_RECORD_OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
