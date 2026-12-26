#!/usr/bin/env python3
"""Generate all 5 linked SolidCraft assembly files in assemblies/*.sc."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import params as P
from sc_builder import (
    SCBuilder,
    mat_inv_rigid,
    mat_mul,
    mat_rot_x,
    mat_rot_z,
    mat_trans,
)

ASM_DIR = ROOT / "assemblies"


def _frame_matrix(k: int, m: int, z_level: float, bays: int) -> list[list[float]]:
    T = P.FRAME["thick"]
    PW = P.FRAME["panel_w"]
    fx = k * P.LAYOUT["pitch_x"]
    if k == bays:
        # Strict rigid transform (det = +1) keeping outermost face at fx + T
        return [
            [0.0, 0.0, -1.0, fx + T],
            [-1.0, 0.0, 0.0, m * PW + PW / 2.0],
            [0.0, 1.0, 0.0, z_level],
            [0.0, 0.0, 0.0, 1.0],
        ]
    return [
        [0.0, 0.0, 1.0, fx],
        [1.0, 0.0, 0.0, m * PW + PW / 2.0],
        [0.0, 1.0, 0.0, z_level],
        [0.0, 0.0, 0.0, 1.0],
    ]


def _base_matrix(k: int, m: int, bays: int) -> list[list[float]]:
    T = P.FRAME["thick"]
    PW = P.FRAME["panel_w"]
    fx = k * P.LAYOUT["pitch_x"]
    if k == bays:
        return [
            [0.0, -1.0, 0.0, fx + T],
            [1.0, 0.0, 0.0, m * PW],
            [0.0, 0.0, 1.0, 0.0],
            [0.0, 0.0, 0.0, 1.0],
        ]
    return [
        [0.0, 1.0, 0.0, fx],
        [-1.0, 0.0, 0.0, (m + 1) * PW],
        [0.0, 0.0, 1.0, 0.0],
        [0.0, 0.0, 0.0, 1.0],
    ]


def _base_seam_matrix(k: int, m: int, bays: int) -> list[list[float]]:
    T = P.FRAME["thick"]
    PW = P.FRAME["panel_w"]
    pad_l = P.FRAME["post_w"]
    fx = k * P.LAYOUT["pitch_x"]
    if k == bays:
        return [
            [0.0, -1.0, 0.0, fx + T],
            [1.0, 0.0, 0.0, (m + 1) * PW - pad_l],
            [0.0, 0.0, 1.0, 0.0],
            [0.0, 0.0, 0.0, 1.0],
        ]
    return [
        [0.0, 1.0, 0.0, fx],
        [-1.0, 0.0, 0.0, (m + 1) * PW + pad_l],
        [0.0, 0.0, 1.0, 0.0],
        [0.0, 0.0, 0.0, 1.0],
    ]


def _bracket_local_inv(full: bool, hand: int) -> list[list[float]]:
    peg_len = P.FRAME["thick"] if full else (P.FRAME["thick"] - P.BRACKET["mid_short"])
    py1 = P.BRACKET["plate_y1"]
    if hand > 0:
        m_print = mat_mul(mat_trans(peg_len, -P.BRACKET["peg_z0"], py1), mat_rot_x(-90.0))
    else:
        m_print = mat_mul(mat_trans(peg_len, P.BRACKET["plate_top"], py1), mat_rot_x(90.0))
    return mat_inv_rigid(m_print)


def build_t3_beam() -> SCBuilder:
    tb = P.T3_BEAM
    T = P.FRAME["thick"]
    bw = tb["bw"]
    z_top = tb["z_b_top"]
    cb_z_bot = tb["cb_z_bot"]
    end_l = tb["end_l"]
    mid_x0 = tb["mid_x0"]
    span_x = tb["span_x"]

    m_end_l = mat_inv_rigid(mat_mul(mat_trans(T, -cb_z_bot, bw), mat_rot_x(-90.0)))
    m_end_r = mat_mul(
        mat_trans(span_x, 0.0, 0.0),
        mat_inv_rigid(mat_mul(mat_trans(end_l, -cb_z_bot, bw), mat_rot_x(-90.0))),
    )
    m_mid = mat_inv_rigid(mat_mul(mat_trans(-mid_x0, z_top, 0.0), mat_rot_x(90.0)))

    b = SCBuilder("ds_t3_beam")
    b.insert_design("../parts/ds_t3_beam_end_l.sc", name="EndL", matrix=m_end_l, reuse=False)
    b.insert_design("../parts/ds_t3_beam_mid.sc", name="Mid", matrix=m_mid, reuse=False)
    b.insert_design("../parts/ds_t3_beam_end_r.sc", name="EndR", matrix=m_end_r, reuse=False)
    return b


def build_desk_stand() -> SCBuilder:
    L = P.LAYOUT
    F = P.FRAME
    BD = P.BOARD
    BC = P.BRACE_V2
    bays, levels, modules = L["bays"], L["levels"], L["modules"]
    shelf_bay, base_x_bay = L["shelf_bay"], L["base_x_bay"]
    T, PW, BH, z0 = L["T"], L["P"], L["BH"], L["z0"]
    pitch_x, stand_d = L["pitch_x"], L["stand_d"]
    use_brace, brace_pos = L["use_brace"], L["brace_pos"]

    def frame_kind(k: int) -> str:
        return "outer" if (k == 0 or k == bays) else "mid"

    def has_board(c: int, j: int) -> bool:
        return 0 <= c < bays and (c == shelf_bay or j == levels - 1)

    def is_bx_frame(k: int) -> bool:
        return base_x_bay >= 0 and k in (base_x_bay, base_x_bay + 1)

    b = SCBuilder("desk_stand")
    inserted: set[str] = set()

    def place_part(rel_path: str, name: str, matrix: list[list[float]]) -> None:
        reuse = rel_path in inserted
        inserted.add(rel_path)
        b.insert_design(rel_path, name=name, matrix=matrix, reuse=reuse)

    # 1. Frames & Bases
    for k in range(bays + 1):
        fk = frame_kind(k)
        f_path = f"../parts/ds_frame_{fk}.sc"
        for m in range(modules):
            for j in range(levels):
                place_part(f_path, f"Frame_{fk}_{k}_{m}_{j}", _frame_matrix(k, m, z0 + j * BH, bays))
            if not is_bx_frame(k):
                place_part("../parts/ds_base.sc", f"Base_{k}_{m}", _base_matrix(k, m, bays))

    if base_x_bay >= 0:
        bx_len = 2.0 * T + L["bay_w"]
        bx_x0 = base_x_bay * pitch_x
        place_part("../parts/ds_base_x.sc", "BaseX_Front", mat_trans(bx_x0, 0.0, 0.0))
        place_part(
            "../parts/ds_base_x.sc",
            "BaseX_Back",
            mat_mul(mat_trans(bx_x0 + bx_len, stand_d, 0.0), mat_rot_z(180.0)),
        )
        for k in (base_x_bay, base_x_bay + 1):
            for m in range(modules - 1):
                place_part("../parts/ds_base_seam.sc", f"BaseSeam_{k}_{m}", _base_seam_matrix(k, m, bays))

    # 2. Boards (A & B symmetric halves)
    bd_inv = mat_inv_rigid(mat_mul(mat_trans(0.0, BD["board_d"], BD["board_t"]), mat_rot_x(180.0)))
    bl = BD["board_l"]
    for j in range(levels):
        for c in range(bays):
            if not has_board(c, j):
                continue
            m_bay = mat_trans(c * pitch_x + T + BD["end_gap"], 0.0, z0 + (j + 1) * BH - BD["board_t"])
            if c % 2 == 1:
                m_bay = mat_mul(
                    m_bay,
                    mat_mul(mat_trans(bl / 2.0, PW, 0.0), mat_mul(mat_rot_z(180.0), mat_trans(-bl / 2.0, -PW, 0.0))),
                )
            place_part("../parts/ds_board.sc", f"BoardA_{c}_{j}", mat_mul(m_bay, bd_inv))
            m_b = mat_mul(m_bay, mat_mul(mat_trans(bl, 2.0 * PW, 0.0), mat_rot_z(180.0)))
            place_part("../parts/ds_board.sc", f"BoardB_{c}_{j}", mat_mul(m_b, bd_inv))

    # 3. Brackets (matching desk_stand.scad BRACKETS table)
    beams = [(0.0, 1, True), (PW, -1, False), (PW, 1, False), (2.0 * PW, -1, True)]
    bk_all = []
    for j in range(levels):
        for c in range(bays):
            if not has_board(c, j):
                continue
            for side in (0, 1):
                for bi, (by, hy, screw) in enumerate(beams):
                    k = c + side
                    hx = 1 if side == 0 else -1
                    full = frame_kind(k) == "outer" or not has_board(c + (1 if side == 1 else -1), j)
                    bx = k * pitch_x + (T if side == 0 else 0.0)
                    bz = z0 + (j + 1) * BH
                    bk_all.append((bx, by, bz, hx, hy, full, screw, c, j, bi, side))

    brace_j = levels + brace_pos[1] if brace_pos[1] < 0 else brace_pos[1]

    def is_braced(bk: tuple) -> bool:
        return use_brace and bk[7] == brace_pos[0] and bk[8] == brace_j and bk[9] == brace_pos[2]

    brace_bk = [bk for bk in bk_all if is_braced(bk)]
    brace_bot_bk = [
        (bk[0], bk[1], bk[2] + BC["dz"], bk[3], bk[4], True, True, bk[7], bk[8], bk[9], bk[10])
        for bk in brace_bk
    ] if use_brace else []
    all_brackets = bk_all + brace_bot_bk

    for idx, (bx, by, bz, hx, hy, full, screw, *_rest) in enumerate(all_brackets):
        hand = hx * hy
        if full:
            pname = f"ds_bracket_full{'' if screw else '_seam'}{'' if hand > 0 else '_m'}"
        else:
            pname = f"ds_mid_{'r' if hand > 0 else 'l'}{'' if screw else '_seam'}"
        m_loc = _bracket_local_inv(full, hand)
        m_w = mat_mul(mat_trans(bx, by, bz), mat_rot_z(0.0 if hx > 0 else 180.0))
        place_part(f"../parts/{pname}.sc", f"Brk_{idx}_{pname[3:]}", mat_mul(m_w, m_loc))

    # 4. Brace v2 + Tie beam
    if use_brace:
        l_bk = brace_bk[0]
        rx, ry, rz, _hx, hy = l_bk[0], l_bk[1], l_bk[2], l_bk[3], l_bk[4]
        assert hy > 0, "brace_v2 assembly expects front-facing (+Y) position to keep det=+1"
        bc_inv = mat_inv_rigid(mat_mul(mat_trans(-BC["side_gap"], -BC["z_bot"], BC["Y1"]), mat_rot_x(-90.0)))
        place_part("../parts/ds_brace_v2.sc", "BraceV2", mat_mul(mat_trans(rx, ry, rz), bc_inv))
        tb_inv = mat_inv_rigid(
            mat_mul(mat_trans(0.0, P.TIE_BEAM["beam_d"], P.TIE_BEAM["board_t"]), mat_rot_x(180.0))
        )
        place_part(
            "../parts/ds_tie_beam.sc",
            "TieBeam",
            mat_mul(mat_trans(rx + BD["end_gap"], ry, rz + BC["dz"] - P.TIE_BEAM["board_t"]), tb_inv),
        )

    return b


def build_desk_stand_on_desk() -> SCBuilder:
    L = P.LAYOUT
    b = SCBuilder("desk_stand_on_desk")
    m_desk = mat_mul(mat_trans(L["desk_l"], L["desk_y0"], -L["desk_t"]), mat_rot_z(90.0))
    b.insert_design(
        "../parts/desk_panel.sc",
        name="DeskPanel",
        matrix=m_desk,
        parameters={"panel_t": f"{L['desk_t']} mm"},
    )
    b.insert_design("./desk_stand.sc", name="DeskStand", structure=True)
    return b


def build_desk_stand_tier3_c() -> SCBuilder:
    L = P.LAYOUT
    TB = P.T3_BEAM
    TT = P.T3_TOP
    MC = P.MID_CAP
    bays, modules = L["bays"], L["modules"]
    T, PW, z2, z3, span_x, stand_d = L["T"], L["P"], L["z2"], L["z3"], L["span_x"], L["stand_d"]
    pitch_x = L["pitch_x"]

    b = SCBuilder("desk_stand_tier3_c")
    # 1. Base 2-tier stand subassembly
    b.insert_design("./desk_stand.sc", name="DeskStand", structure=True)

    # 2. Tier 3 outer-column frames (4x ds_frame_mid)
    inserted: set[str] = set()

    def place_part(rel_path: str, name: str, matrix: list[list[float]], structure: bool | None = None) -> None:
        reuse = rel_path in inserted
        inserted.add(rel_path)
        b.insert_design(rel_path, name=name, matrix=matrix, reuse=reuse, structure=structure)

    for k in (0, bays):
        for m in range(modules):
            place_part("../parts/ds_frame_mid.sc", f"T3Frame_{k}_{m}", _frame_matrix(k, m, z2, bays))

    # 3. Four Tier 3 truss beam subassemblies
    y_off = TB["beam_y_off"]
    seam_y = TB["beam_seam_y"]
    beam_placements = [
        ("Front", mat_trans(T, y_off, z3)),
        ("SeamA", mat_mul(mat_trans(T + span_x, seam_y, z3), mat_rot_z(180.0))),
        ("SeamB", mat_trans(T, PW + y_off, z3)),
        ("Back", mat_mul(mat_trans(T + span_x, 2.0 * PW - y_off, z3), mat_rot_z(180.0))),
    ]
    for tag, m_b in beam_placements:
        place_part("./ds_t3_beam.sc", f"T3Beam_{tag}", m_b, structure=True)

    # 4. Four universal flush top tiles
    tile_inv = mat_inv_rigid(mat_mul(mat_trans(0.0, TT["tile_d"], 0.0), mat_rot_x(180.0)))
    for ix in (0, 1):
        for iy in (0, 1):
            tx = T + P.BOARD["end_gap"] + ix * (TT["tile_w"] + TB["tile_gap"])
            ty = 0.0 if iy == 0 else stand_d
            if iy == 1:
                m_t = mat_mul(mat_trans(tx + TT["tile_w"], ty, z3), mat_rot_z(180.0))
            else:
                m_t = mat_trans(tx, ty, z3)
            place_part("../parts/ds_t3_top_tile.sc", f"TopTile_{ix}_{iy}", mat_mul(m_t, tile_inv))

    # 5. Four mid-column blind cap plugs
    cap_inv = mat_inv_rigid(mat_mul(mat_trans(MC["cap_size"] / 2.0, MC["cap_size"] / 2.0, MC["cap_t"]), mat_rot_x(180.0)))
    for m in range(modules):
        for bi, back in enumerate((False, True)):
            cy = m * PW + (PW - P.FRAME["slot_off"] if back else P.FRAME["slot_off"])
            place_part(
                "../parts/ds_t3_mid_cap.sc",
                f"MidCap_{m}_{bi}",
                mat_mul(mat_trans(pitch_x + T / 2.0, cy, z2), cap_inv),
            )
    return b


def build_desk_stand_tier3_c_on_desk() -> SCBuilder:
    L = P.LAYOUT
    b = SCBuilder("desk_stand_tier3_c_on_desk")
    m_desk = mat_mul(mat_trans(L["desk_l"], L["desk_y0"], -L["desk_t"]), mat_rot_z(90.0))
    b.insert_design(
        "../parts/desk_panel.sc",
        name="DeskPanel",
        matrix=m_desk,
        parameters={"panel_t": f"{L['desk_t']} mm"},
    )
    b.insert_design("./desk_stand_tier3_c.sc", name="DeskStandT3C", structure=True)
    return b


BUILDERS = {
    "ds_t3_beam": build_t3_beam,
    "desk_stand": build_desk_stand,
    "desk_stand_on_desk": build_desk_stand_on_desk,
    "desk_stand_tier3_c": build_desk_stand_tier3_c,
    "desk_stand_tier3_c_on_desk": build_desk_stand_tier3_c_on_desk,
}


def main() -> int:
    ap = argparse.ArgumentParser(description="Build linked SolidCraft assemblies")
    ap.add_argument("assemblies", nargs="*", help="Assembly names (default: all)")
    ap.add_argument("--keep-scripts", action="store_true")
    args = ap.parse_args()

    targets = args.assemblies if args.assemblies else list(BUILDERS.keys())
    unknown = [t for t in targets if t not in BUILDERS]
    if unknown:
        print(f"Unknown assembly(s): {unknown}", file=sys.stderr)
        return 2

    ASM_DIR.mkdir(parents=True, exist_ok=True)
    for name in targets:
        out_sc = ASM_DIR / f"{name}.sc"
        script_path = (ROOT / "build" / "scripts" / f"asm_{name}.json") if args.keep_scripts else (ASM_DIR / f"._{name}.script.json")
        keep = args.keep_scripts
        print(f">> building assembly: {name} -> {out_sc.relative_to(ROOT)}", flush=True)
        # Note: --script-relative resolves ../parts/*.sc from the script's directory!
        # Put temporary script inside assemblies/ so relative paths match the saved .sc!
        builder = BUILDERS[name]()
        run_script = ASM_DIR / f"._{name}.script.json"
        import json
        run_script.write_text(json.dumps(builder.to_dict(), indent=2), encoding="utf-8")
        try:
            import subprocess
            proc = subprocess.run(
                [
                    "/opt/homebrew/bin/solidcraft-cli",
                    "run",
                    str(run_script),
                    "--script-relative",
                    "--save",
                    str(out_sc),
                    "--validation",
                    "each_feature",
                    "--quiet",
                ],
                capture_output=True,
                text=True,
            )
            if proc.returncode != 0:
                raise RuntimeError(
                    f"solidcraft-cli failed for assembly {name} (rc={proc.returncode}):\n"
                    f"STDOUT: {proc.stdout}\nSTDERR: {proc.stderr}"
                )
            if keep:
                script_path.parent.mkdir(parents=True, exist_ok=True)
                script_path.write_text(run_script.read_text(encoding="utf-8"), encoding="utf-8")
        finally:
            if run_script.exists():
                run_script.unlink()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
