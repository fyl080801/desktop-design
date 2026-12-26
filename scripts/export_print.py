#!/usr/bin/env python3
"""Export printable SolidCraft parts to STL (with BOM counts) and STEP."""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CLI = "/opt/homebrew/bin/solidcraft-cli"


def export_one(sc_path: Path, out_path: Path) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    proc = subprocess.run(
        [CLI, "run", "--in", str(sc_path), "--out", str(out_path), "--quiet"],
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"Export failed {sc_path} -> {out_path}:\n{proc.stderr}")


def main() -> int:
    ap = argparse.ArgumentParser(description="Export STEP and print-ready STLs")
    ap.add_argument("--step", action="store_true", help="Export STEP files to build/export/step/")
    ap.add_argument("--stl", action="store_true", help="Export BOM-named STL files to print/")
    args = ap.parse_args()
    do_step = args.step or (not args.step and not args.stl)
    do_stl = args.stl or (not args.step and not args.stl)

    baseline = json.loads((ROOT / "tests" / "baseline_metrics.json").read_text(encoding="utf-8"))
    step_dir = ROOT / "build" / "export" / "step"
    print_stand = ROOT / "print" / "desk_stand"
    print_t3c = ROOT / "print" / "tier3_c"

    if do_stl:
        for d in (print_stand, print_t3c):
            if d.exists():
                shutil.rmtree(d)
            d.mkdir(parents=True, exist_ok=True)

    for name, info in baseline["parts"].items():
        sc_path = ROOT / "parts" / f"{name}.sc"
        if do_step:
            out_step = step_dir / f"{name}.step"
            print(f">> STEP {name} -> {out_step.relative_to(ROOT)}", flush=True)
            export_one(sc_path, out_step)
        if do_stl and info.get("printable"):
            qs = info.get("qty_stand") or 0
            qt = info.get("qty_tier3_c") or 0
            if qs > 0:
                out_stl = print_stand / f"{name}_x{qs}.stl"
                print(f">> STL  {name} -> {out_stl.relative_to(ROOT)}", flush=True)
                export_one(sc_path, out_stl)
            if qt > 0:
                out_stl = print_t3c / f"{name}_x{qt}.stl"
                print(f">> STL  {name} -> {out_stl.relative_to(ROOT)}", flush=True)
                export_one(sc_path, out_stl)
    print("Export complete.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
