#!/usr/bin/env python3
"""Generate single-file, 100% expression-driven Top-Down SolidCraft master assemblies.

Outputs:
  master/desk_stand_master.sc          (2-tier stand + desktop, 53 bodies, zero external links)
  master/desk_stand_tier3_c_master.sc  (3-tier Plan C stand + desktop, 77 bodies, zero external links)
"""
from __future__ import annotations

import argparse
import json
import math
import subprocess
import sys
from pathlib import Path
from typing import Sequence

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import params as P
from sc_builder import (
    SCBuilder,
    SOLIDCRAFT_CLI,
    add_expr,
    expr_str,
    neg_expr,
    sub_expr,
)

MASTER_DIR = ROOT / "master"

# Pure rigid 3x3 rotation matrices (all det = +1)
R_ID = [[1, 0, 0], [0, 1, 0], [0, 0, 1]]
R_Z180 = [[-1, 0, 0], [0, -1, 0], [0, 0, 1]]
R_Z90 = [[0, -1, 0], [1, 0, 0], [0, 0, 1]]
R_ZM90 = [[0, 1, 0], [-1, 0, 0], [0, 0, 1]]
# Frame print (X=panel_w, Y=body_h, Z=thick) -> Stand (X=thick, Y=panel_w, Z=body_h)
R_FRAME_L = [[0, 0, 1], [1, 0, 0], [0, 1, 0]]
R_FRAME_R = [[0, 0, -1], [-1, 0, 0], [0, 1, 0]]


def hex_ang_for_axis(axis_dir: str, openscad_ang: float) -> float:
    """Map OpenSCAD hexagon(f, ang) to SolidCraft circumscribed polygon angle on axis plane."""
    if axis_dir in ("+x", "-x"):
        return round(openscad_ang % 60.0, 6)
    return round((openscad_ang + 30.0) % 60.0, 6)


def add_root_parameters(b: SCBuilder, include_tier3: bool) -> None:
    """Register all driving favorite parameters and derived formulas at root level."""
    L = P.LAYOUT
    F = P.FRAME
    BD = P.BOARD
    BK = P.BRACKET
    TB = P.TIE_BEAM
    BC = P.BRACE_V2
    BS = P.BASE
    T3 = P.T3_BEAM
    TT = P.T3_TOP
    MC = P.MID_CAP

    # --- Favorites (Primary Top-Down Driving Parameters) ---
    b.param("bay_w", f"{L['bay_w']} mm", "格内净宽 (建议 200~300 mm)", favorite=True)
    b.param("panel_w", f"{F['panel_w']} mm", "侧框进深/单块层板进深 (建议 240~320 mm)", favorite=True)
    b.param("body_h", f"{F['body_h']} mm", "1-2层侧框高度 (建议 220~300 mm)", favorite=True)
    if include_tier3:
        b.param("tier3_h", f"{L['tier3_h']} mm", "第3层侧框高度 (建议 155~300 mm，自动增减插孔数)", favorite=True)
    b.param("thick", f"{F['thick']} mm", "侧框厚度 (建议 25~34 mm)", favorite=True)
    b.param("base_h", f"{BS['base_h']} mm", "底座高度 (建议 15~28 mm)", favorite=True)
    b.param("board_t", f"{BD['board_t']} mm", "层板总高 (含端梁)", favorite=True)
    b.param("deck_t", f"{BD['deck_t']} mm", "层板面板厚", favorite=True)
    if include_tier3:
        b.param("tile_deck_t", f"{T3['tile_deck_t']} mm", "第3层顶板面板厚", favorite=True)
        b.param("tile_rib_h", f"{TT['tile_rib_h']} mm", "第3层顶板加强筋高", favorite=True)
        b.param("beam_mid_h", f"{T3['beam_mid_h']} mm", "第3层桁架梁跨中高度", favorite=True)
    b.param("desk_w", f"{L['desk_w']} mm", "桌面宽度 (Y)", favorite=True)
    b.param("desk_l", f"{L['desk_l']} mm", "桌面长度 (X)", favorite=True)
    b.param("desk_t", f"{L['desk_t']} mm", "桌面厚度 (Z)", favorite=True)

    # --- Desktop ---
    b.param("corner_r", f"{P.PANEL['corner_r']} mm", "桌面四角圆角")
    b.param("edge_r", f"{P.PANEL['edge_r']} mm", "桌面上下棱倒圆")

    # --- Frame constants ---
    b.param("post_w", f"{F['post_w']} mm", "立柱宽")
    b.param("post_ch", f"{F['post_ch']} mm", "立柱倒角")
    b.param("slot_off", f"{F['slot_off']} mm", "插孔中心距立柱外侧")
    b.param("slot_w", f"{F['slot_w']} mm", "插孔宽")
    b.param("slot_l", f"{F['slot_l']} mm", "插孔长")
    b.param("slot_cc", f"{F['slot_cc']} mm", "插孔切角")
    b.param("slot_ch", f"{F['slot_ch']} mm", "插孔倒角")
    b.param("slot_first", f"{F['slot_first']} mm", "首孔中心离板底")
    b.param("slot_pitch", f"{F['slot_pitch']} mm", "插孔节距")
    b.param("screw_f", f"{F['screw_f']} mm", "螺丝孔六角对边")
    b.param("csk_d", f"{F['csk_d']} mm", "沉头外径")
    b.param("socket_f", f"{F['socket_f']} mm", "插槽六角对边")
    b.param("socket_depth", f"{F['socket_depth']} mm", "插槽深度")
    b.param("socket_ch", f"{F['socket_ch']} mm", "插槽入口倒角")
    b.param("peg_f", f"{F['peg_f']} mm", "插销六角对边")
    b.param("peg_t", f"{F['peg_t']} mm", "插销截平厚")
    b.param("peg_len", f"{F['peg_len']} mm", "插销伸出长")
    b.param("peg_tip_ch", f"{F['peg_tip_ch']} mm", "插销端倒角")
    b.param("peg_base_ch", f"{F['peg_base_ch']} mm", "插销根外扩")
    b.param("pin_f", f"{F['pin_f']} mm", "销孔六角对边")
    b.param("pin_off", f"{F['pin_off']} mm", "销孔中心距顶/底")
    b.param("pin_ch", f"{F['pin_ch']} mm", "销孔倒角")
    b.param("bar_top", f"{F['bar_top']} mm", "横梁厚")
    b.param("bar_h_top", f"{F['bar_h_top']} mm", "上横梁高")
    b.param("bar_h_bot", f"{F['bar_h_bot']} mm", "下横梁高")
    b.param("pocket_rim", f"{F['pocket_rim']} mm", "横梁凹槽留边")
    b.param("pocket_depth", f"{F['pocket_depth']} mm", "横梁凹槽深")
    b.param("rib_angle", f"{F['rib_angle']} deg", "横梁斜筋角")
    b.param("rib_pitch", f"{F['rib_pitch']} mm", "横梁斜筋节距")
    b.param("small_ch", f"{F['small_ch']} mm", "小倒角")
    b.param("brace_top", f"{F['brace_top']} mm", "X斜撑厚")
    b.param("brace_w", f"{F['brace_w']} mm", "X斜撑条宽")
    b.param("lip_w", f"{F['lip_w']} mm", "凸棱宽")
    b.param("lip_h", f"{F['lip_h']} mm", "凸棱高")
    b.param("lip_ch", f"{F['lip_ch']} mm", "凸棱倒角")

    # --- Base constants ---
    b.param("seat_gap", f"{BS['seat_gap']} mm", "底座与侧框间隙")
    b.param("base_bot_ch", f"{BS['bot_ch']} mm", "底座底倒角")
    b.param("base_slot_wall", f"{BS['slot_wall']} mm", "底座减重槽壁厚")
    b.param("base_slot_top", f"{BS['slot_top']} mm", "底座减重槽顶厚")
    b.param("base_slot_roof_ch", f"{BS['slot_roof_ch']} mm", "底座槽顶收口")
    b.param("base_slot_ch", f"{BS['slot_ch']} mm", "底座槽口倒角")
    b.param("base_slot_rib_w", f"{BS['slot_rib_w']} mm", "底座隔筋厚")

    # --- Board constants ---
    b.param("end_gap", f"{BD['end_gap']} mm", "层板端隙")
    b.param("beam_w", f"{BD['beam_w']} mm", "层板端梁厚")
    b.param("beam_ch", f"{BD['beam_ch']} mm", "层板端梁外倒角")
    b.param("beam_in_ch", f"{BD['beam_in_ch']} mm", "层板端梁内底倒角")
    b.param("deck_fil", f"{BD['deck_fil']} mm", "层板内角加强斜角")
    b.param("rib_w_top", f"{BD['rib_w_top']} mm", "加强筋根宽")
    b.param("rib_w_bot", f"{BD['rib_w_bot']} mm", "加强筋底宽")
    b.param("rib_h", f"{BD['rib_h']} mm", "加强筋高")
    b.param("rib_hole_f", f"{BD['rib_hole_f']} mm", "筋孔六角对边")
    b.param("rib_hole_drop", f"{BD['rib_hole_drop']} mm", "筋孔中心距板顶")
    b.param("rib_hole_pitch", f"{BD['rib_hole_pitch']} mm", "筋孔节距")
    b.param("bolt_d", f"{BD['bolt_d']} mm", "M5过孔径")
    b.param("bolt_csk_d", f"{BD['bolt_csk_d']} mm", "M5沉头外径")
    b.param("nut_f", f"{BD['nut_f']} mm", "M5螺母槽对边")
    b.param("nut_depth", f"{BD['nut_depth']} mm", "M5螺母槽深")
    b.param("bd_screw_x", f"{BD['screw_x']} mm", "层板端梁螺孔距端面")

    # --- Bracket & Brace v2 constants ---
    b.param("bk_plate_w", f"{BK['plate_w']} mm", "托架立板宽")
    b.param("bk_seat_y0", f"{BK['seat_y0']} mm", "托架座前端Y")
    b.param("bk_beam_gap", f"{BK['beam_gap']} mm", "托架与端梁间隙")
    b.param("bk_top_gap", f"{BK['top_gap']} mm", "托架顶间隙")
    b.param("bk_peg_clear", f"{BK['peg_clear']} mm", "托架插销间隙")
    b.param("bk_mid_gap", f"{BK['mid_gap']} mm", "半插销中缝")
    b.param("bk_mid_short", f"{BK['mid_short']} mm", "半插销缩短量")
    b.param("bk_edge_ch", f"{BK['edge_ch']} mm", "托架外棱倒角")
    b.param("bk_slope_ch", f"{BK['slope_ch']} mm", "托架斜底倒角")
    b.param("tb_flange_ch", f"{TB['flange_ch']} mm", "固定梁挂耳倒角")
    b.param("tb_back_gap", f"{TB['back_gap']} mm", "固定梁后端避让")
    b.param("bc_t", f"{BC['brace_t']} mm", "十字支撑厚")
    b.param("bc_side_gap", f"{BC['side_gap']} mm", "十字支撑端隙")
    b.param("bc_bar_w", f"{BC['bar_w']} mm", "十字支撑条宽")
    b.param("bc_bar_ch", f"{BC['bar_ch']} mm", "十字支撑倒角")
    b.param("bc_pad_clear", f"{BC['pad_clear']} mm", "支撑接触区留边")
    b.param("bc_pkt_rim", f"{BC['pocket_rim']} mm", "支撑减重槽留边")
    b.param("bc_pkt_depth", f"{BC['pocket_depth']} mm", "支撑减重槽深")
    b.param("bc_pkt_ch", f"{BC['pocket_ch']} mm", "支撑槽口倒角")
    b.param("bc_hole_d", f"{BC['hole_d']} mm", "支撑减重圆孔径")
    b.param("bc_hole_gap", f"{BC['hole_gap']} mm", "支撑孔边留距")

    # --- Derived Layout ---
    b.param("pitch_x", "thick + bay_w", "侧框列距")
    b.param("stand_w", "3 * thick + 2 * bay_w", "立架总宽 (X)")
    b.param("stand_d", "2 * panel_w", "立架总深 (Y)")
    b.param("span_x", "thick + 2 * bay_w", "第3层净跨")
    b.param("z0", "base_h + seat_gap", "1层侧框底Z")
    b.param("z1", "z0 + body_h", "2层侧框底Z")
    b.param("z2", "z0 + 2 * body_h", "2层侧框顶Z")
    b.param("desk_y0", "-(desk_w - stand_d) / 2", "桌面Y偏移")

    # --- Derived Frame (1-2 tier) ---
    b.param("open_w", "panel_w - 2 * post_w", "侧框开口宽")
    b.param("slot_x", "panel_w / 2 - slot_off", "插孔中心|X|")
    b.param("slot_n", "floor((body_h - socket_depth - slot_l / 2 - slot_first) / slot_pitch) + 1", "1-2层插孔数")
    b.param("slot_top_y", "slot_first + (slot_n - 1) * slot_pitch", "1-2层最上孔Y")
    b.param("rib_h_fr", "pocket_depth - small_ch", "横梁斜筋高")
    b.param("rib_w_fr", "rib_pitch / 2 * sin(rib_angle)", "横梁斜筋法向宽")
    b.param("open_h", "body_h - bar_h_top - bar_h_bot", "1-2层X斜撑开口高")
    b.param("xb_a", "open_w / 2", "X斜撑半宽")
    b.param("xb_b", "open_h / 2", "X斜撑半高")
    b.param("xb_hyp", "hypot(xb_a, xb_b)", "X斜撑对角半长")
    b.param("xb_y0", "(brace_w / 2) * xb_hyp / xb_a", "上下三角顶点距中")
    b.param("xb_x0", "(brace_w / 2) * xb_hyp / xb_b", "左右三角顶点距中")
    b.param("xb_xb", "(xb_b - xb_y0) * xb_a / xb_b", "上下三角底半宽")
    b.param("xb_yb", "xb_b - (xb_b / xb_a) * xb_x0", "左右三角底半高")
    b.param("xb_lip_diag", "lip_w * xb_hyp / xb_a", "斜边竖向偏置")
    b.param("xb_lip_diag_x", "lip_w * xb_hyp / xb_b", "斜边横向偏置")

    # --- Derived Base ---
    b.param("base_pin_z", "base_h + seat_gap - pin_off", "底座销孔Z")
    b.param("base_slot_w", "bar_top - 2 * base_slot_wall", "底座减重槽宽")
    b.param("base_slot_depth", "base_h - base_slot_top", "底座减重槽深")
    b.param("base_cell_l", "(open_w - 2 * base_slot_wall - 3 * base_slot_rib_w) / 4", "纵向底座单槽长")
    b.param("basex_cell_l", "(bay_w - 2 * base_slot_wall - 3 * base_slot_rib_w) / 4", "横向底脚单槽长")
    b.param("base_x_len", "2 * thick + bay_w", "横向底脚全长")

    # --- Derived Board ---
    b.param("board_l", "bay_w - 2 * end_gap", "层板长度")
    b.param("deck_z", "board_t - deck_t", "层板面板底Z")
    b.param("rib_k", "board_l / 229.4 mm", "层板筋位比例")
    b.param("rib_x0", "board_l / 2 - 80.7 mm * rib_k", "筋0中心X")
    b.param("rib_x1", "board_l / 2 - 27.76 mm * rib_k", "筋1中心X")
    b.param("rib_x2", "board_l / 2 + 27.76 mm * rib_k", "筋2中心X")
    b.param("rib_x3", "board_l / 2 + 80.7 mm * rib_k", "筋3中心X")
    b.param("bolt_x0", "(rib_x0 + rib_x1) / 2", "拼缝螺栓0 X")
    b.param("bolt_x1", "(rib_x2 + rib_x3) / 2", "拼缝螺栓1 X")
    b.param("rib_hole_y0", "panel_w / 2 - 3.5 * rib_hole_pitch", "首筋孔Y")
    b.param("bd_screw_z", "board_t / 2", "端梁螺孔Z")

    # --- Derived Bracket & Brace v2 ---
    b.param("bk_slot_z", "slot_top_y - body_h", "顶插孔相对层顶Z")
    b.param("peg_y0", "slot_off - slot_w / 2 + bk_peg_clear", "托架插销Y0")
    b.param("peg_y1", "slot_off + slot_w / 2 - bk_peg_clear", "托架插销Y1")
    b.param("peg_z0", "bk_slot_z - slot_l / 2 + bk_peg_clear", "托架插销Z0")
    b.param("peg_z1", "bk_slot_z + slot_l / 2 - bk_peg_clear", "托架插销Z1")
    b.param("peg_cc", "slot_cc - bk_peg_clear / 2", "托架插销切角")
    b.param("plate_y0", "beam_w + bk_beam_gap", "托架立板前Y")
    b.param("plate_y1", "peg_y1", "托架立板后Y")
    b.param("plate_top", "-(deck_t + bk_top_gap)", "托架立板顶Z")
    b.param("top_fz0", "-deck_t - deck_fil + (plate_y0 - beam_w) - bk_top_gap * sqrt(2)", "内角避让起Z")
    b.param("top_fy1", "plate_y0 + (plate_top - top_fz0)", "内角避让止Y")
    b.param("seat_top", "-board_t", "托架座顶Z")
    b.param("bk_screw_x", "end_gap + bd_screw_x", "托架螺孔X")
    b.param("bk_screw_z", "seat_top + bd_screw_z", "托架螺孔Z")
    b.param("bk_z_low", "peg_z0 - 1 mm", "托架底层余量Z")
    b.param("brace_dz", "-4 * slot_pitch", "十字支撑跨距DZ")
    b.param("slope_ang", "atan2(-brace_dz, bay_w)", "斜撑倾角")
    b.param("slope_z0", "bk_slot_z - (bc_bar_w / 2) / cos(slope_ang)", "斜底起Z")
    b.param("slope_x0", "max(0 mm, (peg_z0 - slope_z0) / tan(slope_ang))", "斜底拐点X")
    b.param("slope_z1", "slope_z0 + bk_plate_w * tan(slope_ang)", "斜底止Z")
    b.param("tb_beam_d", "plate_y1 - tb_back_gap", "固定梁挂耳总深")
    b.param("bc_y0", "plate_y1", "十字支撑前Y")
    b.param("bc_y1", "plate_y1 + bc_t", "十字支撑后Y")
    b.param("bc_z_bot_c", "bk_slot_z + brace_dz", "下孔中心Z")
    b.param("bc_z_bot", "peg_z0 + brace_dz", "支撑底Z")
    b.param("bc_bar_len", "hypot(bay_w, -brace_dz)", "斜撑对角长")
    b.param("bc_ca", "cos(slope_ang)", "斜撑cos")
    b.param("bc_sa", "sin(slope_ang)", "斜撑sin")
    b.param("bc_x_pkt0", "bk_plate_w + bc_pad_clear + bc_pkt_rim", "减重槽端X")
    b.param("bc_cross_s", "(bc_bar_w / 2) * (1 / sin(2 * slope_ang) + 1 / tan(2 * slope_ang))", "交叉区半长")
    b.param("bc_hs0", "bc_cross_s + bc_hole_d / 2 + bc_hole_gap", "首个圆孔s")
    b.param("bc_hs1", "(bay_w / 2 - bc_x_pkt0 - bc_hole_gap - bc_hole_d / 2) / bc_ca", "最外圆孔s")

    # --- Tier 3 Plan C parameters ---
    if include_tier3:
        b.param("z3", "z2 + tier3_h", "第3层侧框顶Z")
        b.param("t3_bw", f"{T3['bw']} mm", "桁架梁厚 (Y)")
        b.param("t3_chord_t", f"{T3['chord_t']} mm", "桁架弦厚")
        b.param("t3_end_l", f"{T3['end_l']} mm", "端段伸入净跨长")
        b.param("t3_lap_l", f"{T3['lap_l']} mm", "半搭接长")
        b.param("t3_lap_clear", f"{T3['lap_clear']} mm", "半搭接Y间隙")
        b.param("t3_lap_x_clear", f"{T3['lap_x_clear']} mm", "半搭接X间隙")
        b.param("t3_peg_clear", f"{T3['cb_peg_clear']} mm", "梁插销间隙")
        b.param("t3_win_r", f"{T3['win_r']} mm", "桁架窗口圆角")
        b.param("t3_beam_ch", f"{T3['beam_ch']} mm", "桁架外棱倒角")
        b.param("t3_win_ch", f"{T3['win_ch']} mm", "桁架窗口倒角")
        b.param("t3_tile_gap", f"{T3['tile_gap']} mm", "顶板拼缝间隙")
        b.param("t3_tile_hole_x", f"{T3['tile_hole_x']} mm", "顶板螺孔距端")
        b.param("t3_nut_depth", f"{T3['nut_depth']} mm", "桁架螺母槽深")
        b.param("t3_lap_dx", f"{T3['lap_dx']} mm", "搭接孔边距")
        b.param("t3_rib_w", f"{TT['tile_rib_w']} mm", "顶板加强筋宽")
        b.param("t3_tile_ch", f"{TT['tile_ch']} mm", "顶板顶倒角")
        b.param("t3_tile_bot_ch", f"{TT['tile_bot_ch']} mm", "顶板底倒角")
        b.param("t3_rib_ch", f"{TT['rib_ch']} mm", "顶板筋倒角")
        b.param("cap_size", f"{MC['cap_size']} mm", "中柱盲塞边长")
        b.param("cap_t", f"{MC['cap_t']} mm", "中柱盲塞厚")
        b.param("cap_ch", f"{MC['cap_ch']} mm", "中柱盲塞倒角")

        # Derived Tier 3
        b.param("t3_slot_n", "floor((tier3_h - socket_depth - slot_l / 2 - slot_first) / slot_pitch) + 1", "第3层插孔数")
        b.param("t3_slot_top_y", "slot_first + (t3_slot_n - 1) * slot_pitch", "第3层最上孔Y")
        b.param("t3_open_h", "tier3_h - bar_h_top - bar_h_bot", "第3层X斜撑开口高")
        b.param("t3_xb_b", "t3_open_h / 2", "第3层X斜撑半高")
        b.param("t3_xb_hyp", "hypot(xb_a, t3_xb_b)", "第3层X斜撑对角半长")
        b.param("t3_xb_y0", "(brace_w / 2) * t3_xb_hyp / xb_a", "第3层上下三角顶点距中")
        b.param("t3_xb_x0", "(brace_w / 2) * t3_xb_hyp / t3_xb_b", "第3层左右三角顶点距中")
        b.param("t3_xb_xb", "(t3_xb_b - t3_xb_y0) * xb_a / t3_xb_b", "第3层上下三角底半宽")
        b.param("t3_xb_yb", "t3_xb_b - (t3_xb_b / xb_a) * t3_xb_x0", "第3层左右三角底半高")
        b.param("t3_xb_lip_diag", "lip_w * t3_xb_hyp / xb_a", "第3层斜边竖向偏置")
        b.param("t3_xb_lip_diag_x", "lip_w * t3_xb_hyp / t3_xb_b", "第3层斜边横向偏置")

        b.param("t3_z_top", "-tile_deck_t", "桁架梁顶Z")
        b.param("t3_z_bot", "t3_z_top - beam_mid_h", "桁架梁底Z")
        b.param("t3_cb_t", "slot_w - 2 * t3_peg_clear", "梁插销厚")
        b.param("t3_cb_h", "slot_l - 2 * t3_peg_clear", "梁插销高")
        b.param("t3_cb_cc", "slot_cc - t3_peg_clear / 2", "梁插销切角")
        b.param("t3_slot_z0", "t3_slot_top_y - tier3_h", "梁上插孔Z")
        b.param("t3_slot_z1", "t3_slot_z0 - slot_pitch", "梁下插孔Z")
        b.param("t3_cb_z_bot", "t3_slot_z1 - t3_cb_h / 2", "端腋底Z")
        b.param("t3_beam_y_back", "slot_off + t3_cb_t / 2", "前梁背面Y")
        b.param("t3_beam_y_off", "t3_beam_y_back - t3_bw", "前梁前面Y")
        b.param("t3_beam_cy", "t3_beam_y_off + t3_bw / 2", "前梁中心Y")
        b.param("t3_beam_seam_y", "panel_w - t3_beam_y_off", "中缝A梁背面Y")
        b.param("t3_end_full_l", "t3_end_l - t3_lap_l", "端腋全厚长")
        b.param("t3_lap_end_t", "t3_bw / 2", "端段搭接厚")
        b.param("t3_lap_mid_t", "t3_bw / 2 - t3_lap_clear", "中段搭接舌厚")
        b.param("t3_lap_x0", "t3_end_full_l + t3_lap_dx", "左搭接孔0 X")
        b.param("t3_lap_x1", "t3_end_l - t3_lap_dx", "左搭接孔1 X")
        b.param("t3_lap_z0", "t3_z_top - t3_chord_t", "搭接上孔Z")
        b.param("t3_lap_z1", "t3_z_bot + t3_chord_t", "搭接下孔Z")
        b.param("t3_mid_x0", "t3_end_full_l + t3_lap_x_clear", "中段总起X")
        b.param("t3_mid_x1", "span_x - t3_mid_x0", "中段总止X")
        b.param("t3_mid_body_x0", "t3_end_l + t3_lap_x_clear", "中段实体起X")
        b.param("t3_mid_body_x1", "span_x - t3_mid_body_x0", "中段实体止X")
        b.param("t3_mid_cx", "span_x / 2", "跨中中心X")
        b.param("tile_w", "(span_x - 2 * end_gap - t3_tile_gap) / 2", "顶板宽 (X)")
        b.param("tile_d", "(stand_d - t3_tile_gap) / 2", "顶板深 (Y)")
        b.param("t3_top_hole_end_x", "end_gap + t3_tile_hole_x", "端段顶弦螺孔X")
        b.param("t3_top_hole_mid_x0", "end_gap + tile_w - t3_tile_hole_x", "中段顶弦螺孔0 X")
        b.param("t3_top_hole_mid_x1", "end_gap + tile_w + t3_tile_gap + t3_tile_hole_x", "中段顶弦螺孔1 X")
        b.param("t3_rib_y0", "t3_beam_y_back + 3 mm", "顶板筋前Y")
        b.param("t3_rib_y1", "panel_w - t3_beam_y_back - 3 mm", "顶板筋后Y")
        b.param("t3_rib_x0", "6 mm - t3_rib_w / 2", "顶板筋左X")
        b.param("t3_rib_x1", "tile_w - 6 mm + t3_rib_w / 2", "顶板筋右X")
        b.param("t3_rib_step", "(tile_w - 12 mm) / 4", "顶板筋节距")


def draw_chamf_rect_expr(b: SCBuilder, cx: str, cy: str, w: str, h: str, c: str) -> None:
    """Draw chamfered rectangle centered at (cx, cy) using expressions."""
    hw = f"({w}) / 2"
    hh = f"({h}) / 2"
    pts = [
        [f"({cx}) - ({hw}) + ({c})", f"({cy}) - ({hh})"],
        [f"({cx}) + ({hw}) - ({c})", f"({cy}) - ({hh})"],
        [f"({cx}) + ({hw})", f"({cy}) - ({hh}) + ({c})"],
        [f"({cx}) + ({hw})", f"({cy}) + ({hh}) - ({c})"],
        [f"({cx}) + ({hw}) - ({c})", f"({cy}) + ({hh})"],
        [f"({cx}) - ({hw}) + ({c})", f"({cy}) + ({hh})"],
        [f"({cx}) - ({hw})", f"({cy}) + ({hh}) - ({c})"],
        [f"({cx}) - ({hw})", f"({cy}) - ({hh}) + ({c})"],
    ]
    b.sketch_poly(pts, closed=True)


def draw_post_profile_xz(b: SCBuilder, side_sign: int) -> None:
    """Draw right (+1) or left (-1) post profile on XZ plane (u=X, v=-Z)."""
    def p(u_expr: str, v_expr: str) -> list[str]:
        x_e = u_expr if side_sign > 0 else f"-({u_expr})"
        return [x_e, f"-({v_expr})"]

    pts = [
        p("open_w / 2", "0 mm"),
        p("panel_w / 2 - post_ch", "0 mm"),
        p("panel_w / 2", "post_ch"),
        p("panel_w / 2", "thick - post_ch"),
        p("panel_w / 2 - post_ch", "thick"),
        p("open_w / 2 + post_ch", "thick"),
        p("open_w / 2", "thick - post_ch"),
    ]
    b.sketch_poly(pts, closed=True)


def build_base_pocket_expr(
    b: SCBuilder, cx: str, cy: str, cell_l: str, target: str, prefix: str
) -> None:
    straight_h = "base_slot_depth - base_slot_roof_ch"
    sk_s = b.sketch_create(f"{prefix}_S", "XY", offset="-1 mm")
    b.sketch_rect_two_point_expr = None
    b.cmd(
        "sketch.rectangle.two_point",
        p0=[f"({cx}) - ({cell_l}) / 2", f"({cy}) - base_slot_w / 2"],
        p1=[f"({cx}) + ({cell_l}) / 2", f"({cy}) + base_slot_w / 2"],
    )
    b.sketch_finish()
    b.extrude(sk_s, f"({straight_h}) + 1 mm", operation="cut", direction="positive", targets=[target], name=f"{prefix}_S")

    sk_r = b.sketch_create(f"{prefix}_R", "XY", offset=straight_h)
    b.cmd(
        "sketch.rectangle.two_point",
        p0=[f"({cx}) - ({cell_l}) / 2", f"({cy}) - base_slot_w / 2"],
        p1=[f"({cx}) + ({cell_l}) / 2", f"({cy}) + base_slot_w / 2"],
    )
    b.sketch_finish()
    b.extrude(sk_r, "base_slot_roof_ch", operation="cut", direction="positive", taper="-45 deg", targets=[target], name=f"{prefix}_R")

    sk_e = b.sketch_create(f"{prefix}_E", "XY", offset="base_slot_ch")
    b.cmd(
        "sketch.rectangle.two_point",
        p0=[f"({cx}) - ({cell_l}) / 2", f"({cy}) - base_slot_w / 2"],
        p1=[f"({cx}) + ({cell_l}) / 2", f"({cy}) + base_slot_w / 2"],
    )
    b.sketch_finish()
    b.extrude(sk_e, "base_slot_ch + 1 mm", operation="cut", direction="negative", taper="45 deg", targets=[target], name=f"{prefix}_E")


def build_hex_peg_expr(
    b: SCBuilder,
    plane: str,
    offset_expr: str,
    u_expr: str,
    v_expr: str,
    direction: str,
    length_expr: str,
    f_expr: str,
    flat_t_expr: str,
    tip_ch_expr: str,
    base_ch_expr: str,
    hex_sc_ang: float,
    body_name: str,
    prefix: str,
    flat_along_u: bool = False,
) -> str:
    """Expression-driven truncated hex peg matching OpenSCAD hex_peg()."""
    hx = f"{body_name}_hx"
    bx = f"{body_name}_bx"
    b.chamfer_prism_expr(
        lambda bb: bb.sketch_hex((u_expr, v_expr), f_expr, hex_sc_ang),
        plane, offset_expr, length_expr,
        top_ch_expr=tip_ch_expr, bot_flare_expr=base_ch_expr,
        direction=direction, operation="new", body_name=hx, name_prefix=f"{prefix}_Hx",
    )
    if flat_along_u:
        # clip along |u - u_expr| <= flat_t / 2
        p0 = [f"({u_expr}) - ({flat_t_expr}) / 2", f"({v_expr}) - ({f_expr})"]
        p1 = [f"({u_expr}) + ({flat_t_expr}) / 2", f"({v_expr}) + ({f_expr})"]
    else:
        p0 = [f"({u_expr}) - ({f_expr})", f"({v_expr}) - ({flat_t_expr}) / 2"]
        p1 = [f"({u_expr}) + ({f_expr})", f"({v_expr}) + ({flat_t_expr}) / 2"]
    b.chamfer_prism_expr(
        lambda bb: bb.sketch_rect_2pt(p0, p1),
        plane, offset_expr, length_expr,
        top_ch_expr=None, bot_flare_expr=base_ch_expr,
        direction=direction, operation="new", body_name=bx, name_prefix=f"{prefix}_Bx",
    )
    b.combine(hx, [bx], operation="intersect", name=f"{prefix}_Clip")
    return hx


def build_post_holes_expr(b: SCBuilder, x_expr: str, target: str, prefix: str) -> None:
    b.hex_bore_expr(
        "-z", x_expr, "thick / 2", "base_h", "socket_depth", "socket_f",
        sc_angle_deg=hex_ang_for_axis("-z", 90.0), entry_ch_expr="socket_ch",
        through=False, targets=[target], name_prefix=f"{prefix}_Sock",
    )
    b.hex_bore_expr(
        "+y", x_expr, "0 mm", "base_pin_z", "thick", "pin_f",
        sc_angle_deg=hex_ang_for_axis("+y", 90.0), entry_ch_expr="pin_ch", exit_ch_expr="pin_ch",
        through=True, targets=[target], name_prefix=f"{prefix}_Pin",
    )
    b.countersink_expr(
        "+y", x_expr, "0 mm", "base_pin_z", "pin_f", "csk_d",
        targets=[target], name_prefix=f"{prefix}_Csk",
    )


def place_multi(
    b: SCBuilder,
    comp: str,
    placements: list[tuple[list[list[float]], str, str, str]],
) -> None:
    """Copy occurrence N-1 times BEFORE moving :1, then place every :1..:N with expression matrices."""
    b.component_activate("root")
    for _ in range(len(placements) - 1):
        b.occurrence_copy(comp)
    for i, (R, tx, ty, tz) in enumerate(placements, start=1):
        b.occurrence_move_expr(f"{comp}:{i}", R, tx, ty, tz)


# ---------------------------------------------------------------------------
# Internal Components (all expression-driven, natural assembly coordinates)
# ---------------------------------------------------------------------------
def build_comp_desk_panel(b: SCBuilder) -> None:
    b.component_create("CompDeskPanel", activate=True, grounded=False)
    sk = b.sketch_create("DP_Outline", "XY")
    b.cmd("sketch.rectangle.rounded", p0=[0, 0], p1=["desk_w", "desk_l"], radius="corner_r")
    b.sketch_finish()
    b.extrude(sk, "desk_t", operation="new", body_name="DeskPanel", name="DP_Body")
    b.cmd(
        "solid.fillet",
        edges=[[P.LAYOUT["desk_w"] / 2.0, 0.0, P.LAYOUT["desk_t"]], [P.LAYOUT["desk_w"] / 2.0, 0.0, 0.0]],
        radius="edge_r",
        tangent_chain=True,
        name="DP_Fillets",
    )
    b.appearance(["DeskPanel"], "#8B4513")


def build_comp_frame(
    b: SCBuilder,
    comp_name: str,
    body: str,
    kind: str,
    h_param: str,
    slot_n_param: str,
    slot_top_param: str,
    open_h_param: str,
    xb_prefix: str,
) -> None:
    b.component_create(comp_name, activate=True, grounded=False)
    pfx = body
    # 1. Left & Right posts extruded +Y from 0 to h_param
    for sgn, stag in ((1, "R"), (-1, "L")):
        sk = b.sketch_create(f"{pfx}_Post{stag}", "XZ", offset="0 mm")
        draw_post_profile_xz(b, sgn)
        b.sketch_finish()
        b.extrude(
            sk, h_param,
            operation="new" if sgn > 0 else "join",
            direction="positive",
            body_name=body if sgn > 0 else None,
            targets=None if sgn > 0 else [body],
            name=f"{pfx}_Post{stag}",
        )

    # 2. Crossbars (upper always; lower only for mid)
    def add_crossbar(y0_expr: str, h_expr: str, tag: str) -> None:
        cy = f"({y0_expr}) + ({h_expr}) / 2"
        pw = "open_w - 2 * pocket_rim"
        ph = f"({h_expr}) - 2 * pocket_rim"
        sk_cb = b.sketch_create(f"{pfx}_CB_{tag}", "XY", offset="0 mm")
        b.sketch_rect_2pt(
            ["-open_w / 2 - 0.01 mm", y0_expr],
            ["open_w / 2 + 0.01 mm", f"({y0_expr}) + ({h_expr})"],
        )
        b.sketch_finish()
        b.extrude(sk_cb, "bar_top", operation="join", direction="positive", targets=[body], name=f"{pfx}_CB_{tag}")

        b.bore_expr(
            "-z", "bar_top", "pocket_depth",
            lambda bb: bb.sketch_rect_2pt(
                [f"-({pw}) / 2", f"({cy}) - ({ph}) / 2"],
                [f"({pw}) / 2", f"({cy}) + ({ph}) / 2"],
            ),
            entry_ch_expr="small_ch", through=False, targets=[body], name_prefix=f"{pfx}_Pkt_{tag}",
        )

        # Diagonal hatch ribs (parametric strip pattern intersected with pocket box)
        rib_body = f"{pfx}_Ribs_{tag}"
        r_ang = math.radians(P.FRAME["rib_angle"])
        ca, sa = math.cos(r_ang), math.sin(r_ang)
        rlen = "2 * (open_w + bar_h_bot)"
        hl = f"({rlen}) / 2"
        hw = "rib_w_fr / 2"
        z_floor = "bar_top - pocket_depth - 0.01 mm"
        z_rib_h = "rib_h_fr + 0.01 mm"

        def draw_rib_strip(bb: SCBuilder, rx_expr: str) -> None:
            pts = [
                [f"({rx_expr}) - ({hl}) * {ca:.9f} - ({hw}) * {sa:.9f}", f"({cy}) - ({hl}) * {sa:.9f} + ({hw}) * {ca:.9f}"],
                [f"({rx_expr}) + ({hl}) * {ca:.9f} - ({hw}) * {sa:.9f}", f"({cy}) + ({hl}) * {sa:.9f} + ({hw}) * {ca:.9f}"],
                [f"({rx_expr}) + ({hl}) * {ca:.9f} + ({hw}) * {sa:.9f}", f"({cy}) + ({hl}) * {sa:.9f} - ({hw}) * {ca:.9f}"],
                [f"({rx_expr}) - ({hl}) * {ca:.9f} + ({hw}) * {sa:.9f}", f"({cy}) - ({hl}) * {sa:.9f} - ({hw}) * {ca:.9f}"],
            ]
            bb.sketch_poly(pts, closed=True)

        # Build 11 ribs on left/right (k = -10..10 covers open_w up to 260+ mm)
        first = True
        for k in range(-10, 11):
            rx = f"({k}) * rib_pitch"
            if first:
                b.chamfer_prism_expr(
                    lambda bb, r=rx: draw_rib_strip(bb, r),
                    "XY", z_floor, z_rib_h, top_ch_expr="small_ch",
                    direction="positive", operation="new", body_name=rib_body,
                    name_prefix=f"{pfx}_R{tag}_{k + 10}",
                )
                first = False
            else:
                b.chamfer_prism_expr(
                    lambda bb, r=rx: draw_rib_strip(bb, r),
                    "XY", z_floor, z_rib_h, top_ch_expr="small_ch",
                    direction="positive", operation="join", targets=[rib_body],
                    name_prefix=f"{pfx}_R{tag}_{k + 10}",
                )
        clip_name = f"{pfx}_RClip_{tag}"
        sk_rc = b.sketch_create(clip_name, "XY", offset="0 mm")
        b.sketch_rect_2pt(
            [f"-({pw}) / 2", f"({cy}) - ({ph}) / 2"],
            [f"({pw}) / 2", f"({cy}) + ({ph}) / 2"],
        )
        b.sketch_finish()
        b.extrude(sk_rc, "bar_top", operation="new", direction="positive", body_name=clip_name, name=clip_name)
        b.combine(rib_body, [clip_name], operation="intersect", name=f"{pfx}_IntR_{tag}")
        b.combine(body, [rib_body], operation="join", name=f"{pfx}_JoinR_{tag}")

    add_crossbar(f"{h_param} - bar_h_top", "bar_h_top", "Top")
    if kind == "mid":
        add_crossbar("0 mm", "bar_h_bot", "Bot")

        # X-brace plate
        ocy = f"bar_h_bot + ({open_h_param}) / 2"
        xb_b = f"{xb_prefix}b"
        xb_y0 = f"{xb_prefix}y0"
        xb_x0 = f"{xb_prefix}x0"
        xb_xb = f"{xb_prefix}xb"
        xb_yb = f"{xb_prefix}yb"
        ld = f"{xb_prefix}lip_diag"
        ldx = f"{xb_prefix}lip_diag_x"

        sk_bp = b.sketch_create(f"{pfx}_XPlate", "XY", offset="0 mm")
        b.sketch_rect_2pt(["-open_w / 2 - 0.01 mm", "bar_h_bot - 0.01 mm"], ["open_w / 2 + 0.01 mm", f"{h_param} - bar_h_top + 0.01 mm"])
        b.sketch_finish()
        b.extrude(sk_bp, "brace_top", operation="join", direction="positive", targets=[body], name=f"{pfx}_XPlate")

        # 4 parametric triangular holes and miter-offset raised rims
        tris = [
            ("B", [["0 mm", f"({ocy}) - ({xb_y0})"], [xb_xb, "bar_h_bot"], [f"-({xb_xb})", "bar_h_bot"]],
                  [["0 mm", f"({ocy}) - ({xb_y0}) + ({ld})"], [f"({xb_xb}) + ({ldx})", "bar_h_bot - lip_w"], [f"-({xb_xb}) - ({ldx})", "bar_h_bot - lip_w"]]),
            ("T", [["0 mm", f"({ocy}) + ({xb_y0})"], [f"-({xb_xb})", f"{h_param} - bar_h_top"], [xb_xb, f"{h_param} - bar_h_top"]],
                  [["0 mm", f"({ocy}) + ({xb_y0}) - ({ld})"], [f"-({xb_xb}) - ({ldx})", f"{h_param} - bar_h_top + lip_w"], [f"({xb_xb}) + ({ldx})", f"{h_param} - bar_h_top + lip_w"]]),
            ("L", [[f"-({xb_x0})", ocy], ["-open_w / 2", f"({ocy}) - ({xb_yb})"], ["-open_w / 2", f"({ocy}) + ({xb_yb})"]],
                  [[f"-({xb_x0}) + ({ldx})", ocy], ["-open_w / 2 - lip_w", f"({ocy}) - ({xb_yb}) - ({ld})"], ["-open_w / 2 - lip_w", f"({ocy}) + ({xb_yb}) + ({ld})"]]),
            ("R", [[xb_x0, ocy], ["open_w / 2", f"({ocy}) + ({xb_yb})"], ["open_w / 2", f"({ocy}) - ({xb_yb})"]],
                  [[f"({xb_x0}) - ({ldx})", ocy], ["open_w / 2 + lip_w", f"({ocy}) + ({xb_yb}) + ({ld})"], ["open_w / 2 + lip_w", f"({ocy}) - ({xb_yb}) - ({ld})"]]),
        ]
        # Build joined rim body clipped to opening
        rim_union = f"{pfx}_Rims"
        for ti, (tname, _tri, rim_tri) in enumerate(tris):
            b.chamfer_prism_expr(
                lambda bb, pts=rim_tri: bb.sketch_poly(pts, closed=True),
                "XY", "brace_top - 0.01 mm", "lip_h + 0.01 mm", top_ch_expr="lip_ch",
                direction="positive", operation="new" if ti == 0 else "join",
                body_name=rim_union if ti == 0 else None,
                targets=None if ti == 0 else [rim_union],
                name_prefix=f"{pfx}_Rim{tname}",
            )
        rclip = f"{pfx}_RimClip"
        sk_rmc = b.sketch_create(rclip, "XY", offset="0 mm")
        b.sketch_rect_2pt(["-open_w / 2", "bar_h_bot"], ["open_w / 2", f"{h_param} - bar_h_top"])
        b.sketch_finish()
        b.extrude(sk_rmc, "bar_top", operation="new", direction="positive", body_name=rclip, name=rclip)
        b.combine(rim_union, [rclip], operation="intersect", name=f"{pfx}_IntRim")
        b.combine(body, [rim_union], operation="join", name=f"{pfx}_JoinRim")

        for tname, tri, _rim in tris:
            b.bore_expr(
                "+z", "0 mm", "brace_top",
                lambda bb, pts=tri: bb.sketch_poly(pts, closed=True),
                entry_ch_expr="small_ch", exit_ch_expr="0 mm",
                through=True, targets=[body], name_prefix=f"{pfx}_Tri{tname}",
            )
            b.bore_expr(
                "-z", "brace_top + lip_h", "lip_h + 1 mm",
                lambda bb, pts=tri: bb.sketch_poly(pts, closed=True),
                entry_ch_expr="lip_ch", through=False, targets=[body], name_prefix=f"{pfx}_RCut{tname}",
            )

    # 3. Bottom truncated hex pegs with pin holes
    for sgn, stag in ((-1, "L"), (1, "R")):
        px = "slot_x" if sgn > 0 else "-slot_x"
        # On XZ plane: u=+X, v=-Z, direction='negative' -> -Y!
        peg_b = build_hex_peg_expr(
            b, "XZ", "0 mm", px, "-thick / 2", "negative",
            "peg_len", "peg_f", "peg_t", "peg_tip_ch", "peg_base_ch",
            hex_ang_for_axis("-y", 90.0), f"{pfx}_Peg{stag}", f"{pfx}_Peg{stag}",
            flat_along_u=False,
        )
        b.hex_bore_expr(
            "+z", px, "-pin_off", "0 mm", "thick", "pin_f",
            sc_angle_deg=hex_ang_for_axis("+z", 90.0), through=True,
            targets=[peg_b], name_prefix=f"{pfx}_PegPin{stag}",
        )
        b.combine(body, [peg_b], operation="join", name=f"{pfx}_JoinPeg{stag}")

    # 4. Post cuts: pattern slot 0 + screw 0 + csk 0 along +Y by slot_n; mid-pin 0 by slot_n - 1
    for sgn, stag in ((-1, "L"), (1, "R")):
        px = "slot_x" if sgn > 0 else "-slot_x"
        slot_feats = b.bore_expr(
            "+z", "0 mm", "thick",
            lambda bb, x=px: draw_chamf_rect_expr(bb, x, "slot_first", "slot_w", "slot_l", "slot_cc"),
            entry_ch_expr="slot_ch", exit_ch_expr="slot_ch",
            through=True, targets=[body], name_prefix=f"{pfx}_Slot{stag}",
        )
        in_x = "open_w / 2" if sgn > 0 else "-open_w / 2"
        out_x = "panel_w / 2" if sgn > 0 else "-panel_w / 2"
        dir_in = "+x" if sgn > 0 else "-x"
        dir_out = "-x" if sgn > 0 else "+x"
        scr_feats = b.hex_bore_expr(
            dir_in, in_x, "slot_first", "thick / 2", "post_w", "screw_f",
            sc_angle_deg=hex_ang_for_axis(dir_in, 0.0), through=True,
            targets=[body], name_prefix=f"{pfx}_Scr{stag}",
        )
        csk_f = b.countersink_expr(
            dir_out, out_x, "slot_first", "thick / 2", "screw_f", "csk_d",
            targets=[body], name_prefix=f"{pfx}_SCsk{stag}",
        )
        b.pattern_rect(slot_feats + scr_feats + [csk_f], [0, 1, 0], slot_n_param, "slot_pitch", name=f"{pfx}_PatS{stag}")

        # Mid-pin 0 patterned (slot_n - 1) times
        pin_feats = b.hex_bore_expr(
            "+z", px, "slot_first + slot_pitch / 2", "0 mm", "thick", "pin_f",
            sc_angle_deg=hex_ang_for_axis("+z", 0.0),
            entry_ch_expr="pin_ch", exit_ch_expr="pin_ch",
            through=True, targets=[body], name_prefix=f"{pfx}_Pin{stag}",
        )
        pcsk_f = b.countersink_expr(
            "+z", px, "slot_first + slot_pitch / 2", "0 mm", "pin_f", "csk_d",
            targets=[body], name_prefix=f"{pfx}_PCsk{stag}",
        )
        b.pattern_rect(pin_feats + [pcsk_f], [0, 1, 0], f"{slot_n_param} - 1", "slot_pitch", name=f"{pfx}_PatP{stag}")

        # Top pin + countersink
        b.hex_bore_expr(
            "+z", px, f"{h_param} - pin_off", "0 mm", "thick", "pin_f",
            sc_angle_deg=hex_ang_for_axis("+z", 0.0),
            entry_ch_expr="pin_ch", exit_ch_expr="pin_ch",
            through=True, targets=[body], name_prefix=f"{pfx}_TPin{stag}",
        )
        b.countersink_expr(
            "+z", px, f"{h_param} - pin_off", "0 mm", "pin_f", "csk_d",
            targets=[body], name_prefix=f"{pfx}_TPCsk{stag}",
        )
        # Top hex socket
        b.hex_bore_expr(
            "-y", px, h_param, "thick / 2", "socket_depth", "socket_f",
            sc_angle_deg=hex_ang_for_axis("-y", 90.0),
            entry_ch_expr="socket_ch", through=False,
            targets=[body], name_prefix=f"{pfx}_Sock{stag}",
        )

    b.appearance([body], "#4682B4" if kind == "mid" else "#B0C4DE")


def build_comp_base(b: SCBuilder) -> None:
    b.component_create("CompBase", activate=True, grounded=False)
    body = "Base"
    ov = "2 * base_bot_ch + 1 mm"

    def draw_pad_r(bb: SCBuilder) -> None:
        x0 = "panel_w - post_w"
        pts = [
            [x0, "0 mm"],
            ["panel_w - post_ch", "0 mm"],
            ["panel_w", "post_ch"],
            ["panel_w", "thick - post_ch"],
            ["panel_w - post_ch", "thick"],
            [f"({x0}) + post_ch", "thick"],
            [x0, "thick - post_ch"],
        ]
        bb.sketch_poly(pts, closed=True)

    def draw_pad_l(bb: SCBuilder) -> None:
        pts = [
            ["post_w", "0 mm"],
            ["post_ch", "0 mm"],
            ["0 mm", "post_ch"],
            ["0 mm", "thick - post_ch"],
            ["post_ch", "thick"],
            ["post_w - post_ch", "thick"],
            ["post_w", "thick - post_ch"],
        ]
        bb.sketch_poly(pts, closed=True)

    b.chamfer_prism_expr(draw_pad_r, "XY", "0 mm", "base_h", bot_ch_expr="base_bot_ch", operation="new", body_name=body, name_prefix="BsPadR")
    b.chamfer_prism_expr(draw_pad_l, "XY", "0 mm", "base_h", bot_ch_expr="base_bot_ch", operation="join", targets=[body], name_prefix="BsPadL")
    b.chamfer_prism_expr(
        lambda bb: bb.sketch_rect_2pt([f"post_w - ({ov})", "0 mm"], [f"panel_w - post_w + ({ov})", "bar_top"]),
        "XY", "0 mm", "base_h", bot_ch_expr="base_bot_ch", operation="join", targets=[body], name_prefix="BsMid",
    )
    build_post_holes_expr(b, "slot_off", body, "BsPH0")
    build_post_holes_expr(b, "panel_w - slot_off", body, "BsPH1")
    for i in range(4):
        cx = f"post_w + base_slot_wall + {i} * (base_cell_l + base_slot_rib_w) + base_cell_l / 2"
        build_base_pocket_expr(b, cx, "bar_top / 2", "base_cell_l", body, f"BsPkt{i}")
    b.appearance([body], "#696969")


def build_comp_base_x(b: SCBuilder) -> None:
    b.component_create("CompBaseX", activate=True, grounded=False)
    body = "BaseX"
    ov = "2 * base_bot_ch + 1 mm"

    def draw_pad_l(bb: SCBuilder) -> None:
        pts = [
            ["0 mm", "post_w"],
            ["0 mm", "post_ch"],
            ["post_ch", "0 mm"],
            ["thick - post_ch", "0 mm"],
            ["thick", "post_ch"],
            ["thick", "post_w - post_ch"],
            ["thick - post_ch", "post_w"],
        ]
        bb.sketch_poly(pts, closed=True)

    def draw_pad_r(bb: SCBuilder) -> None:
        pts = [
            ["base_x_len", "post_w"],
            ["base_x_len", "post_ch"],
            ["base_x_len - post_ch", "0 mm"],
            ["base_x_len - thick + post_ch", "0 mm"],
            ["base_x_len - thick", "post_ch"],
            ["base_x_len - thick", "post_w - post_ch"],
            ["base_x_len - thick + post_ch", "post_w"],
        ]
        bb.sketch_poly(pts, closed=True)

    b.chamfer_prism_expr(draw_pad_l, "XY", "0 mm", "base_h", bot_ch_expr="base_bot_ch", operation="new", body_name=body, name_prefix="BxPadL")
    b.chamfer_prism_expr(draw_pad_r, "XY", "0 mm", "base_h", bot_ch_expr="base_bot_ch", operation="join", targets=[body], name_prefix="BxPadR")
    b.chamfer_prism_expr(
        lambda bb: bb.sketch_rect_2pt([f"thick - ({ov})", "0 mm"], [f"base_x_len - thick + ({ov})", "bar_top"]),
        "XY", "0 mm", "base_h", bot_ch_expr="base_bot_ch", operation="join", targets=[body], name_prefix="BxMid",
    )
    for i, sx in enumerate(("thick / 2", "base_x_len - thick / 2")):
        b.hex_bore_expr(
            "-z", sx, "slot_off", "base_h", "socket_depth", "socket_f",
            sc_angle_deg=hex_ang_for_axis("-z", 0.0), entry_ch_expr="socket_ch",
            through=False, targets=[body], name_prefix=f"BxSock{i}",
        )
    b.hex_bore_expr("+x", "0 mm", "slot_off", "base_pin_z", "thick", "pin_f",
                    sc_angle_deg=hex_ang_for_axis("+x", 0.0), entry_ch_expr="pin_ch",
                    through=False, targets=[body], name_prefix="BxPinL")
    b.hex_bore_expr("-x", "base_x_len", "slot_off", "base_pin_z", "thick", "pin_f",
                    sc_angle_deg=hex_ang_for_axis("-x", 0.0), entry_ch_expr="pin_ch",
                    through=False, targets=[body], name_prefix="BxPinR")
    b.countersink_expr("+x", "0 mm", "slot_off", "base_pin_z", "pin_f", "csk_d", targets=[body], name_prefix="BxCskL")
    b.countersink_expr("-x", "base_x_len", "slot_off", "base_pin_z", "pin_f", "csk_d", targets=[body], name_prefix="BxCskR")
    for i in range(4):
        cx = f"thick + base_slot_wall + {i} * (basex_cell_l + base_slot_rib_w) + basex_cell_l / 2"
        build_base_pocket_expr(b, cx, "bar_top / 2", "basex_cell_l", body, f"BxPkt{i}")
    b.appearance([body], "#708090")


def build_comp_base_seam(b: SCBuilder) -> None:
    b.component_create("CompBaseSeam", activate=True, grounded=False)
    body = "BaseSeam"
    b.chamfer_prism_expr(
        lambda bb: draw_chamf_rect_expr(bb, "post_w", "thick / 2", "2 * post_w", "thick", "post_ch"),
        "XY", "0 mm", "base_h", bot_ch_expr="base_bot_ch", operation="new", body_name=body, name_prefix="Bsm",
    )
    build_post_holes_expr(b, "post_w - slot_off", body, "BsmPH0")
    build_post_holes_expr(b, "post_w + slot_off", body, "BsmPH1")
    b.appearance([body], "#708090")


def build_comp_board(b: SCBuilder) -> None:
    b.component_create("CompBoard", activate=True, grounded=False)
    body = "Board"
    # YZ profile: sketch (u=+Y, v=+Z)
    prof = [
        ["0 mm", "beam_ch"], ["0 mm", "board_t - beam_ch"], ["beam_ch", "board_t"],
        ["panel_w - beam_ch", "board_t"], ["panel_w", "board_t - beam_ch"], ["panel_w", "beam_ch"],
        ["panel_w - beam_ch", "0 mm"], ["panel_w - beam_w + beam_in_ch", "0 mm"],
        ["panel_w - beam_w", "beam_in_ch"], ["panel_w - beam_w", "deck_z - deck_fil"],
        ["panel_w - beam_w - deck_fil", "deck_z"], ["beam_w + deck_fil", "deck_z"],
        ["beam_w", "deck_z - deck_fil"], ["beam_w", "beam_in_ch"], ["beam_w - beam_in_ch", "0 mm"],
        ["beam_ch", "0 mm"],
    ]
    sk = b.sketch_create("Bd_Prof", "YZ", offset="0 mm")
    b.sketch_poly(prof, closed=True)
    b.sketch_finish()
    b.extrude(sk, "board_l", operation="new", body_name=body, name="Bd_Body")

    # 4 trapezoidal ribs along +Y
    for i in range(4):
        rx = f"rib_x{i}"
        pts = [
            [f"{rx} - rib_w_top / 2", "-(deck_z + 0.01 mm)"],
            [f"{rx} + rib_w_top / 2", "-(deck_z + 0.01 mm)"],
            [f"{rx} + rib_w_bot / 2", "-(deck_z - rib_h)"],
            [f"{rx} - rib_w_bot / 2", "-(deck_z - rib_h)"],
        ]
        sk_r = b.sketch_create(f"Bd_Rib{i}", "XZ", offset="beam_w - 0.01 mm")
        b.sketch_poly(pts, closed=True)
        b.sketch_finish()
        b.extrude(sk_r, "panel_w - 2 * beam_w + 0.02 mm", operation="join", direction="positive", targets=[body], name=f"Bd_Rib{i}")

    # Seam & outer bolt holes
    for i, bx in enumerate(("bolt_x0", "bolt_x1")):
        b.circle_bore_expr("+y", bx, "panel_w - beam_w", "bd_screw_z", "beam_w", "bolt_d", through=True, targets=[body], name_prefix=f"Bd_BS{i}")
        if i == 0:
            b.countersink_expr("+y", bx, "panel_w - beam_w", "bd_screw_z", "bolt_d", "bolt_csk_d", targets=[body], name_prefix=f"Bd_BSC{i}")
        else:
            b.hex_bore_expr("+y", bx, "panel_w - beam_w", "bd_screw_z", "nut_depth", "nut_f", sc_angle_deg=hex_ang_for_axis("+y", 0.0), through=False, targets=[body], name_prefix=f"Bd_BSN{i}")
        b.circle_bore_expr("-y", bx, "beam_w", "bd_screw_z", "beam_w", "bolt_d", through=True, targets=[body], name_prefix=f"Bd_BO{i}")
        if i == 0:
            b.hex_bore_expr("-y", bx, "beam_w", "bd_screw_z", "nut_depth", "nut_f", sc_angle_deg=hex_ang_for_axis("-y", 0.0), through=False, targets=[body], name_prefix=f"Bd_BON{i}")
        else:
            b.countersink_expr("-y", bx, "beam_w", "bd_screw_z", "bolt_d", "bolt_csk_d", targets=[body], name_prefix=f"Bd_BOC{i}")

    # 8 rib transverse hex holes via rectangular pattern
    rh_feats = b.hex_bore_expr(
        "+x", "0 mm", "rib_hole_y0", "board_t - rib_hole_drop", "board_l", "rib_hole_f",
        sc_angle_deg=hex_ang_for_axis("+x", 90.0), through=True, targets=[body], name_prefix="Bd_RH0",
    )
    b.pattern_rect(rh_feats, [0, 1, 0], 8, "rib_hole_pitch", name="Bd_PatRH")

    # End-beam screw holes
    for m_tag, wy, d_in in (("0", "0 mm", "+y"), ("1", "panel_w", "-y")):
        for xi, sx in enumerate(("bd_screw_x", "board_l - bd_screw_x")):
            b.hex_bore_expr(d_in, sx, wy, "bd_screw_z", "beam_w", "screw_f",
                            sc_angle_deg=hex_ang_for_axis(d_in, 120.0), through=True, targets=[body], name_prefix=f"Bd_ES_{m_tag}_{xi}")
            b.countersink_expr(d_in, sx, wy, "bd_screw_z", "screw_f", "csk_d", targets=[body], name_prefix=f"Bd_ESC_{m_tag}_{xi}")

    b.appearance([body], "#F5DEB3")


def build_comp_bracket(
    b: SCBuilder, comp_name: str, body: str, full: bool, screw: bool, hand: int
) -> None:
    b.component_create(comp_name, activate=True, grounded=False)
    peg_len = "thick" if full else "thick - bk_mid_short"

    # 1. Peg on YZ (u=+Y, v=+Z), offset 0.01 mm, negative along -X
    sk_p = b.sketch_create(f"{body}_Peg", "YZ", offset="0.01 mm")
    draw_chamf_rect_expr(b, "(peg_y0 + peg_y1) / 2", "(peg_z0 + peg_z1) / 2", "peg_y1 - peg_y0", "peg_z1 - peg_z0", "peg_cc")
    b.sketch_finish()
    b.extrude(sk_p, f"({peg_len}) + 0.01 mm", operation="new", direction="negative", body_name=body, name=f"{body}_Peg")

    if not full:
        ya = "slot_off + bk_mid_gap / 2" if hand > 0 else "peg_y0 - 1 mm"
        yb = "peg_y1 + 1 mm" if hand > 0 else "slot_off - bk_mid_gap / 2"
        hc = f"{body}_HC"
        sk_hc = b.sketch_create(hc, "YZ", offset="-thick - 1 mm")
        b.sketch_rect_2pt([ya, "bk_z_low"], [yb, "peg_z1 + 1 mm"])
        b.sketch_finish()
        b.extrude(sk_hc, "thick + 2 mm", operation="new", direction="positive", body_name=hc, name=hc)
        b.combine(body, [hc], operation="intersect", name=f"{body}_Clip")

    b.hex_bore_expr("-y" if False else "+y", "-thick / 2", "peg_y0", "bk_slot_z", "peg_y1 - peg_y0", "screw_f",
                    sc_angle_deg=hex_ang_for_axis("+y", 90.0), through=True, targets=[body], name_prefix=f"{body}_PegS")

    # 2. Plate + Seat = (SlopeXZ ∩ StepYZ) ∩ EndXY
    slope_b = f"{body}_Slope"
    xz_pts = [
        ["-2 mm", "-peg_z0"],
        ["slope_x0", "-peg_z0"],
        ["bk_plate_w + 2 mm", "-(slope_z1 + 2 mm * tan(slope_ang))"],
        ["bk_plate_w + 2 mm", "-2 mm"],
        ["-2 mm", "-2 mm"],
    ]
    b.chamfer_prism_expr(
        lambda bb: bb.sketch_poly(xz_pts, closed=True),
        "XZ", "plate_y1", "plate_y1 - bk_seat_y0",
        top_ch_expr="bk_slope_ch", bot_ch_expr="bk_slope_ch",
        direction="negative", operation="new", body_name=slope_b, name_prefix=f"{body}_Sl",
    )
    step_b = f"{body}_Step"
    yz_pts = [
        ["bk_seat_y0", "bk_z_low"],
        ["plate_y1", "bk_z_low"],
        ["plate_y1", "plate_top - bk_edge_ch"],
        ["plate_y1 - bk_edge_ch", "plate_top"],
        ["top_fy1", "plate_top"],
        ["plate_y0", "top_fz0"],
        ["plate_y0", "seat_top"],
        ["bk_seat_y0", "seat_top"],
    ]
    sk_yz = b.sketch_create(step_b, "YZ", offset="0 mm")
    b.sketch_poly(yz_pts, closed=True)
    b.sketch_finish()
    b.extrude(sk_yz, "bk_plate_w", operation="new", direction="positive", body_name=step_b, name=step_b)

    end_b = f"{body}_End"
    xy_pts = [
        ["0 mm", "bk_seat_y0"],
        ["bk_plate_w - bk_edge_ch", "bk_seat_y0"],
        ["bk_plate_w", "bk_seat_y0 + bk_edge_ch"],
        ["bk_plate_w", "plate_y1 - bk_edge_ch"],
        ["bk_plate_w - bk_edge_ch", "plate_y1"],
        ["0 mm", "plate_y1"],
    ]
    sk_xy = b.sketch_create(end_b, "XY", offset="bk_z_low")
    b.sketch_poly(xy_pts, closed=True)
    b.sketch_finish()
    b.extrude(sk_xy, "1 mm - bk_z_low", operation="new", direction="positive", body_name=end_b, name=end_b)

    b.combine(slope_b, [step_b], operation="intersect", name=f"{body}_Int1")
    b.combine(slope_b, [end_b], operation="intersect", name=f"{body}_Int2")
    if screw:
        b.hex_bore_expr("+y", "bk_screw_x", "plate_y0", "bk_screw_z", "plate_y1 - plate_y0", "screw_f",
                        sc_angle_deg=hex_ang_for_axis("+y", 90.0), through=True, targets=[slope_b], name_prefix=f"{body}_PS")
        b.hex_bore_expr("-y", "bk_screw_x", "plate_y1", "bk_screw_z", "nut_depth", "nut_f",
                        sc_angle_deg=hex_ang_for_axis("-y", 0.0), through=False, targets=[slope_b], name_prefix=f"{body}_PN")
    b.combine(body, [slope_b], operation="join", name=f"{body}_Join")

    if hand < 0:
        mir = f"{body}Mir"
        b.mirror_body(body, plane="XZ", combine=False, body_name=mir, name=f"{body}_Mir")
        b.cmd("solid.remove", bodies=[body], name=f"{body}_Drop")
        final_b = mir
    else:
        final_b = body
    b.appearance([final_b], "#FF7F50" if full else "#FFA500")


def build_comp_tie_beam(b: SCBuilder) -> None:
    b.component_create("CompTieBeam", activate=True, grounded=False)
    body = "TieBeam"
    prof = [
        ["0 mm", "beam_ch"], ["0 mm", "board_t - beam_ch"], ["beam_ch", "board_t"],
        ["tb_beam_d - tb_flange_ch", "board_t"], ["tb_beam_d", "board_t - tb_flange_ch"],
        ["tb_beam_d", "deck_z + tb_flange_ch"], ["tb_beam_d - tb_flange_ch", "deck_z"],
        ["beam_w + deck_fil", "deck_z"], ["beam_w", "deck_z - deck_fil"],
        ["beam_w", "beam_in_ch"], ["beam_w - beam_in_ch", "0 mm"], ["beam_ch", "0 mm"],
    ]
    sk = b.sketch_create("TB_Prof", "YZ", offset="0 mm")
    b.sketch_poly(prof, closed=True)
    b.sketch_finish()
    b.extrude(sk, "board_l", operation="new", body_name=body, name="TB_Body")
    for xi, sx in enumerate(("bd_screw_x", "board_l - bd_screw_x")):
        b.circle_bore_expr("+y", sx, "0 mm", "bd_screw_z", "beam_w", "bolt_d", through=True, targets=[body], name_prefix=f"TB_H{xi}")
        b.countersink_expr("+y", sx, "0 mm", "bd_screw_z", "bolt_d", "csk_d", targets=[body], name_prefix=f"TB_C{xi}")
    b.appearance([body], "#F5DEB3")


def build_comp_brace_v2(b: SCBuilder) -> None:
    b.component_create("CompBraceV2", activate=True, grounded=False)
    body = "BraceV2"
    hl = "bc_bar_len / 2 + 2 * bc_bar_w"
    hw = "bc_bar_w / 2"
    zc_mid = "bk_slot_z + brace_dz / 2"

    def bar_xz_poly(sgn: int, half_w_expr: str) -> list[list[str]]:
        # Diagonal from (0, za) to (bay_w, zb); sgn=+1 slopes down (-slope_ang), sgn=-1 slopes up (+slope_ang)
        sa = "bc_sa" if sgn < 0 else "-bc_sa"
        return [
            [f"bay_w / 2 - ({hl}) * bc_ca - ({half_w_expr}) * ({sa})", f"-(({zc_mid}) - ({hl}) * ({sa}) + ({half_w_expr}) * bc_ca)"],
            [f"bay_w / 2 + ({hl}) * bc_ca - ({half_w_expr}) * ({sa})", f"-(({zc_mid}) + ({hl}) * ({sa}) + ({half_w_expr}) * bc_ca)"],
            [f"bay_w / 2 + ({hl}) * bc_ca + ({half_w_expr}) * ({sa})", f"-(({zc_mid}) + ({hl}) * ({sa}) - ({half_w_expr}) * bc_ca)"],
            [f"bay_w / 2 - ({hl}) * bc_ca + ({half_w_expr}) * ({sa})", f"-(({zc_mid}) - ({hl}) * ({sa}) - ({half_w_expr}) * bc_ca)"],
        ]

    # Bars with Y0/Y1 chamfers
    for bi, sgn in enumerate((1, -1)):
        bn = body if bi == 0 else "BcBar1"
        b.chamfer_prism_expr(
            lambda bb, s=sgn: bb.sketch_poly(bar_xz_poly(s, hw), closed=True),
            "XZ", "bc_y1", "bc_t", top_ch_expr="bc_bar_ch", bot_ch_expr="bc_bar_ch",
            direction="negative", operation="new", body_name=bn, name_prefix=f"BcB{bi}",
        )
    outer_xz = [
        ["bc_side_gap", "-bc_z_bot"],
        ["bay_w - bc_side_gap", "-bc_z_bot"],
        ["bay_w - bc_side_gap", "-seat_top"],
        ["bc_side_gap", "-seat_top"],
    ]
    b.chamfer_prism_expr(
        lambda bb: bb.sketch_poly(outer_xz, closed=True),
        "XZ", "bc_y1", "bc_t", top_ch_expr="bc_bar_ch", bot_ch_expr="bc_bar_ch",
        direction="negative", operation="new", body_name="BcClip", name_prefix="BcClip",
    )
    b.combine(body, ["BcBar1"], operation="join", name="BcJoinBars")
    b.combine(body, ["BcClip"], operation="intersect", name="BcIntBars")

    # 4 chamfered ears
    ears = [
        ("UL", [["bc_side_gap", "-(seat_top - 4 mm)"], ["bk_plate_w", "-(seat_top - 4 mm)"], ["bk_plate_w", "-plate_top"], ["bc_side_gap + bk_edge_ch", "-plate_top"], ["bc_side_gap", "-(plate_top - bk_edge_ch)"]]),
        ("UR", [["bay_w - bc_side_gap", "-(seat_top - 4 mm)"], ["bay_w - bk_plate_w", "-(seat_top - 4 mm)"], ["bay_w - bk_plate_w", "-plate_top"], ["bay_w - bc_side_gap - bk_edge_ch", "-plate_top"], ["bay_w - bc_side_gap", "-(plate_top - bk_edge_ch)"]]),
        ("LL", [["bc_side_gap", "-bc_z_bot"], ["bk_plate_w", "-(seat_top + brace_dz)"], ["bk_plate_w", "-(plate_top + brace_dz)"], ["bc_side_gap + bk_edge_ch", "-(plate_top + brace_dz)"], ["bc_side_gap", "-(plate_top + brace_dz - bk_edge_ch)"]]),
        ("LR", [["bay_w - bc_side_gap", "-bc_z_bot"], ["bay_w - bk_plate_w", "-(seat_top + brace_dz)"], ["bay_w - bk_plate_w", "-(plate_top + brace_dz)"], ["bay_w - bc_side_gap - bk_edge_ch", "-(plate_top + brace_dz)"], ["bay_w - bc_side_gap", "-(plate_top + brace_dz - bk_edge_ch)"]]),
    ]
    for ename, epts in ears:
        b.chamfer_prism_expr(
            lambda bb, pts=epts: bb.sketch_poly(pts, closed=True),
            "XZ", "bc_y1", "bc_t", top_ch_expr="bc_bar_ch", bot_ch_expr="bc_bar_ch",
            direction="negative", operation="join", targets=[body], name_prefix=f"BcE{ename}",
        )

    # Front lightening pocket (two narrowed diagonal cuts clipped to pocket zone)
    pkt_hw = "(bc_bar_w - 2 * bc_pkt_rim) / 2"
    pkt_zone = [
        ["bc_x_pkt0", "-(bc_z_bot + bc_pkt_rim)"],
        ["bay_w - bc_x_pkt0", "-(bc_z_bot + bc_pkt_rim)"],
        ["bay_w - bc_x_pkt0", "-(seat_top - bc_pkt_rim)"],
        ["bc_x_pkt0", "-(seat_top - bc_pkt_rim)"],
    ]
    for bi, sgn in enumerate((1, -1)):
        pb = f"BcPkt{bi}"
        pc = f"BcPClip{bi}"
        sk_p = b.sketch_create(pb, "XZ", offset="bc_y0 - 1 mm")
        b.sketch_poly(bar_xz_poly(sgn, pkt_hw), closed=True)
        b.sketch_finish()
        b.extrude(sk_p, "bc_pkt_depth + 1 mm", operation="new", direction="positive", body_name=pb, name=pb)
        sk_pc = b.sketch_create(pc, "XZ", offset="bc_y0 - 1 mm")
        b.sketch_poly(pkt_zone, closed=True)
        b.sketch_finish()
        b.extrude(sk_pc, "bc_pkt_depth + 1 mm", operation="new", direction="positive", body_name=pc, name=pc)
        b.combine(pb, [pc], operation="intersect", name=f"BcPInt{bi}")
        # Cut mouth flare on diagonal pocket
        b.combine(body, [pb], operation="cut", name=f"BcPCut{bi}")

    # Lightening holes along both diagonals (4 holes per half-arm at default)
    h_idx = 0
    for sgn in (1, -1):
        sa = "bc_sa" if sgn < 0 else "-bc_sa"
        for side_s in ("-1", "1"):
            for k in range(len(P.BRACE_V2["hole_ss"])):
                if len(P.BRACE_V2["hole_ss"]) == 1:
                    s_expr = "bc_hs0"
                else:
                    frac = k / (len(P.BRACE_V2["hole_ss"]) - 1)
                    s_expr = f"bc_hs0 + {frac:.9f} * (bc_hs1 - bc_hs0)"
                hx = f"bay_w / 2 + ({side_s}) * ({s_expr}) * bc_ca"
                hz = f"({zc_mid}) + ({side_s}) * ({s_expr}) * ({sa})"
                b.circle_bore_expr("+y", hx, "bc_y0", hz, "bc_t", "bc_hole_d", through=True, targets=[body], name_prefix=f"BcLH{h_idx}")
                h_idx += 1

    # 4 corner M5 mount holes + back nut slots
    c_idx = 0
    for sx in ("bk_screw_x", "bay_w - bk_screw_x"):
        for sz in ("bk_screw_z", "bk_screw_z + brace_dz"):
            b.circle_bore_expr("-y", sx, "bc_y1", sz, "bc_t", "bolt_d", through=True, targets=[body], name_prefix=f"BcMH{c_idx}")
            b.hex_bore_expr("-y", sx, "bc_y1", sz, "nut_depth", "nut_f",
                            sc_angle_deg=hex_ang_for_axis("-y", 0.0), through=False, targets=[body], name_prefix=f"BcMN{c_idx}")
            c_idx += 1

    b.appearance([body], "#FF7F50")


def build_comp_t3_beam_end(b: SCBuilder, is_right: bool) -> None:
    comp_name = "CompT3BeamEndR" if is_right else "CompT3BeamEndL"
    body = "T3BeamEndR" if is_right else "T3BeamEndL"
    b.component_create(comp_name, activate=True, grounded=False)

    # 1. Haunch on XZ (u=+X, v=-Z), y in [0, t3_bw]
    sk_h = b.sketch_create(f"{body}_Haunch", "XZ", offset="0 mm")
    b.sketch_poly([
        ["0 mm", "-t3_cb_z_bot"],
        ["t3_end_full_l", "-t3_z_bot"],
        ["t3_end_full_l", "-t3_z_top"],
        ["0 mm", "-t3_z_top"],
    ], closed=True)
    b.sketch_finish()
    b.extrude(sk_h, "t3_bw", operation="new", direction="positive", body_name=body, name=f"{body}_Haunch")

    # Top horizontal edge chamfers (parametric YZ triangles extruded along +X)
    for yi, (cy, sgn) in enumerate((("0 mm", "1"), ("t3_bw", "-1"))):
        sk_ct = b.sketch_create(f"{body}_TopCh{yi}", "YZ", offset="-1 mm")
        b.sketch_poly([
            [f"({cy}) - ({sgn}) * 1 mm", "t3_z_top + 1 mm"],
            [f"({cy}) - ({sgn}) * 1 mm", "t3_z_top - t3_beam_ch - 1 mm"],
            [f"({cy}) + ({sgn}) * (t3_beam_ch + 1 mm)", "t3_z_top + 1 mm"],
        ], closed=True)
        b.sketch_finish()
        b.extrude(sk_ct, "t3_end_full_l + 2 mm", operation="cut", direction="positive", targets=[body], name=f"{body}_TopCh{yi}")

    # Slanted bottom edge chamfers via parametric solid.loft between YZ triangles slightly outside x=0..t3_end_full_l
    slope_k = "(t3_z_bot - t3_cb_z_bot) / t3_end_full_l"
    for yi, (cy, sgn) in enumerate((("0 mm", "1"), ("t3_bw", "-1"))):
        z_a = f"t3_cb_z_bot - ({slope_k}) * 1 mm"
        z_b = f"t3_z_bot + ({slope_k}) * 1 mm"
        sk_b0 = b.sketch_create(f"{body}_BChA{yi}", "YZ", offset="-1 mm")
        b.sketch_poly([
            [f"({cy}) - ({sgn}) * 1 mm", f"({z_a}) - 1 mm"],
            [f"({cy}) - ({sgn}) * 1 mm", f"({z_a}) + t3_beam_ch + 1 mm"],
            [f"({cy}) + ({sgn}) * (t3_beam_ch + 1 mm)", f"({z_a}) - 1 mm"],
        ], closed=True)
        b.sketch_finish()
        sk_b1 = b.sketch_create(f"{body}_BChB{yi}", "YZ", offset="t3_end_full_l + 1 mm")
        b.sketch_poly([
            [f"({cy}) - ({sgn}) * 1 mm", f"({z_b}) - 1 mm"],
            [f"({cy}) - ({sgn}) * 1 mm", f"({z_b}) + t3_beam_ch + 1 mm"],
            [f"({cy}) + ({sgn}) * (t3_beam_ch + 1 mm)", f"({z_b}) - 1 mm"],
        ], closed=True)
        b.sketch_finish()
        b.cmd("solid.loft", sections=[{"sketch": sk_b0}, {"sketch": sk_b1}], operation="cut", targets=[body], name=f"{body}_BotCh{yi}")

    # 2. Back half-thickness lap plate (x in [t3_end_full_l - 0.01, t3_end_l], y in [t3_bw/2, t3_bw])
    sk_lp = b.sketch_create(f"{body}_Lap", "YZ", offset="t3_end_full_l - 0.01 mm")
    b.sketch_poly([
        ["t3_bw - t3_lap_end_t", "t3_z_bot"],
        ["t3_bw - t3_beam_ch", "t3_z_bot"],
        ["t3_bw", "t3_z_bot + t3_beam_ch"],
        ["t3_bw", "t3_z_top - t3_beam_ch"],
        ["t3_bw - t3_beam_ch", "t3_z_top"],
        ["t3_bw - t3_lap_end_t", "t3_z_top"],
    ], closed=True)
    b.sketch_finish()
    b.extrude(sk_lp, "t3_lap_l + 0.01 mm", operation="join", direction="positive", targets=[body], name=f"{body}_Lap")

    # 3. Two full pegs
    for pi, sz in enumerate(("t3_slot_z0", "t3_slot_z1")):
        sk_p = b.sketch_create(f"{body}_Peg{pi}", "YZ", offset="0.01 mm")
        draw_chamf_rect_expr(b, "t3_bw - t3_cb_t / 2", sz, "t3_cb_t", "t3_cb_h", "t3_cb_cc")
        b.sketch_finish()
        b.extrude(sk_p, "thick + 0.01 mm", operation="join", direction="negative", targets=[body], name=f"{body}_Peg{pi}")

    # 4. Rounded truss windows with double-sided win_ch chamfers
    def draw_win_top(bb: SCBuilder) -> None:
        bb.cmd("sketch.line", points=[
            ["14 mm", "-(t3_z_bot + t3_chord_t)"],
            ["t3_end_full_l - 14 mm", "-(t3_z_bot + t3_chord_t)"],
            ["t3_end_full_l - 14 mm", "-(t3_z_top - t3_chord_t)"],
            ["14 mm", "-(t3_z_top - t3_chord_t)"],
        ], closed=True, ids=["wt1", "wt2", "wt3", "wt4"])
        bb.cmd("sketch.fillet", points=[{"a": "wt1", "b": "wt2"}, {"a": "wt2", "b": "wt3"}, {"a": "wt3", "b": "wt4"}, {"a": "wt4", "b": "wt1"}], radius="t3_win_r")

    def draw_win_bot(bb: SCBuilder) -> None:
        bb.cmd("sketch.line", points=[
            ["14 mm", "-(t3_cb_z_bot + 15.64 mm)"],
            ["t3_end_full_l - 23 mm", "-t3_z_bot"],
            ["14 mm", "-t3_z_bot"],
        ], closed=True, ids=["wb1", "wb2", "wb3"])
        bb.cmd("sketch.fillet", points=[{"a": "wb1", "b": "wb2"}, {"a": "wb2", "b": "wb3"}, {"a": "wb3", "b": "wb1"}], radius="t3_win_r")

    b.bore_expr("-y", "t3_bw", "t3_bw", draw_win_top, entry_ch_expr="t3_win_ch", exit_ch_expr="t3_win_ch", through=True, targets=[body], name_prefix=f"{body}_WT")
    b.bore_expr("-y", "t3_bw", "t3_bw", draw_win_bot, entry_ch_expr="t3_win_ch", exit_ch_expr="t3_win_ch", through=True, targets=[body], name_prefix=f"{body}_WB")

    # 5. Peg screw holes
    for pi, sz in enumerate(("t3_slot_z0", "t3_slot_z1")):
        b.hex_bore_expr("+y", "-thick / 2", "t3_bw - t3_cb_t", sz, "t3_cb_t", "screw_f",
                        sc_angle_deg=hex_ang_for_axis("+y", 90.0), through=True, targets=[body], name_prefix=f"{body}_PS{pi}")

    # 6. Top chord M5 hole + bottom nut slot
    b.circle_bore_expr("+z", "t3_top_hole_end_x", "t3_bw / 2", "t3_z_top - t3_chord_t", "t3_chord_t", "bolt_d", through=True, targets=[body], name_prefix=f"{body}_TM5")
    b.hex_bore_expr("+z", "t3_top_hole_end_x", "t3_bw / 2", "t3_z_top - t3_chord_t", "t3_nut_depth", "nut_f",
                    sc_angle_deg=hex_ang_for_axis("+z", 0.0), through=False, targets=[body], name_prefix=f"{body}_TNut")

    # 7. 2x2 half-lap M5 holes + back nut slots
    li = 0
    for lx in ("t3_lap_x0", "t3_lap_x1"):
        for lz in ("t3_lap_z0", "t3_lap_z1"):
            b.circle_bore_expr("+y", lx, "t3_bw - t3_lap_end_t", lz, "t3_lap_end_t", "bolt_d", through=True, targets=[body], name_prefix=f"{body}_LM5_{li}")
            b.hex_bore_expr("-y", lx, "t3_bw", lz, "t3_nut_depth", "nut_f",
                            sc_angle_deg=hex_ang_for_axis("-y", 0.0), through=False, targets=[body], name_prefix=f"{body}_LNut_{li}")
            li += 1

    if is_right:
        mir = f"{body}Final"
        b.mirror_body(body, plane="YZ", combine=False, body_name=mir, name=f"{body}_Mir")
        b.cmd("solid.remove", bodies=[body], name=f"{body}_Drop")
        body = mir
    b.appearance([body], "#FF7F50")


def build_comp_t3_beam_mid(b: SCBuilder) -> None:
    b.component_create("CompT3BeamMid", activate=True, grounded=False)
    body = "T3BeamMid"

    sk_m = b.sketch_create("T3M_Body", "YZ", offset="t3_mid_body_x0")
    draw_chamf_rect_expr(b, "t3_bw / 2", "(t3_z_bot + t3_z_top) / 2", "t3_bw", "beam_mid_h", "t3_beam_ch")
    b.sketch_finish()
    b.extrude(sk_m, "t3_mid_body_x1 - t3_mid_body_x0", operation="new", body_name=body, name="T3M_Body")

    tongue = [
        ["t3_beam_ch", "t3_z_bot"],
        ["t3_lap_mid_t", "t3_z_bot"],
        ["t3_lap_mid_t", "t3_z_top"],
        ["t3_beam_ch", "t3_z_top"],
        ["0 mm", "t3_z_top - t3_beam_ch"],
        ["0 mm", "t3_z_bot + t3_beam_ch"],
    ]
    sk_tl = b.sketch_create("T3M_TL", "YZ", offset="t3_mid_x0")
    b.sketch_poly(tongue, closed=True)
    b.sketch_finish()
    b.extrude(sk_tl, "t3_mid_body_x0 - t3_mid_x0 + 0.01 mm", operation="join", direction="positive", targets=[body], name="T3M_TL")

    sk_tr = b.sketch_create("T3M_TR", "YZ", offset="t3_mid_body_x1 - 0.01 mm")
    b.sketch_poly(tongue, closed=True)
    b.sketch_finish()
    b.extrude(sk_tr, "t3_mid_x1 - t3_mid_body_x1 + 0.01 mm", operation="join", direction="positive", targets=[body], name="T3M_TR")

    # 4 Warren truss windows centered symmetrically on t3_mid_cx
    def draw_tri(bb: SCBuilder, p1x: str, p1z: str, p2x: str, p2z: str, p3x: str, p3z: str, prefix: str) -> None:
        ids = [f"{prefix}1", f"{prefix}2", f"{prefix}3"]
        bb.cmd("sketch.line", points=[[p1x, f"-({p1z})"], [p2x, f"-({p2z})"], [p3x, f"-({p3z})"]], closed=True, ids=ids)
        bb.cmd("sketch.fillet", points=[{"a": ids[0], "b": ids[1]}, {"a": ids[1], "b": ids[2]}, {"a": ids[2], "b": ids[0]}], radius="t3_win_r")

    wins = [
        ("t3_mid_cx + 15 mm", "t3_z_top - t3_chord_t", "t3_mid_cx + 67 mm", "t3_z_top - t3_chord_t", "t3_mid_cx + 41 mm", "t3_z_bot + t3_chord_t", "w0"),
        ("t3_mid_cx + 54 mm", "t3_z_bot + t3_chord_t", "t3_mid_cx + 108 mm", "t3_z_bot + t3_chord_t", "t3_mid_cx + 81 mm", "t3_z_top - t3_chord_t", "w1"),
        ("t3_mid_cx - 15 mm", "t3_z_top - t3_chord_t", "t3_mid_cx - 67 mm", "t3_z_top - t3_chord_t", "t3_mid_cx - 41 mm", "t3_z_bot + t3_chord_t", "w2"),
        ("t3_mid_cx - 54 mm", "t3_z_bot + t3_chord_t", "t3_mid_cx - 108 mm", "t3_z_bot + t3_chord_t", "t3_mid_cx - 81 mm", "t3_z_top - t3_chord_t", "w3"),
    ]
    for wi, args in enumerate(wins):
        b.bore_expr("-y", "t3_bw", "t3_bw", lambda bb, a=args: draw_tri(bb, *a),
                    entry_ch_expr="t3_win_ch", exit_ch_expr="t3_win_ch", through=True, targets=[body], name_prefix=f"T3M_W{wi}")

    # 2x4 lap countersunk holes on y=0
    li = 0
    for lx in ("t3_lap_x0", "t3_lap_x1", "span_x - t3_lap_x0", "span_x - t3_lap_x1"):
        for lz in ("t3_lap_z0", "t3_lap_z1"):
            b.circle_bore_expr("+y", lx, "0 mm", lz, "t3_lap_mid_t", "bolt_d", through=True, targets=[body], name_prefix=f"T3M_LH{li}")
            b.countersink_expr("+y", lx, "0 mm", lz, "bolt_d", "bolt_csk_d", targets=[body], name_prefix=f"T3M_LC{li}")
            li += 1

    # 2 top-chord M5 holes + bottom nut slots
    for hi, hx in enumerate(("t3_top_hole_mid_x0", "t3_top_hole_mid_x1")):
        b.circle_bore_expr("+z", hx, "t3_bw / 2", "t3_z_top - t3_chord_t", "t3_chord_t", "bolt_d", through=True, targets=[body], name_prefix=f"T3M_TM5_{hi}")
        b.hex_bore_expr("+z", hx, "t3_bw / 2", "t3_z_top - t3_chord_t", "t3_nut_depth", "nut_f",
                        sc_angle_deg=hex_ang_for_axis("+z", 0.0), through=False, targets=[body], name_prefix=f"T3M_TNut_{hi}")

    # Center pier M5 hole
    b.circle_bore_expr("+y", "t3_mid_cx", "0 mm", "(t3_z_top + t3_z_bot) / 2", "t3_bw", "bolt_d", through=True, targets=[body], name_prefix="T3M_Ctr")
    b.appearance([body], "#FF6347")


def build_comp_t3_top_tile(b: SCBuilder) -> None:
    b.component_create("CompT3TopTile", activate=True, grounded=False)
    body = "T3TopTile"
    b.chamfer_prism_expr(
        lambda bb: bb.sketch_rect_2pt(["0 mm", "0 mm"], ["tile_w", "tile_d"]),
        "XY", "-tile_deck_t", "tile_deck_t",
        top_ch_expr="t3_tile_ch", bot_ch_expr="t3_tile_bot_ch",
        direction="positive", operation="new", body_name=body, name_prefix="TT_Deck",
    )
    b.chamfer_prism_expr(
        lambda bb: bb.sketch_rect_2pt(["t3_rib_x0", "t3_rib_y0"], ["t3_rib_x1", "t3_rib_y1"]),
        "XY", "-tile_deck_t - tile_rib_h", "tile_rib_h + 0.01 mm",
        bot_ch_expr="t3_rib_ch", direction="positive", operation="join", targets=[body], name_prefix="TT_Rib",
    )
    for i in range(4):
        px0 = f"6 mm + {i} * t3_rib_step + t3_rib_w / 2"
        px1 = f"6 mm + {i + 1} * t3_rib_step - t3_rib_w / 2"
        b.bore_expr(
            "+z", "-tile_deck_t - tile_rib_h", "tile_rib_h + 0.01 mm",
            lambda bb, a=px0, c=px1: bb.sketch_rect_2pt([a, "t3_rib_y0 + t3_rib_w"], [c, "t3_rib_y1 - t3_rib_w"]),
            entry_ch_expr="t3_rib_ch", through=False, targets=[body], name_prefix=f"TT_Pkt{i}",
        )
    hi = 0
    for hx in ("t3_tile_hole_x", "tile_w - t3_tile_hole_x"):
        for hy in ("t3_beam_cy", "panel_w - t3_beam_cy"):
            b.circle_bore_expr("-z", hx, hy, "0 mm", "tile_deck_t", "bolt_d", through=True, targets=[body], name_prefix=f"TT_M5_{hi}")
            b.countersink_expr("-z", hx, hy, "0 mm", "bolt_d", "bolt_csk_d", targets=[body], name_prefix=f"TT_C{hi}")
            hi += 1
    b.appearance([body], "#F5DEB3")


def build_comp_t3_mid_cap(b: SCBuilder) -> None:
    b.component_create("CompT3MidCap", activate=True, grounded=False)
    body = "T3MidCap"
    b.chamfer_prism_expr(
        lambda bb: draw_chamf_rect_expr(bb, "0 mm", "0 mm", "cap_size", "cap_size", "post_ch"),
        "XY", "0 mm", "cap_t", top_ch_expr="cap_ch",
        direction="positive", operation="new", body_name=body, name_prefix="MC_Cap",
    )
    # Downward peg: flat_t along |x| <= peg_t / 2, flats of hex at +/-Y (vertices at +/-X) -> sc_ang = 30.0
    peg_b = build_hex_peg_expr(
        b, "XY", "0 mm", "0 mm", "0 mm", "negative",
        "peg_len", "socket_f - 0.49 mm", "peg_t", "peg_tip_ch", "peg_base_ch",
        30.0, "MC_Peg", "MC_Peg", flat_along_u=True,
    )
    b.hex_bore_expr("+x", "-thick / 2", "0 mm", "-pin_off", "thick", "pin_f",
                    sc_angle_deg=hex_ang_for_axis("+x", 0.0), through=True, targets=[peg_b], name_prefix="MC_Pin")
    b.combine(body, [peg_b], operation="join", name="MC_Join")
    b.appearance([body], "#696969")


# ---------------------------------------------------------------------------
# Assemble Master Design
# ---------------------------------------------------------------------------
def build_master(include_tier3: bool) -> SCBuilder:
    name = "desk_stand_tier3_c_master" if include_tier3 else "desk_stand_master"
    b = SCBuilder(name)
    add_root_parameters(b, include_tier3)

    # Create all internal components
    build_comp_desk_panel(b)
    build_comp_frame(b, "CompFrameOuter", "FrameOuter", "outer", "body_h", "slot_n", "slot_top_y", "open_h", "xb_")
    build_comp_frame(b, "CompFrameMid", "FrameMid", "mid", "body_h", "slot_n", "slot_top_y", "open_h", "xb_")
    build_comp_base(b)
    build_comp_base_x(b)
    build_comp_base_seam(b)
    build_comp_board(b)
    for cname, bname, full, screw, hand in (
        ("CompBracketFull", "BracketFull", True, True, 1),
        ("CompBracketFullM", "BracketFullM", True, True, -1),
        ("CompBracketFullSeam", "BracketFullSeam", True, False, 1),
        ("CompBracketFullSeamM", "BracketFullSeamM", True, False, -1),
        ("CompMidR", "MidR", False, True, 1),
        ("CompMidL", "MidL", False, True, -1),
        ("CompMidRSeam", "MidRSeam", False, False, 1),
        ("CompMidLSeam", "MidLSeam", False, False, -1),
    ):
        build_comp_bracket(b, cname, bname, full, screw, hand)
    build_comp_tie_beam(b)
    build_comp_brace_v2(b)

    if include_tier3:
        build_comp_frame(b, "CompT3Frame", "T3Frame", "mid", "tier3_h", "t3_slot_n", "t3_slot_top_y", "t3_open_h", "t3_xb_")
        build_comp_t3_beam_end(b, False)
        build_comp_t3_beam_end(b, True)
        build_comp_t3_beam_mid(b)
        build_comp_t3_top_tile(b)
        build_comp_t3_mid_cap(b)

    # --- Place ALL occurrences using pure root-parameter expressions ---
    # 1. Desktop
    place_multi(b, "CompDeskPanel", [(R_Z90, "desk_l", "desk_y0", "-desk_t")])

    # 2. Frames (1-2 tier)
    outer_pl = []
    mid_pl = []
    for k in (0, 1, 2):
        fx = f"{k} * pitch_x" if k > 0 else "0 mm"
        for m in (0, 1):
            fy = f"{m} * panel_w + panel_w / 2"
            for j in (0, 1):
                fz = "z0" if j == 0 else "z1"
                if k == 2:
                    outer_pl.append((R_FRAME_R, f"{fx} + thick", fy, fz))
                elif k == 0:
                    outer_pl.append((R_FRAME_L, fx, fy, fz))
                else:
                    mid_pl.append((R_FRAME_L, fx, fy, fz))
    place_multi(b, "CompFrameOuter", outer_pl)
    place_multi(b, "CompFrameMid", mid_pl)

    # 3. Bases (k=0 longitudinal, k=1,2 base_x + base_seam)
    place_multi(b, "CompBase", [
        (R_ZM90, "0 mm", "panel_w", "0 mm"),
        (R_ZM90, "0 mm", "stand_d", "0 mm"),
    ])
    place_multi(b, "CompBaseX", [
        (R_ID, "pitch_x", "0 mm", "0 mm"),
        (R_Z180, "pitch_x + base_x_len", "stand_d", "0 mm"),
    ])
    place_multi(b, "CompBaseSeam", [
        (R_ZM90, "pitch_x", "panel_w + post_w", "0 mm"),
        (R_Z90, "2 * pitch_x + thick", "panel_w - post_w", "0 mm"),
    ])

    # 4. Boards (bay 0 top, bay 1 level 0 & top; odd bay rotated 180 deg)
    board_pl = []
    for c, j in ((1, 0), (0, 1), (1, 1)):
        bz = "z1 - board_t" if j == 0 else "z2 - board_t"
        bx0 = "thick + end_gap" if c == 0 else "pitch_x + thick + end_gap"
        if c % 2 == 0:
            board_pl.append((R_ID, bx0, "0 mm", bz))
            board_pl.append((R_Z180, f"({bx0}) + board_l", "stand_d", bz))
        else:
            # Odd bay rotated 180 deg around board pair center
            board_pl.append((R_Z180, f"({bx0}) + board_l", "stand_d", bz))
            board_pl.append((R_ID, bx0, "0 mm", bz))
    place_multi(b, "CompBoard", board_pl)

    # 5. Brackets (computed symbolically to match desk_stand.scad BRACKETS)
    bays, levels = 2, 2
    shelf_bay = 1

    def has_board(c: int, j: int) -> bool:
        return 0 <= c < bays and (c == shelf_bay or j == levels - 1)

    brk_pl: dict[str, list[tuple[list[list[float]], str, str, str]]] = {}
    beams = [("0 mm", 1, True), ("panel_w", -1, False), ("panel_w", 1, False), ("stand_d", -1, True)]
    for j in range(levels):
        for c in range(bays):
            if not has_board(c, j):
                continue
            for side in (0, 1):
                for bi, (by, hy, screw) in enumerate(beams):
                    k = c + side
                    hx = 1 if side == 0 else -1
                    full = (k == 0 or k == bays) or not has_board(c + (1 if side == 1 else -1), j)
                    bx = f"{k} * pitch_x + thick" if (side == 0 and k > 0) else ("thick" if side == 0 else f"{k} * pitch_x")
                    bz = "z1" if j == 0 else "z2"
                    hand = hx * hy
                    if full:
                        cn = f"CompBracketFull{'' if screw else 'Seam'}{'' if hand > 0 else 'M'}"
                    else:
                        cn = f"CompMid{'R' if hand > 0 else 'L'}{'' if screw else 'Seam'}"
                    R = R_ID if hx > 0 else R_Z180
                    brk_pl.setdefault(cn, []).append((R, bx, by, bz))
                    # Add lower brace_v2 brackets for (c=0, j=1, bi=0)
                    if c == 0 and j == 1 and bi == 0:
                        cnb = f"CompBracketFull{'' if hand > 0 else 'M'}"
                        brk_pl.setdefault(cnb, []).append((R, bx, by, "z2 + brace_dz"))
    for cn, pls in brk_pl.items():
        place_multi(b, cn, pls)

    # 6. Brace v2 & Tie beam (bay 0, level 1, front)
    place_multi(b, "CompBraceV2", [(R_ID, "thick", "0 mm", "z2")])
    place_multi(b, "CompTieBeam", [(R_ID, "thick + end_gap", "0 mm", "z2 + brace_dz - board_t")])

    # 7. Tier 3 Plan C
    if include_tier3:
        place_multi(b, "CompT3Frame", [
            (R_FRAME_L, "0 mm", "panel_w / 2", "z2"),
            (R_FRAME_L, "0 mm", "panel_w + panel_w / 2", "z2"),
            (R_FRAME_R, "2 * pitch_x + thick", "panel_w / 2", "z2"),
            (R_FRAME_R, "2 * pitch_x + thick", "panel_w + panel_w / 2", "z2"),
        ])

        end_l_pl = [
            (R_ID, "thick", "t3_beam_y_off", "z3"),
            (R_Z180, "thick + span_x", "t3_beam_seam_y", "z3"),
            (R_ID, "thick", "panel_w + t3_beam_y_off", "z3"),
            (R_Z180, "thick + span_x", "stand_d - t3_beam_y_off", "z3"),
        ]
        end_r_pl = [
            (R_ID, "thick + span_x", "t3_beam_y_off", "z3"),
            (R_Z180, "thick", "t3_beam_seam_y", "z3"),
            (R_ID, "thick + span_x", "panel_w + t3_beam_y_off", "z3"),
            (R_Z180, "thick", "stand_d - t3_beam_y_off", "z3"),
        ]
        place_multi(b, "CompT3BeamEndL", end_l_pl)
        place_multi(b, "CompT3BeamEndR", end_r_pl)
        place_multi(b, "CompT3BeamMid", end_l_pl)

        place_multi(b, "CompT3TopTile", [
            (R_ID, "thick + end_gap", "0 mm", "z3"),
            (R_ID, "thick + end_gap + tile_w + t3_tile_gap", "0 mm", "z3"),
            (R_Z180, "thick + end_gap + tile_w", "stand_d", "z3"),
            (R_Z180, "thick + end_gap + 2 * tile_w + t3_tile_gap", "stand_d", "z3"),
        ])
        place_multi(b, "CompT3MidCap", [
            (R_ID, "pitch_x + thick / 2", "slot_off", "z2"),
            (R_ID, "pitch_x + thick / 2", "panel_w - slot_off", "z2"),
            (R_ID, "pitch_x + thick / 2", "panel_w + slot_off", "z2"),
            (R_ID, "pitch_x + thick / 2", "stand_d - slot_off", "z2"),
        ])

    return b


def main() -> int:
    ap = argparse.ArgumentParser(description="Build expression-driven single-file master SolidCraft designs")
    ap.add_argument("targets", nargs="*", help="master_2tier | master_tier3_c (default: both)")
    ap.add_argument("--keep-scripts", action="store_true")
    args = ap.parse_args()

    all_targets = {
        "master_2tier": (False, MASTER_DIR / "desk_stand_master.sc"),
        "master_tier3_c": (True, MASTER_DIR / "desk_stand_tier3_c_master.sc"),
    }
    chosen = args.targets if args.targets else list(all_targets.keys())
    MASTER_DIR.mkdir(parents=True, exist_ok=True)
    for t in chosen:
        if t not in all_targets:
            print(f"Unknown target: {t}", file=sys.stderr)
            return 2
        inc_t3, out_sc = all_targets[t]
        print(f">> building master: {out_sc.relative_to(ROOT)}", flush=True)
        builder = build_master(inc_t3)
        sp = (ROOT / "build" / "scripts" / f"{t}.json") if args.keep_scripts else None
        res = builder.run_to_sc(out_sc, script_path=sp)
        stderr = (res.get("stderr") or "").strip()
        if stderr:
            for line in stderr.splitlines():
                if "warn" in line.lower() or "retry" in line.lower() or "error" in line.lower():
                    print(f"   [stderr] {line}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
