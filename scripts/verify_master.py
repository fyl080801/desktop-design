#!/usr/bin/env python3
"""Verify single-file expression-driven Top-Down master designs & multi-parameter sweeps."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CLI = "/opt/homebrew/bin/solidcraft-cli"
BBOX_TOL = 0.1
VOL_TOL_PCT = 0.8


def eval_master(sc_path: Path, params: dict[str, str] | None = None) -> dict:
    cmd = [CLI, "eval", "--in", str(sc_path)]
    if params:
        for k, v in params.items():
            cmd.extend(["--param", f"{k}={v}"])
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"eval failed for {sc_path.name} ({params}): rc={proc.returncode}\n{proc.stderr}")
    return json.loads(proc.stdout)


def check_interference(sc_path: Path, params: dict[str, str] | None = None) -> dict:
    if not params:
        proc = subprocess.run(
            [CLI, "exec", "--in", str(sc_path), "inspect.interference", "{}"],
            capture_output=True,
            text=True,
        )
    else:
        import tempfile
        cmds = [{"command": "parameters.change", "params": {"name": k, "expression": v}} for k, v in params.items()]
        cmds.append({"command": "inspect.interference", "params": {}})
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as tf:
            json.dump({"commands": cmds}, tf)
            tmp = tf.name
        try:
            proc = subprocess.run([CLI, "run", tmp, "--in", str(sc_path), "--results", "--quiet"],
                                  capture_output=True, text=True)
        finally:
            Path(tmp).unlink(missing_ok=True)
    if proc.returncode != 0:
        return {"error": proc.stderr.strip(), "count": -1}
    data = json.loads(proc.stdout)
    if params:
        if isinstance(data, list):
            return data[-1] if data and isinstance(data[-1], dict) else {"count": -1}
        results = data.get("results", [])
        if isinstance(results, list) and results and isinstance(results[-1], dict):
            return results[-1]
        return {"count": -1}
    return data


def bbox_summary(data: dict) -> tuple[int, int, list[float], list[float], float]:
    bodies = data.get("bodies", [])
    closed = sum(1 for b in bodies if b.get("closed", False))
    mins = [b["bbox"]["min"] for b in bodies]
    maxs = [b["bbox"]["max"] for b in bodies]
    bmin = [round(min(m[i] for m in mins), 3) for i in range(3)]
    bmax = [round(max(m[i] for m in maxs), 3) for i in range(3)]
    sz = [round(bmax[i] - bmin[i], 3) for i in range(3)]
    vol = data.get("total", {}).get("volume_mm3", 0.0)
    return len(bodies), closed, bmin, sz, vol


def main() -> int:
    report: dict = {"masters": {}, "sweeps": {}, "ok": True}
    fails: list[str] = []

    print("=== MASTER DEFAULTS ===")
    expected = [
        ("desk_stand_master.sc", 53, [0.0, -10.0, -33.0], [1000.0, 600.0, 570.47]),
        ("desk_stand_tier3_c_master.sc", 77, [0.0, -10.0, -33.0], [1000.0, 600.0, 829.38]),
    ]
    for fname, exp_n, exp_min, exp_sz in expected:
        sc = ROOT / "master" / fname
        try:
            d = eval_master(sc)
            n, closed, bmin, sz, vol = bbox_summary(d)
            ok = (
                n == exp_n
                and closed == exp_n
                and all(abs(bmin[i] - exp_min[i]) <= BBOX_TOL for i in range(3))
                and all(abs(sz[i] - exp_sz[i]) <= BBOX_TOL for i in range(3))
            )
            interf = check_interference(sc)
            ocnt = interf.get("count", -1)
            report["masters"][fname] = {
                "bodies": n, "closed": closed, "bbox_min": bmin, "bbox_size": sz,
                "expected_size": exp_sz, "volume_mm3": round(vol, 2), "overlaps": ocnt, "ok": ok,
            }
            print(f"  [{'PASS' if ok else 'FAIL'}] {fname:30s} bodies={closed}/{n} min={bmin} size={sz} overlaps={ocnt}")
            if not ok:
                fails.append(f"master:{fname}")
                report["ok"] = False
        except Exception as e:
            report["masters"][fname] = {"ok": False, "error": str(e)}
            print(f"  [FAIL] {fname:30s} ERROR: {e}")
            fails.append(f"master:{fname}")
            report["ok"] = False

    print("\n=== MULTI-PARAMETER LIVE SWEEPS (desk_stand_tier3_c_master.sc) ===")
    t3m = ROOT / "master" / "desk_stand_tier3_c_master.sc"
    sweep_cases = [
        ("bay_w=260", {"bay_w": "260 mm"}, [1000.0, 600.0, 829.38]),
        ("bay_w=210", {"bay_w": "210 mm"}, [1000.0, 600.0, 829.38]),
        ("panel_w=310", {"panel_w": "310 mm"}, [1000.0, 620.0, 829.38]),
        ("body_h=280", {"body_h": "280 mm"}, [1000.0, 600.0, 871.56]),
        ("tier3_h=207.13", {"tier3_h": "207.13 mm"}, [1000.0, 600.0, 777.60]),
        ("base_h=24", {"base_h": "24 mm"}, [1000.0, 600.0, 833.78]),
        ("combo", {"bay_w": "260 mm", "panel_w": "270 mm", "tier3_h": "207.13 mm", "desk_t": "40 mm"}, [1000.0, 600.0, 784.60]),
    ]
    for label, pars, exp_sz in sweep_cases:
        try:
            d = eval_master(t3m, pars)
            n, closed, bmin, sz, vol = bbox_summary(d)
            ok = (
                n == 77
                and closed == 77
                and all(abs(sz[i] - exp_sz[i]) <= BBOX_TOL for i in range(3))
            )
            interf = check_interference(t3m, pars) if label in ("bay_w=260", "tier3_h=207.13") else {"count": None}
            ocnt = interf.get("count")
            report["sweeps"][label] = {
                "params": pars, "bodies": n, "closed": closed, "bbox_min": bmin,
                "bbox_size": sz, "expected_size": exp_sz, "overlaps": ocnt, "ok": ok,
            }
            ov_s = f" overlaps={ocnt}" if ocnt is not None else ""
            print(f"  [{'PASS' if ok else 'FAIL'}] {label:16s} bodies={closed}/{n} size={sz} (exp {exp_sz}){ov_s}")
            if not ok:
                fails.append(f"sweep:{label}")
                report["ok"] = False
        except Exception as e:
            report["sweeps"][label] = {"ok": False, "error": str(e)}
            print(f"  [FAIL] {label:16s} ERROR: {e}")
            fails.append(f"sweep:{label}")
            report["ok"] = False

    out_path = ROOT / "build" / "master_report.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"\nMaster Report -> {out_path.relative_to(ROOT)}")
    if fails:
        print(f"FAILED ({len(fails)}): {fails}", file=sys.stderr)
        return 1
    print("ALL MASTER CHECKS PASSED!")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
