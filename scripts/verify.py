#!/usr/bin/env python3
"""Verify all SolidCraft parts and assemblies against tests/baseline_metrics.json."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CLI = "/opt/homebrew/bin/solidcraft-cli"
BBOX_TOL = 0.05
VOL_TOL_PCT = 0.5


def run_cli_eval(sc_path: Path, extra_script: list[dict] | None = None) -> dict:
    if extra_script is None:
        proc = subprocess.run([CLI, "eval", str(sc_path)], capture_output=True, text=True)
    else:
        import tempfile
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as tf:
            json.dump({"commands": extra_script}, tf)
            tmp = tf.name
        try:
            proc = subprocess.run([CLI, "eval", tmp, "--in", str(sc_path)], capture_output=True, text=True)
        finally:
            Path(tmp).unlink(missing_ok=True)
    if proc.returncode != 0:
        raise RuntimeError(f"eval failed for {sc_path}: rc={proc.returncode}\n{proc.stderr}")
    return json.loads(proc.stdout)


def run_cli_exec(sc_path: Path, cmd: str, params: dict) -> dict:
    proc = subprocess.run(
        [CLI, "exec", "--in", str(sc_path), cmd, json.dumps(params)],
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"exec {cmd} failed for {sc_path}: rc={proc.returncode}\n{proc.stderr}")
    return json.loads(proc.stdout)


def check_bed(sz: list[float], bed: list[float]) -> bool:
    return (
        (sz[0] <= bed[0] and sz[1] <= bed[1]) or (sz[1] <= bed[0] and sz[0] <= bed[1])
    ) and sz[2] <= bed[2]


def main() -> int:
    baseline = json.loads((ROOT / "tests" / "baseline_metrics.json").read_text(encoding="utf-8"))
    bed = baseline["bed"]
    report: dict = {"parts": {}, "assemblies": {}, "param_tests": {}, "interference": {}, "ok": True}
    fails: list[str] = []

    print("=== PARTS ===")
    for name, exp in baseline["parts"].items():
        sc_path = ROOT / "parts" / f"{name}.sc"
        entry: dict = {"ok": True, "checks": []}
        try:
            data = run_cli_eval(sc_path)
            bodies = data.get("bodies", [])
            vol = data.get("total", {}).get("volume_mm3", 0.0)
            bb = bodies[0]["bbox"] if bodies else {"min": [0, 0, 0], "max": [0, 0, 0]}
            sz = [round(bb["max"][i] - bb["min"][i], 4) for i in range(3)]
            bmin = [round(bb["min"][i], 4) for i in range(3)]
            closed = all(b.get("closed", False) for b in bodies) and len(bodies) == 1

            ok_body = closed
            ok_bbox = all(abs(sz[i] - exp["bbox_size"][i]) <= BBOX_TOL for i in range(3))
            pct = (vol - exp["volume_mm3"]) / exp["volume_mm3"] * 100.0
            ok_vol = abs(pct) <= VOL_TOL_PCT
            ok_bed = True
            ok_pf = True
            ok_z0 = True
            if exp["printable"]:
                ok_bed = check_bed(sz, bed)
                ok_z0 = abs(bmin[2]) <= BBOX_TOL
                pf = run_cli_exec(sc_path, "body.print_faces", {})
                ok_pf = bool(pf.get("all_set", False))

            entry.update({
                "bodies": len(bodies),
                "closed": closed,
                "bbox_size": sz,
                "bbox_min": bmin,
                "volume_mm3": round(vol, 2),
                "expected_volume_mm3": exp["volume_mm3"],
                "volume_diff_pct": round(pct, 4),
                "bed_fit": ok_bed,
                "z0_seated": ok_z0,
                "print_face_set": ok_pf,
                "ok": ok_body and ok_bbox and ok_vol and ok_bed and ok_z0 and ok_pf,
            })
            status = "PASS" if entry["ok"] else "FAIL"
            print(f"  [{status}] {name:24s} vol={vol:11.2f} ({pct:+.3f}%) size={sz} pf={ok_pf}")
            if not entry["ok"]:
                fails.append(f"part:{name}")
                report["ok"] = False
        except Exception as e:
            entry = {"ok": False, "error": str(e)}
            print(f"  [FAIL] {name:24s} ERROR: {e}")
            fails.append(f"part:{name}")
            report["ok"] = False
        report["parts"][name] = entry

    print("\n=== ASSEMBLIES ===")
    for name, exp in baseline["assemblies"].items():
        sc_path = ROOT / "assemblies" / f"{name}.sc"
        entry = {"ok": True}
        try:
            data = run_cli_eval(sc_path)
            bodies = data.get("bodies", [])
            mins = [b["bbox"]["min"] for b in bodies]
            maxs = [b["bbox"]["max"] for b in bodies]
            bmin = [round(min(m[i] for m in mins), 4) for i in range(3)]
            bmax = [round(max(m[i] for m in maxs), 4) for i in range(3)]
            sz = [round(bmax[i] - bmin[i], 4) for i in range(3)]
            ok_cnt = len(bodies) == exp["bodies"]
            ok_sz = all(abs(sz[i] - exp["bbox_size"][i]) <= BBOX_TOL for i in range(3))
            ok_min = all(abs(bmin[i] - exp["bbox_min"][i]) <= BBOX_TOL for i in range(3))
            entry.update({
                "bodies": len(bodies),
                "expected_bodies": exp["bodies"],
                "bbox_min": bmin,
                "bbox_size": sz,
                "expected_bbox_size": exp["bbox_size"],
                "ok": ok_cnt and ok_sz and ok_min,
            })
            status = "PASS" if entry["ok"] else "FAIL"
            print(f"  [{status}] {name:28s} bodies={len(bodies):2d}/{exp['bodies']:2d} min={bmin} size={sz}")
            if not entry["ok"]:
                fails.append(f"assembly:{name}")
                report["ok"] = False
        except Exception as e:
            entry = {"ok": False, "error": str(e)}
            print(f"  [FAIL] {name:28s} ERROR: {e}")
            fails.append(f"assembly:{name}")
            report["ok"] = False
        report["assemblies"][name] = entry

    print("\n=== PARAMETRIC REBUILD TESTS ===")
    param_cases = [
        ("desk_panel", "panel_t", "33 mm", 2, 33.0),
        ("desk_panel", "panel_w", "700 mm", 0, 700.0),
        ("ds_frame_mid", "body_h", "258.91 mm", 1, 269.41),
        ("ds_base", "base_h", "19.6 mm", 2, 19.6),
        ("ds_board", "board_l", "229.4 mm", 0, 229.4),
        ("ds_t3_top_tile", "tile_w", "244.1 mm", 0, 244.1),
    ]
    for pname, par, val, axis, exp_dim in param_cases:
        sc_path = ROOT / "parts" / f"{pname}.sc"
        key = f"{pname}:{par}={val}"
        try:
            proc = subprocess.run(
                [CLI, "eval", "--in", str(sc_path), "--param", f"{par}={val}"],
                capture_output=True,
                text=True,
            )
            if proc.returncode != 0:
                raise RuntimeError(proc.stderr)
            d = json.loads(proc.stdout)
            bb = d["bodies"][0]["bbox"]
            dim = round(bb["max"][axis] - bb["min"][axis], 4)
            ok = abs(dim - exp_dim) <= BBOX_TOL and d["bodies"][0]["closed"]
            report["param_tests"][key] = {"ok": ok, "measured": dim, "expected": exp_dim}
            print(f"  [{'PASS' if ok else 'FAIL'}] {key:36s} axis{axis}={dim} (exp {exp_dim})")
            if not ok:
                fails.append(f"param:{key}")
                report["ok"] = False
        except Exception as e:
            report["param_tests"][key] = {"ok": False, "error": str(e)}
            print(f"  [FAIL] {key:36s} ERROR: {e}")
            fails.append(f"param:{key}")
            report["ok"] = False

    print("\n=== INTERFERENCE AUDIT ===")
    for aname in ("ds_t3_beam", "desk_stand"):
        sc_path = ROOT / "assemblies" / f"{aname}.sc"
        try:
            res = run_cli_exec(sc_path, "inspect.interference", {})
            cnt = res.get("count", -1)
            report["interference"][aname] = {"count": cnt, "interferences": res.get("interferences", [])[:10]}
            print(f"  [INFO] {aname:20s} overlaps={cnt}")
        except Exception as e:
            report["interference"][aname] = {"error": str(e)}
            print(f"  [WARN] {aname:20s} interference check error: {e}")

    out_report = ROOT / "build" / "report.json"
    out_report.parent.mkdir(parents=True, exist_ok=True)
    out_report.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"\nReport -> {out_report.relative_to(ROOT)}")
    if fails:
        print(f"FAILED ({len(fails)}): {fails}", file=sys.stderr)
        return 1
    print("ALL CHECKS PASSED!")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
