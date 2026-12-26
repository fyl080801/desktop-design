"""Single-source-of-truth parameters and derived geometry matching OpenSCAD source files."""
from __future__ import annotations

import math


def hex_d(f: float) -> float:
    return f / math.cos(math.radians(30.0))


def chamfered_rect_2d(w: float, l: float, c: float) -> list[tuple[float, float]]:
    hw, hl = w / 2.0, l / 2.0
    assert 0.0 <= c < min(hw, hl), f"chamfered_rect: c={c} >= min({hw}, {hl})"
    if c == 0.0:
        return [(-hw, -hl), (hw, -hl), (hw, hl), (-hw, hl)]
    return [
        (-hw + c, -hl),
        (hw - c, -hl),
        (hw, -hl + c),
        (hw, hl - c),
        (hw - c, hl),
        (-hw + c, hl),
        (-hw, hl - c),
        (-hw, -hl + c),
    ]


def x_brace_holes(w: float, h: float, bar_w: float) -> list[list[tuple[float, float]]]:
    a, b = w / 2.0, h / 2.0
    hyp = math.hypot(a, b)
    t = bar_w / 2.0
    y0 = t * hyp / a
    x0 = t * hyp / b
    assert y0 < b and x0 < a, "x_brace_holes: brace too wide"
    xb = (b - y0) * a / b
    yb = b - (b / a) * x0
    return [
        [(0.0, -y0), (xb, -b), (-xb, -b)],
        [(0.0, y0), (-xb, b), (xb, b)],
        [(-x0, 0.0), (-a, -yb), (-a, yb)],
        [(x0, 0.0), (a, yb), (a, -yb)],
    ]


# ---------------------------------------------------------------------------
# Printer bed (Bambu Lab H3C)
# ---------------------------------------------------------------------------
BED = (330.0, 320.0, 325.0)

# ---------------------------------------------------------------------------
# desk_panel.scad
# ---------------------------------------------------------------------------
PANEL = {
    "panel_w": 600.0,
    "panel_l": 1000.0,
    "panel_t": 25.0,
    "corner_r": 20.0,
    "edge_r": 3.0,
}

# ---------------------------------------------------------------------------
# ds_frame.scad
# ---------------------------------------------------------------------------
FRAME = {
    "panel_w": 290.0,
    "body_h": 258.91,
    "thick": 29.4,
    "post_w": 34.3,
    "post_ch": 1.96,
    "slot_off": 17.15,
    "slot_w": 9.8,
    "slot_l": 29.4,
    "slot_cc": 2.45,
    "slot_ch": 0.86,
    "slot_first": 22.38,
    "slot_pitch": 51.78,
    "slot_n": 5,
    "mid_pins": True,
    "screw_f": 5.145,
    "csk_d": 10.5,
    "socket_f": 14.7,
    "socket_depth": 11.0,
    "socket_ch": 0.98,
    "peg_f": 14.21,
    "peg_t": 14.455,
    "peg_len": 10.5,
    "peg_tip_ch": 0.735,
    "peg_base_ch": 0.735,
    "pin_f": 5.145,
    "pin_off": 6.0,
    "pin_ch": 0.86,
    "pin_lip": 0.5,
    "bar_top": 24.5,
    "bar_h_top": 34.3,
    "bar_h_bot": 36.58,
    "pocket_rim": 4.9,
    "pocket_depth": 4.9,
    "rib_angle": 54.0,
    "rib_pitch": 12.31,
    "rib_phase": 0.0,
    "small_ch": 0.98,
    "brace_top": 14.7,
    "brace_w": 39.36,
    "lip_w": 4.9,
    "lip_h": 4.9,
    "lip_ch": 0.735,
}
FRAME["open_w"] = FRAME["panel_w"] - 2.0 * FRAME["post_w"]
FRAME["slot_x"] = FRAME["panel_w"] / 2.0 - FRAME["slot_off"]
FRAME["slot_ys"] = [FRAME["slot_first"] + i * FRAME["slot_pitch"] for i in range(FRAME["slot_n"])]
FRAME["pin_ys"] = [
    (FRAME["slot_ys"][i] + FRAME["slot_ys"][i + 1]) / 2.0 for i in range(FRAME["slot_n"] - 1)
]
FRAME["csk_depth"] = (FRAME["csk_d"] - FRAME["screw_f"]) / 2.0
FRAME["total_h"] = FRAME["body_h"] + FRAME["peg_len"]
FRAME["open_y0"] = FRAME["bar_h_bot"]
FRAME["open_h"] = FRAME["body_h"] - FRAME["bar_h_top"] - FRAME["bar_h_bot"]
FRAME["rib_h"] = FRAME["pocket_depth"] - FRAME["small_ch"]
FRAME["post_profile"] = [
    (0.0, 0.0),
    (FRAME["post_w"] - FRAME["post_ch"], 0.0),
    (FRAME["post_w"], FRAME["post_ch"]),
    (FRAME["post_w"], FRAME["thick"] - FRAME["post_ch"]),
    (FRAME["post_w"] - FRAME["post_ch"], FRAME["thick"]),
    (FRAME["post_ch"], FRAME["thick"]),
    (0.0, FRAME["thick"] - FRAME["post_ch"]),
]

# ---------------------------------------------------------------------------
# ds_board.scad (joint = "bolt")
# ---------------------------------------------------------------------------
BOARD = {
    "bay_w": 230.0,
    "end_gap": 0.3,
    "board_d": 290.0,
    "board_t": 28.91,
    "deck_t": 4.655,
    "beam_w": 11.56,
    "beam_ch": 1.96,
    "beam_in_ch": 2.45,
    "deck_fil": 2.54,
    "rib_off": (27.76, 80.7),
    "rib_ref_l": 229.4,
    "rib_w_top": 12.04,
    "rib_w_bot": 5.84,
    "rib_h": 14.455,
    "rib_hole_f": 4.9,
    "rib_hole_drop": 14.21,
    "rib_hole_pitch": 29.65,
    "rib_hole_n": 8,
    "bolt_d": 5.5,
    "bolt_csk_d": 10.5,
    "nut_f": 8.2,
    "nut_depth": 5.0,
    "beam_screw": True,
    "screw_f": 5.145,
    "screw_ang": 30.0,
    "screw_x": 9.52,
    "csk_d": 10.5,
}
BOARD["board_l"] = BOARD["bay_w"] - 2.0 * BOARD["end_gap"]
BOARD["rib_k"] = BOARD["board_l"] / BOARD["rib_ref_l"]
BOARD["rib_xs"] = [
    BOARD["board_l"] / 2.0 + o * BOARD["rib_k"]
    for o in (-BOARD["rib_off"][1], -BOARD["rib_off"][0], BOARD["rib_off"][0], BOARD["rib_off"][1])
]
BOARD["rib_hole_ys"] = [
    BOARD["board_d"] / 2.0 + (i - (BOARD["rib_hole_n"] - 1) / 2.0) * BOARD["rib_hole_pitch"]
    for i in range(BOARD["rib_hole_n"])
]
BOARD["deck_z"] = BOARD["board_t"] - BOARD["deck_t"]
BOARD["screw_z"] = BOARD["board_t"] / 2.0
BOARD["bolt_xs"] = [
    (BOARD["rib_xs"][0] + BOARD["rib_xs"][1]) / 2.0,
    (BOARD["rib_xs"][2] + BOARD["rib_xs"][3]) / 2.0,
]
BOARD["bolt_z"] = BOARD["board_t"] / 2.0

# ---------------------------------------------------------------------------
# ds_bracket.scad & ds_bracket_mid.scad
# ---------------------------------------------------------------------------
BRACKET = {
    "plate_w": 20.34,
    "seat_y0": 2.15,
    "beam_gap": 0.24,
    "top_gap": 0.2,
    "peg_clear": 0.25,
    "mid_gap": 0.3,
    "mid_short": 0.3,
    "edge_ch": 1.47,
    "screw_ang": 0.0,
    "slope_ch": 1.0,
    "brace_bar_w": 30.0,
    "nut_f": 8.2,
    "nut_depth": 5.0,
}
_slot_z = FRAME["slot_ys"][-1] - FRAME["body_h"]
BRACKET["slot_y"] = FRAME["slot_off"]
BRACKET["slot_z"] = _slot_z
BRACKET["peg_y0"] = FRAME["slot_off"] - FRAME["slot_w"] / 2.0 + BRACKET["peg_clear"]
BRACKET["peg_y1"] = FRAME["slot_off"] + FRAME["slot_w"] / 2.0 - BRACKET["peg_clear"]
BRACKET["peg_z0"] = _slot_z - FRAME["slot_l"] / 2.0 + BRACKET["peg_clear"]
BRACKET["peg_z1"] = _slot_z + FRAME["slot_l"] / 2.0 - BRACKET["peg_clear"]
BRACKET["peg_cc"] = FRAME["slot_cc"] - BRACKET["peg_clear"] / 2.0
BRACKET["plate_y0"] = BOARD["beam_w"] + BRACKET["beam_gap"]
BRACKET["plate_y1"] = BRACKET["peg_y1"]
BRACKET["plate_top"] = -(BOARD["deck_t"] + BRACKET["top_gap"])
BRACKET["top_fz0"] = (
    -BOARD["deck_t"] - BOARD["deck_fil"] + (BRACKET["plate_y0"] - BOARD["beam_w"]) - BRACKET["top_gap"] * math.sqrt(2.0)
)
BRACKET["top_fy1"] = BRACKET["plate_y0"] + (BRACKET["plate_top"] - BRACKET["top_fz0"])
BRACKET["seat_top"] = -BOARD["board_t"]
BRACKET["screw_x"] = BOARD["end_gap"] + BOARD["screw_x"]
BRACKET["screw_z"] = BRACKET["seat_top"] + BOARD["screw_z"]
BRACKET["z_low"] = BRACKET["peg_z0"] - 1.0
_brace_dz = FRAME["slot_ys"][-1] - FRAME["slot_ys"][0]
BRACKET["slope_ang"] = math.degrees(math.atan2(_brace_dz, BOARD["bay_w"]))
_slope_rad = math.radians(BRACKET["slope_ang"])
BRACKET["slope_z0"] = _slot_z - (BRACKET["brace_bar_w"] / 2.0) / math.cos(_slope_rad)
BRACKET["slope_x0"] = max(0.0, (BRACKET["peg_z0"] - BRACKET["slope_z0"]) / math.tan(_slope_rad))
BRACKET["slope_z1"] = BRACKET["slope_z0"] + BRACKET["plate_w"] * math.tan(_slope_rad)
BRACKET["plate_profile"] = [
    (BRACKET["seat_y0"], BRACKET["z_low"]),
    (BRACKET["plate_y1"], BRACKET["z_low"]),
    (BRACKET["plate_y1"], BRACKET["plate_top"] - BRACKET["edge_ch"]),
    (BRACKET["plate_y1"] - BRACKET["edge_ch"], BRACKET["plate_top"]),
    (BRACKET["top_fy1"], BRACKET["plate_top"]),
    (BRACKET["plate_y0"], BRACKET["top_fz0"]),
    (BRACKET["plate_y0"], BRACKET["seat_top"]),
    (BRACKET["seat_y0"], BRACKET["seat_top"]),
]

# ---------------------------------------------------------------------------
# ds_tie_beam.scad
# ---------------------------------------------------------------------------
TIE_BEAM = {
    "beam_ch": 1.96,
    "beam_in_ch": 2.45,
    "flange_ch": 1.0,
    "back_gap": 0.2,
    "bolt_d": 5.5,
}
TIE_BEAM["board_l"] = BOARD["board_l"]
TIE_BEAM["beam_w"] = BOARD["beam_w"]
TIE_BEAM["board_t"] = BOARD["board_t"]
TIE_BEAM["deck_t"] = BOARD["deck_t"]
TIE_BEAM["deck_z"] = BOARD["deck_z"]
TIE_BEAM["deck_fil"] = BOARD["deck_fil"]
TIE_BEAM["beam_d"] = BRACKET["plate_y1"] - TIE_BEAM["back_gap"]
TIE_BEAM["screw_x"] = BOARD["screw_x"]
TIE_BEAM["screw_z"] = BOARD["screw_z"]
TIE_BEAM["csk_d"] = FRAME["csk_d"]

# ---------------------------------------------------------------------------
# ds_brace_v2.scad
# ---------------------------------------------------------------------------
BRACE_V2 = {
    "skip_slots": 3,
    "brace_t": 12.0,
    "side_gap": 0.3,
    "bar_w": 30.0,
    "bar_ch": 1.0,
    "ear_ch": 1.47,
    "bolt_d": 5.5,
    "nut_f": 8.2,
    "nut_depth": 5.0,
    "pad_clear": 1.0,
    "pocket_rim": 4.0,
    "pocket_depth": 4.0,
    "pocket_ch": 1.0,
    "hole_d": 12.0,
    "hole_pitch": 24.0,
    "hole_gap": 4.0,
}
_top_i = len(FRAME["slot_ys"]) - 1
_bot_i = _top_i - (BRACE_V2["skip_slots"] + 1)
BRACE_V2["dz"] = FRAME["slot_ys"][_bot_i] - FRAME["slot_ys"][_top_i]
BRACE_V2["bay_w"] = BOARD["bay_w"]
BRACE_V2["Y0"] = BRACKET["plate_y1"]
BRACE_V2["Y1"] = BRACKET["plate_y1"] + BRACE_V2["brace_t"]
BRACE_V2["z_top_c"] = FRAME["slot_ys"][_top_i] - FRAME["body_h"]
BRACE_V2["z_bot_c"] = BRACE_V2["z_top_c"] + BRACE_V2["dz"]
BRACE_V2["z_top"] = BRACKET["plate_top"]
BRACE_V2["z_bot"] = BRACKET["peg_z0"] + BRACE_V2["dz"]
BRACE_V2["seat_top"] = BRACKET["seat_top"]
BRACE_V2["ear_w"] = BRACKET["plate_w"]
BRACE_V2["screw_x"] = BOARD["end_gap"] + BOARD["screw_x"]
BRACE_V2["screw_z_top"] = BRACKET["seat_top"] + BOARD["screw_z"]
BRACE_V2["screw_z_bot"] = BRACE_V2["screw_z_top"] + BRACE_V2["dz"]
BRACE_V2["bar_ang"] = math.degrees(math.atan2(BRACE_V2["z_top_c"] - BRACE_V2["z_bot_c"], BRACE_V2["bay_w"]))
_ba_rad = math.radians(BRACE_V2["bar_ang"])
BRACE_V2["bar_len"] = math.hypot(BRACE_V2["bay_w"], BRACE_V2["z_top_c"] - BRACE_V2["z_bot_c"])
BRACE_V2["x_pocket_zone0"] = BRACE_V2["ear_w"] + BRACE_V2["pad_clear"]
BRACE_V2["x_pocket_end"] = BRACE_V2["x_pocket_zone0"] + BRACE_V2["pocket_rim"]
_cross_s = BRACE_V2["bar_w"] / 2.0 * (1.0 / math.sin(2.0 * _ba_rad) + 1.0 / math.tan(2.0 * _ba_rad))
_hs0 = _cross_s + BRACE_V2["hole_d"] / 2.0 + BRACE_V2["hole_gap"]
_hs1 = (BRACE_V2["bay_w"] / 2.0 - BRACE_V2["x_pocket_end"] - BRACE_V2["hole_gap"] - BRACE_V2["hole_d"] / 2.0) / math.cos(_ba_rad)
_hn = math.floor((_hs1 - _hs0) / BRACE_V2["hole_pitch"]) + 1 if _hs1 >= _hs0 else 0
BRACE_V2["hole_ss"] = (
    [_hs0] if _hn == 1 else [_hs0 + i * (_hs1 - _hs0) / (_hn - 1) for i in range(_hn)]
)
BRACE_V2["bolt_min"] = BRACE_V2["Y1"] - BRACE_V2["nut_depth"] + 4.7

# ---------------------------------------------------------------------------
# ds_base.scad / ds_base_x.scad / ds_base_seam.scad
# ---------------------------------------------------------------------------
BASE = {
    "base_h": 19.6,
    "seat_gap": 0.05,
    "bot_ch": 1.96,
    "slot_wall": 4.5,
    "slot_top": 4.0,
    "slot_roof_ch": 4.5,
    "slot_ch": 0.5,
    "slot_max_l": 60.0,
    "slot_rib_w": 4.0,
}
BASE["L"] = FRAME["panel_w"]
BASE["T"] = FRAME["thick"]
BASE["pad_l"] = FRAME["post_w"]
BASE["mid_w"] = FRAME["bar_top"]
BASE["sock_x"] = (FRAME["slot_off"], FRAME["panel_w"] - FRAME["slot_off"])
BASE["sock_d"] = FRAME["socket_depth"]
BASE["pin_z"] = BASE["base_h"] + BASE["seat_gap"] - FRAME["pin_off"]
BASE["slot_w"] = BASE["mid_w"] - 2.0 * BASE["slot_wall"]
BASE["slot_depth"] = BASE["base_h"] - BASE["slot_top"]


def base_pocket_cells(x0: float, span_l: float) -> list[tuple[float, float]]:
    """Return list of (center_x, cell_l) for base mid-span bottom pockets."""
    zone_l = span_l - 2.0 * BASE["slot_wall"]
    n = max(1, math.ceil((zone_l + BASE["slot_rib_w"]) / (BASE["slot_max_l"] + BASE["slot_rib_w"])))
    cell_l = (zone_l - (n - 1) * BASE["slot_rib_w"]) / n
    return [
        (x0 + BASE["slot_wall"] + i * (cell_l + BASE["slot_rib_w"]) + cell_l / 2.0, cell_l)
        for i in range(n)
    ]


# ---------------------------------------------------------------------------
# Tier 3 Plan C (ds_t3_beam_end / ds_t3_beam_mid / ds_t3_top / mid_cap)
# ---------------------------------------------------------------------------
LAYOUT = {
    "bays": 2,
    "bay_w": 230.0,
    "levels": 2,
    "shelf_bay": 1,
    "base_x_bay": 1,
    "modules": 2,
    "desk_w": 600.0,
    "desk_l": 1000.0,
    "desk_t": 33.0,
    "tier3_h": 258.91,
    "use_brace": True,
    "brace_pos": (0, -1, 0),
}
LAYOUT["T"] = FRAME["thick"]
LAYOUT["P"] = FRAME["panel_w"]
LAYOUT["BH"] = FRAME["body_h"]
LAYOUT["z0"] = BASE["base_h"] + BASE["seat_gap"]
LAYOUT["pitch_x"] = FRAME["thick"] + LAYOUT["bay_w"]
LAYOUT["stand_w"] = (LAYOUT["bays"] + 1) * FRAME["thick"] + LAYOUT["bays"] * LAYOUT["bay_w"]
LAYOUT["stand_d"] = LAYOUT["modules"] * FRAME["panel_w"]
LAYOUT["span_x"] = LAYOUT["stand_w"] - 2.0 * FRAME["thick"]
LAYOUT["z2"] = LAYOUT["z0"] + LAYOUT["levels"] * FRAME["body_h"]
LAYOUT["z3"] = LAYOUT["z2"] + LAYOUT["tier3_h"]
LAYOUT["stand_h"] = LAYOUT["z2"]
LAYOUT["desk_y0"] = -(LAYOUT["desk_w"] - LAYOUT["stand_d"]) / 2.0

T3_BEAM = {
    "tier3_h": 258.91,
    "span_x": LAYOUT["span_x"],
    "bw": 21.6,
    "beam_mid_h": 52.0,
    "chord_t": 10.0,
    "end_l": 125.0,
    "lap_l": 40.0,
    "lap_clear": 0.15,
    "lap_x_clear": 0.2,
    "knee_slots": 2,
    "cb_peg_clear": 0.25,
    "win_r": 3.0,
    "beam_ch": 1.5,
    "win_ch": 1.0,
    "tile_deck_t": 6.0,
    "tile_gap": 0.6,
    "tile_hole_x": 42.0,
    "m5_d": 5.5,
    "m5_csk_d": 10.5,
    "nut_f": 8.2,
    "nut_depth": 4.5,
    "lap_dx": 10.0,
    "mid_pier_hw": 8.0,
}
T3_BEAM["z_b_top"] = -T3_BEAM["tile_deck_t"]
T3_BEAM["z_b_bot"] = T3_BEAM["z_b_top"] - T3_BEAM["beam_mid_h"]
T3_BEAM["cb_t"] = FRAME["slot_w"] - 2.0 * T3_BEAM["cb_peg_clear"]
T3_BEAM["cb_peg_h"] = FRAME["slot_l"] - 2.0 * T3_BEAM["cb_peg_clear"]
T3_BEAM["cb_peg_cc"] = FRAME["slot_cc"] - T3_BEAM["cb_peg_clear"] / 2.0
T3_BEAM["cb_slot_zs"] = [
    FRAME["slot_ys"][-1 - i] - T3_BEAM["tier3_h"] for i in range(T3_BEAM["knee_slots"])
]
T3_BEAM["cb_z_bot"] = T3_BEAM["cb_slot_zs"][-1] - T3_BEAM["cb_peg_h"] / 2.0
T3_BEAM["beam_y_back"] = FRAME["slot_off"] + T3_BEAM["cb_t"] / 2.0
T3_BEAM["beam_y_off"] = T3_BEAM["beam_y_back"] - T3_BEAM["bw"]
T3_BEAM["beam_cy"] = T3_BEAM["beam_y_off"] + T3_BEAM["bw"] / 2.0
T3_BEAM["beam_seam_y"] = FRAME["panel_w"] - T3_BEAM["beam_y_off"]
T3_BEAM["end_full_l"] = T3_BEAM["end_l"] - T3_BEAM["lap_l"]
T3_BEAM["lap_end_t"] = T3_BEAM["bw"] / 2.0
T3_BEAM["lap_xs"] = [T3_BEAM["end_full_l"] + T3_BEAM["lap_dx"], T3_BEAM["end_l"] - T3_BEAM["lap_dx"]]
T3_BEAM["lap_zs"] = [T3_BEAM["z_b_top"] - T3_BEAM["chord_t"], T3_BEAM["z_b_bot"] + T3_BEAM["chord_t"]]
T3_BEAM["mid_x0"] = T3_BEAM["end_full_l"] + T3_BEAM["lap_x_clear"]
T3_BEAM["mid_x1"] = T3_BEAM["span_x"] - T3_BEAM["mid_x0"]
T3_BEAM["mid_total_l"] = T3_BEAM["mid_x1"] - T3_BEAM["mid_x0"]
T3_BEAM["mid_body_x0"] = T3_BEAM["end_l"] + T3_BEAM["lap_x_clear"]
T3_BEAM["mid_body_x1"] = T3_BEAM["span_x"] - T3_BEAM["mid_body_x0"]
T3_BEAM["mid_cx"] = T3_BEAM["span_x"] / 2.0
T3_BEAM["lap_mid_t"] = T3_BEAM["bw"] / 2.0 - T3_BEAM["lap_clear"]
T3_BEAM["tile_w"] = (T3_BEAM["span_x"] - 2.0 * BOARD["end_gap"] - T3_BEAM["tile_gap"]) / 2.0
T3_BEAM["beam_top_hole_end_x"] = BOARD["end_gap"] + T3_BEAM["tile_hole_x"]
T3_BEAM["beam_top_hole_mid_xs"] = [
    BOARD["end_gap"] + T3_BEAM["tile_w"] - T3_BEAM["tile_hole_x"],
    BOARD["end_gap"] + T3_BEAM["tile_w"] + T3_BEAM["tile_gap"] + T3_BEAM["tile_hole_x"],
]

T3_TOP = {
    "tile_rib_h": 16.0,
    "tile_rib_w": 5.5,
    "tile_rib_n": 5,
    "tile_ch": 1.5,
    "tile_bot_ch": 1.5,
    "rib_ch": 1.0,
}
T3_TOP["tile_w"] = T3_BEAM["tile_w"]
T3_TOP["tile_d"] = (LAYOUT["stand_d"] - T3_BEAM["tile_gap"]) / 2.0
T3_TOP["tile_h"] = T3_BEAM["tile_deck_t"] + T3_TOP["tile_rib_h"]
T3_TOP["rib_y0"] = T3_BEAM["beam_y_back"] + 3.0
T3_TOP["rib_y1"] = FRAME["panel_w"] - T3_BEAM["beam_y_back"] - 3.0
T3_TOP["tile_rib_xs"] = [
    6.0 + i * ((T3_TOP["tile_w"] - 12.0) / (T3_TOP["tile_rib_n"] - 1))
    for i in range(T3_TOP["tile_rib_n"])
]
T3_TOP["rib_x0"] = T3_TOP["tile_rib_xs"][0] - T3_TOP["tile_rib_w"] / 2.0
T3_TOP["rib_x1"] = T3_TOP["tile_rib_xs"][-1] + T3_TOP["tile_rib_w"] / 2.0
T3_TOP["rib_py0"] = T3_TOP["rib_y0"] + T3_TOP["tile_rib_w"]
T3_TOP["rib_py1"] = T3_TOP["rib_y1"] - T3_TOP["tile_rib_w"]
T3_TOP["tile_hole_ys"] = [T3_BEAM["beam_cy"], FRAME["panel_w"] - T3_BEAM["beam_cy"]]
T3_TOP["tile_hole_xs"] = [T3_BEAM["tile_hole_x"], T3_TOP["tile_w"] - T3_BEAM["tile_hole_x"]]

MID_CAP = {
    "cap_size": 24.0,
    "cap_t": 3.0,
    "cap_ch": 0.8,
    "peg_clear": 0.245,
}
MID_CAP["peg_f"] = FRAME["socket_f"] - 2.0 * MID_CAP["peg_clear"]
MID_CAP["peg_t"] = FRAME["peg_t"]
MID_CAP["peg_len"] = FRAME["peg_len"]
MID_CAP["peg_tip_ch"] = FRAME["peg_tip_ch"]
MID_CAP["peg_base_ch"] = FRAME["peg_base_ch"]
