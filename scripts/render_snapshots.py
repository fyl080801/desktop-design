#!/usr/bin/env python3
"""Render SolidCraft PNG snapshots and overview contact sheets."""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CLI = "/opt/homebrew/bin/solidcraft-cli"
SNAP_DIR = ROOT / "build" / "snapshots"


def render_snap(sc_path: Path, out_png: Path, view: str = "iso", width: int = 800, height: int = 600) -> None:
    out_png.parent.mkdir(parents=True, exist_ok=True)
    proc = subprocess.run(
        [
            CLI,
            "snapshot",
            str(sc_path),
            "--out",
            str(out_png),
            "--view",
            view,
            "--no-grid",
            "--width",
            str(width),
            "--height",
            str(height),
        ],
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"snapshot failed for {sc_path} ({view}):\n{proc.stderr}")


def make_montage(images: list[Path], out_png: Path, cols: int = 4) -> None:
    if not images:
        return
    montage = shutil.which("montage")
    if montage:
        font = []
        for f in (
            "/System/Library/Fonts/Supplemental/Arial.ttf",
            "/System/Library/Fonts/Helvetica.ttc",
        ):
            if Path(f).exists():
                font = ["-font", f]
                break
        cmd = [
            montage,
            *font,
            "-label",
            "%t",
            "-pointsize",
            "18",
            "-geometry",
            "480x360+6+6",
            "-tile",
            f"{cols}x",
            "-background",
            "white",
            *[str(p) for p in images],
            str(out_png),
        ]
        subprocess.run(cmd, check=True)
        print(f"Overview -> {out_png.relative_to(ROOT)}")
    else:
        print(f"(ImageMagick montage not found; skipping {out_png.name})")


def main() -> int:
    baseline = json.loads((ROOT / "tests" / "baseline_metrics.json").read_text(encoding="utf-8"))
    SNAP_DIR.mkdir(parents=True, exist_ok=True)

    part_imgs: list[Path] = []
    for name in baseline["parts"]:
        sc_path = ROOT / "parts" / f"{name}.sc"
        out_png = SNAP_DIR / f"part_{name}.png"
        print(f">> snap part {name}", flush=True)
        render_snap(sc_path, out_png, view="iso")
        part_imgs.append(out_png)
    make_montage(part_imgs, SNAP_DIR / "parts_overview.png", cols=4)

    asm_imgs: list[Path] = []
    for name in baseline["assemblies"]:
        sc_path = ROOT / "assemblies" / f"{name}.sc"
        for view in ("iso", "front"):
            out_png = SNAP_DIR / f"asm_{name}_{view}.png"
            print(f">> snap asm  {name} ({view})", flush=True)
            render_snap(sc_path, out_png, view=view, width=960, height=720)
            asm_imgs.append(out_png)
    make_montage(asm_imgs, SNAP_DIR / "assemblies_overview.png", cols=2)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
