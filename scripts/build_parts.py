#!/usr/bin/env python3
"""Generate all 22 native parametric SolidCraft part files in parts/*.sc."""
from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path
from typing import Callable, Sequence

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import params as P
from sc_builder import (
    SCBuilder,
    mat_mul,
    mat_rot_x,
    mat_rot_z,
    mat_trans,
    sc_hex_angle,
)

PARTS_DIR = ROOT / "parts"


# ---------------------------------------------------------------------------
# 2D geometry helpers (clipping, offset, rounding) for exact OpenSCAD parity
# ---------------------------------------------------------------------------
def _clip_poly_halfplane(
    poly: list[tuple[float, float]],
    nx: float,
    ny: float,
    d: float,
) -> list[tuple[float, float]]:
    """Clip polygon to half-plane nx*x + ny*y <= d (Sutherland-Hodgman)."""
    if not poly:
        return []
    out: list[tuple[float, float]] = []
    n = len(poly)
    for i in range(n):
        a = poly[i]
        b = poly[(i + 1) % n]
        da = nx * a[0] + ny * a[1] - d
        db = nx * b[0] + ny * b[1] - d
        in_a = da <= 1e-9
        in_b = db <= 1e-9
        if in_a and in_b:
            out.append(b)
        elif in_a and not in_b:
            t = da / (da - db)
            out.append((a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1])))
        elif not in_a and in_b:
            t = da / (da - db)
            out.append((a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1])))
            out.append(b)
    return out


def clip_poly_rect(
    poly: list[tuple[float, float]],
    x0: float,
    y0: float,
    x1: float,
    y1: float,
) -> list[tuple[float, float]]:
    p = _clip_poly_halfplane(poly, -1.0, 0.0, -x0)
    p = _clip_poly_halfplane(p, 1.0, 0.0, x1)
    p = _clip_poly_halfplane(p, 0.0, -1.0, -y0)
    p = _clip_poly_halfplane(p, 0.0, 1.0, y1)
    # Remove near-duplicate consecutive vertices
    dedup: list[tuple[float, float]] = []
    for pt in p:
        if not dedup or math.hypot(pt[0] - dedup[-1][0], pt[1] - dedup[-1][1]) > 1e-6:
            dedup.append(pt)
    if len(dedup) > 1 and math.hypot(dedup[0][0] - dedup[-1][0], dedup[0][1] - dedup[-1][1]) <= 1e-6:
        dedup.pop()
    return dedup


def ensure_ccw(poly: list[tuple[float, float]]) -> list[tuple[float, float]]:
    area2 = sum(
        poly[i][0] * poly[(i + 1) % len(poly)][1] - poly[(i + 1) % len(poly)][0] * poly[i][1]
        for i in range(len(poly))
    )
    return poly if area2 >= 0 else list(reversed(poly))


def offset_convex_round(
    poly: list[tuple[float, float]],
    delta: float,
    arc_segs: int = 8,
) -> list[tuple[float, float]]:
    """Outward Minkowski offset of a convex CCW polygon with rounded corners."""
    pts = ensure_ccw(poly)
    n = len(pts)
    normals: list[tuple[float, float]] = []
    for i in range(n):
        a = pts[i]
        b = pts[(i + 1) % n]
        dx, dy = b[0] - a[0], b[1] - a[1]
        L = math.hypot(dx, dy)
        normals.append((dy / L, -dx / L))  # outward normal for CCW
    out: list[tuple[float, float]] = []
    for i in range(n):
        n_prev = normals[(i - 1) % n]
        n_curr = normals[i]
        a0 = math.atan2(n_prev[1], n_prev[0])
        a1 = math.atan2(n_curr[1], n_curr[0])
        da = a1 - a0
        while da <= -math.pi:
            da += 2.0 * math.pi
        while da > math.pi:
            da -= 2.0 * math.pi
        v = pts[i]
        for k in range(arc_segs + 1):
            ang = a0 + da * k / arc_segs
            out.append((v[0] + delta * math.cos(ang), v[1] + delta * math.sin(ang)))
    return out


def round_convex_poly(
    poly: list[tuple[float, float]],
    r: float,
    arc_segs: int = 10,
) -> list[tuple[float, float]]:
    """Round all corners of a convex polygon with exact fillet radius r."""
    pts = ensure_ccw(poly)
    n = len(pts)
    if r <= 0:
        return pts
    out: list[tuple[float, float]] = []
    for i in range(n):
        p_prev = pts[(i - 1) % n]
        p = pts[i]
        p_next = pts[(i + 1) % n]
        v1 = (p_prev[0] - p[0], p_prev[1] - p[1])
        v2 = (p_next[0] - p[0], p_next[1] - p[1])
        l1, l2 = math.hypot(*v1), math.hypot(*v2)
        u1 = (v1[0] / l1, v1[1] / l1)
        u2 = (v2[0] / l2, v2[1] / l2)
        cos_a = max(-1.0, min(1.0, u1[0] * u2[0] + u1[1] * u2[1]))
        half_a = math.acos(cos_a) / 2.0
        dist = r / math.tan(half_a)
        # Center is along bisector
        bx, by = u1[0] + u2[0], u1[1] + u2[1]
        bl = math.hypot(bx, by)
        dc = r / math.sin(half_a)
        cx, cy = p[0] + dc * bx / bl, p[1] + dc * by / bl
        t1 = (p[0] + dist * u1[0], p[1] + dist * u1[1])
        t2 = (p[0] + dist * u2[0], p[1] + dist * u2[1])
        a1 = math.atan2(t1[1] - cy, t1[0] - cx)
        a2 = math.atan2(t2[1] - cy, t2[0] - cx)
        da = a2 - a1
        while da <= -math.pi:
            da += 2.0 * math.pi
        while da > math.pi:
            da -= 2.0 * math.pi
        for k in range(arc_segs + 1):
            ang = a1 + da * k / arc_segs
            out.append((cx + r * math.cos(ang), cy + r * math.sin(ang)))
    return out


def rot_rect_poly(
    cx: float, cy: float, w: float, h: float, ang_deg: float
) -> list[tuple[float, float]]:
    c, s = math.cos(math.radians(ang_deg)), math.sin(math.radians(ang_deg))
    hw, hh = w / 2.0, h / 2.0
    corners = [(-hw, -hh), (hw, -hh), (hw, hh), (-hw, hh)]
    return [(cx + x * c - y * s, cy + x * s + y * c) for x, y in corners]


def base_pocket_cut(
    b: SCBuilder,
    cx: float,
    cy: float,
    cell_l: float,
    slot_w: float,
    depth: float,
    roof_ch: float,
    entry_ch: float,
    target: str,
    prefix: str,
) -> None:
    """Cut a single bottom lightening pocket with 45 deg roof closure & mouth chamfer."""
    # Straight lower part starting at z = -1.0 up to depth - roof_ch
    straight_h = depth - roof_ch
    sk_s = b.sketch_plane_explicit((0, 0, -1.0), (1, 0, 0), (0, 1, 0), f"{prefix}_S")
    b.sketch_rect_center((cx, cy), cell_l, slot_w)
    b.sketch_finish()
    b.extrude(sk_s, straight_h + 1.0, operation="cut", direction="positive", targets=[target], name=f"{prefix}_S")

    # 45 deg roof closure from z = depth - roof_ch upward to depth
    if roof_ch > 0:
        sk_r = b.sketch_plane_explicit((0, 0, straight_h), (1, 0, 0), (0, 1, 0), f"{prefix}_R")
        b.sketch_rect_center((cx, cy), cell_l, slot_w)
        b.sketch_finish()
        b.extrude(
            sk_r,
            roof_ch,
            operation="cut",
            direction="positive",
            taper=-45.0,
            targets=[target],
            name=f"{prefix}_R",
        )

    # Bottom mouth 45 deg chamfer from z = entry_ch downward to -1.0
    if entry_ch > 0:
        sk_e = b.sketch_plane_explicit((0, 0, entry_ch), (1, 0, 0), (0, 1, 0), f"{prefix}_E")
        b.sketch_rect_center((cx, cy), cell_l, slot_w)
        b.sketch_finish()
        b.extrude(
            sk_e,
            entry_ch + 1.0,
            operation="cut",
            direction="negative",
            taper=45.0,
            targets=[target],
            name=f"{prefix}_E",
        )


def post_holes_cut(b: SCBuilder, x: float, target: str, prefix: str) -> None:
    """Equivalent of ds_base.scad post_holes(x) at y in [0, T]."""
    T = P.BASE["T"]
    H = P.BASE["base_h"]
    pin_z = P.BASE["pin_z"]
    b.hex_bore(
        (x, T / 2.0, H), "-z", P.BASE["sock_d"], P.FRAME["socket_f"], 90.0,
        entry_ch=P.FRAME["socket_ch"], exit_ch=None, targets=[target], name_prefix=f"{prefix}_Sock",
    )
    b.hex_bore(
        (x, 0.0, pin_z), "+y", T, P.FRAME["pin_f"], 90.0,
        entry_ch=P.FRAME["pin_ch"], exit_ch=P.FRAME["pin_ch"], targets=[target], name_prefix=f"{prefix}_Pin",
    )
    b.countersink_cone_cut(
        (x, 0.0, pin_z), "+y", P.FRAME["pin_f"], P.FRAME["csk_d"],
        targets=[target], name_prefix=f"{prefix}_Csk",
    )


def hex_peg_solid(
    b: SCBuilder,
    origin: Sequence[float],
    x_dir: Sequence[float],
    y_dir: Sequence[float],
    f: float,
    length: float,
    flat_t: float,
    tip_ch: float,
    base_ch: float,
    body_name: str,
    prefix: str,
) -> None:
    """Exact OpenSCAD hex_peg(f, len, flat_t, tip_ch, base_ch) extending along x_dir x y_dir."""
    hex_body = f"{body_name}_hx"
    box_body = f"{body_name}_bx"
    b.chamfer_prism(
        lambda bb: bb.sketch_hex((0.0, 0.0), f, sc_hex_angle(90.0)),
        origin, x_dir, y_dir, length,
        top_ch=tip_ch, bot_ch=-base_ch,
        operation="new", body_name=hex_body, name_prefix=f"{prefix}_Hx",
    )
    b.chamfer_prism(
        lambda bb: bb.sketch_rect_center((0.0, 0.0), 2.0 * f, flat_t),
        origin, x_dir, y_dir, length,
        top_ch=0.0, bot_ch=-base_ch,
        operation="new", body_name=box_body, name_prefix=f"{prefix}_Bx",
    )
    b.combine(hex_body, [box_body], operation="intersect", name=f"{prefix}_Clip")
    # Rename via join onto dummy? Better: keep hex_body name or caller uses hex_body.
    # SolidCraft keeps target name!


# ---------------------------------------------------------------------------
# Group A: desk_panel, ds_base_seam, ds_base, ds_base_x, ds_t3_mid_cap
# ---------------------------------------------------------------------------
def build_desk_panel() -> SCBuilder:
    p = P.PANEL
    b = SCBuilder("desk_panel")
    b.param("panel_w", f"{p['panel_w']} mm", "Desktop width (X)", favorite=True)
    b.param("panel_l", f"{p['panel_l']} mm", "Desktop length (Y)", favorite=True)
    b.param("panel_t", f"{p['panel_t']} mm", "Desktop thickness (Z)", favorite=True)
    b.param("corner_r", f"{p['corner_r']} mm", "Corner radius in XY", favorite=True)
    b.param("edge_r", f"{p['edge_r']} mm", "Top/bottom edge fillet radius", favorite=True)

    sk = b.sketch_create("PanelOutline", "XY")
    b.cmd(
        "sketch.rectangle.rounded",
        p0=[0, 0],
        p1=["panel_w", "panel_l"],
        radius="corner_r",
    )
    b.sketch_finish()
    b.extrude(sk, "panel_t", operation="new", body_name="DeskPanel", name="PanelBody")

    # Round top & bottom perimeter edges (tangent_chain=True catches full loop)
    b.cmd(
        "solid.fillet",
        edges=[[p["panel_w"] / 2.0, 0.0, p["panel_t"]], [p["panel_w"] / 2.0, 0.0, 0.0]],
        radius="edge_r",
        tangent_chain=True,
        name="EdgeRounds",
    )
    b.appearance(["DeskPanel"], "#8B4513")
    return b


def build_base_seam() -> SCBuilder:
    b = SCBuilder("ds_base_seam")
    pad_l = P.BASE["pad_l"]
    T = P.BASE["T"]
    H = P.BASE["base_h"]
    Ls = 2.0 * pad_l
    ch = P.BASE["bot_ch"]
    post_ch = P.FRAME["post_ch"]
    b.param("base_h", f"{H} mm", "Base height", favorite=True)
    b.param("seam_len", f"{Ls} mm", "Seam base length (2 * post_w)")
    b.param("thick", f"{T} mm", "Frame thickness")
    b.param("bot_ch", f"{ch} mm", "Bottom chamfer")

    prof = [(x + Ls / 2.0, y + T / 2.0) for x, y in P.chamfered_rect_2d(Ls, T, post_ch)]
    b.chamfer_prism(
        lambda bb: bb.sketch_poly(prof, closed=True),
        (0, 0, 0), (1, 0, 0), (0, 1, 0), H,
        top_ch=0.0, bot_ch=ch,
        operation="new", body_name="BaseSeam", name_prefix="Body",
    )
    for i, sx in enumerate([pad_l - P.FRAME["slot_off"], pad_l + P.FRAME["slot_off"]]):
        post_holes_cut(b, sx, "BaseSeam", f"PH{i}")
    b.appearance(["BaseSeam"], "#708090")
    b.print_face("BaseSeam", [Ls / 2.0, T / 2.0, 0.0])
    return b


def build_base() -> SCBuilder:
    b = SCBuilder("ds_base")
    L, T, H = P.BASE["L"], P.BASE["T"], P.BASE["base_h"]
    pad_l, mid_w, ch = P.BASE["pad_l"], P.BASE["mid_w"], P.BASE["bot_ch"]
    ov = 2.0 * ch + 1.0
    b.param("base_len", f"{L} mm", "Base length (= panel_w)", favorite=True)
    b.param("base_h", f"{H} mm", "Base height", favorite=True)
    b.param("thick", f"{T} mm", "Frame thickness")
    b.param("mid_w", f"{mid_w} mm", "Mid bar width (= bar_top)")
    b.param("bot_ch", f"{ch} mm", "Bottom chamfer")

    r_pad = [(L - pad_l + u, v) for u, v in P.FRAME["post_profile"]]
    l_pad = [(pad_l - u, v) for u, v in P.FRAME["post_profile"]]
    b.chamfer_prism(
        lambda bb: bb.sketch_poly(r_pad, closed=True),
        (0, 0, 0), (1, 0, 0), (0, 1, 0), H,
        top_ch=0.0, bot_ch=ch, operation="new", body_name="Base", name_prefix="PadR",
    )
    b.chamfer_prism(
        lambda bb: bb.sketch_poly(l_pad, closed=True),
        (0, 0, 0), (1, 0, 0), (0, 1, 0), H,
        top_ch=0.0, bot_ch=ch, operation="join", targets=["Base"], name_prefix="PadL",
    )
    b.chamfer_prism(
        lambda bb: bb.sketch_rect_2pt((pad_l - ov, 0.0), (L - pad_l + ov, mid_w)),
        (0, 0, 0), (1, 0, 0), (0, 1, 0), H,
        top_ch=0.0, bot_ch=ch, operation="join", targets=["Base"], name_prefix="Mid",
    )
    for i, sx in enumerate(P.BASE["sock_x"]):
        post_holes_cut(b, sx, "Base", f"PH{i}")
    for i, (cx, cl) in enumerate(P.base_pocket_cells(pad_l, L - 2.0 * pad_l)):
        base_pocket_cut(
            b, cx, mid_w / 2.0, cl, P.BASE["slot_w"],
            P.BASE["slot_depth"], P.BASE["slot_roof_ch"], P.BASE["slot_ch"],
            "Base", f"Pkt{i}",
        )
    b.appearance(["Base"], "#696969")
    b.print_face("Base", [pad_l / 2.0, T / 2.0, 0.0])
    return b


def build_base_x() -> SCBuilder:
    b = SCBuilder("ds_base_x")
    T = P.FRAME["thick"]
    bay_w = P.BOARD["bay_w"]
    Lx = 2.0 * T + bay_w
    H = P.BASE["base_h"]
    W = P.FRAME["post_w"]
    mid_w = P.BASE["mid_w"]
    ch = P.BASE["bot_ch"]
    ov = 2.0 * ch + 1.0
    sock_y = P.FRAME["slot_off"]
    pin_z = P.BASE["pin_z"]
    b.param("bay_w", f"{bay_w} mm", "Clear bay width", favorite=True)
    b.param("base_h", f"{H} mm", "Base height", favorite=True)
    b.param("thick", f"{T} mm", "Frame thickness")
    b.param("mid_w", f"{mid_w} mm", "Mid bar width")

    l_pad = [(p[1], W - p[0]) for p in P.FRAME["post_profile"]]
    r_pad = [(Lx - p[1], W - p[0]) for p in P.FRAME["post_profile"]]
    b.chamfer_prism(
        lambda bb: bb.sketch_poly(l_pad, closed=True),
        (0, 0, 0), (1, 0, 0), (0, 1, 0), H,
        top_ch=0.0, bot_ch=ch, operation="new", body_name="BaseX", name_prefix="PadL",
    )
    b.chamfer_prism(
        lambda bb: bb.sketch_poly(r_pad, closed=True),
        (0, 0, 0), (1, 0, 0), (0, 1, 0), H,
        top_ch=0.0, bot_ch=ch, operation="join", targets=["BaseX"], name_prefix="PadR",
    )
    b.chamfer_prism(
        lambda bb: bb.sketch_rect_2pt((T - ov, 0.0), (Lx - T + ov, mid_w)),
        (0, 0, 0), (1, 0, 0), (0, 1, 0), H,
        top_ch=0.0, bot_ch=ch, operation="join", targets=["BaseX"], name_prefix="Mid",
    )
    for i, sx in enumerate([T / 2.0, Lx - T / 2.0]):
        b.hex_bore(
            (sx, sock_y, H), "-z", P.FRAME["socket_depth"], P.FRAME["socket_f"], 0.0,
            entry_ch=P.FRAME["socket_ch"], exit_ch=None, targets=["BaseX"], name_prefix=f"Sock{i}",
        )
    # Blind pin holes from both outer ends + countersinks
    b.hex_bore((0.0, sock_y, pin_z), "+x", T, P.FRAME["pin_f"], 0.0,
               entry_ch=P.FRAME["pin_ch"], exit_ch=None, targets=["BaseX"], name_prefix="PinL")
    b.hex_bore((Lx, sock_y, pin_z), "-x", T, P.FRAME["pin_f"], 0.0,
               entry_ch=P.FRAME["pin_ch"], exit_ch=None, targets=["BaseX"], name_prefix="PinR")
    b.countersink_cone_cut((0.0, sock_y, pin_z), "+x", P.FRAME["pin_f"], P.FRAME["csk_d"],
                           targets=["BaseX"], name_prefix="CskL")
    b.countersink_cone_cut((Lx, sock_y, pin_z), "-x", P.FRAME["pin_f"], P.FRAME["csk_d"],
                           targets=["BaseX"], name_prefix="CskR")
    for i, (cx, cl) in enumerate(P.base_pocket_cells(T, bay_w)):
        base_pocket_cut(
            b, cx, mid_w / 2.0, cl, P.BASE["slot_w"],
            P.BASE["slot_depth"], P.BASE["slot_roof_ch"], P.BASE["slot_ch"],
            "BaseX", f"Pkt{i}",
        )
    b.appearance(["BaseX"], "#708090")
    b.print_face("BaseX", [T / 2.0, W / 2.0, 0.0])
    return b


def build_mid_cap() -> SCBuilder:
    b = SCBuilder("ds_t3_mid_cap")
    mc = P.MID_CAP
    cs, ct, cc = mc["cap_size"], mc["cap_t"], mc["cap_ch"]
    T = P.FRAME["thick"]
    b.param("cap_size", f"{cs} mm", "Cap plate width", favorite=True)
    b.param("cap_t", f"{ct} mm", "Cap plate thickness", favorite=True)
    b.param("peg_f", f"{mc['peg_f']} mm", "Hex peg across flats")
    b.param("peg_len", f"{mc['peg_len']} mm", "Hex peg length")

    # Build in assembly coords: cap z in [0, cap_t], peg z in [-peg_len, 0]
    b.chamfer_prism(
        lambda bb: bb.sketch_poly(P.chamfered_rect_2d(cs, cs, P.FRAME["post_ch"]), closed=True),
        (0, 0, 0), (1, 0, 0), (0, 1, 0), ct,
        top_ch=cc, bot_ch=0.0, operation="new", body_name="MidCap", name_prefix="Cap",
    )
    # Downward peg: rotate([180,0,90]) maps local (x,y,z) -> (-y, -x, -z)
    # Local x_dir -> (0,-1,0), y_dir -> (-1,0,0), normal -> (0,0,-1)
    # Wait: check cross((0,-1,0), (-1,0,0)) = (0,0,-1). Yes!
    hex_peg_solid(
        b, (0, 0, 0.0), (0, -1, 0), (-1, 0, 0),
        mc["peg_f"], mc["peg_len"], mc["peg_t"], mc["peg_tip_ch"], mc["peg_base_ch"],
        "Peg", "Peg",
    )
    # Cut pin hole through peg before join (or after)
    b.hex_bore((-T / 2.0, 0.0, -P.FRAME["pin_off"]), "+x", T, P.FRAME["pin_f"], 0.0,
               entry_ch=0.0, exit_ch=0.0, targets=["Peg_hx"], name_prefix="Pin")
    b.combine("MidCap", ["Peg_hx"], operation="join", name="JoinPeg")

    # Move to print orientation: translate([cs/2, cs/2, ct]) * rot_x(180)
    M = mat_mul(mat_trans(cs / 2.0, cs / 2.0, ct), mat_rot_x(180.0))
    b.move_rigid(["MidCap"], M, name="ToPrint")
    b.appearance(["MidCap"], "#696969")
    b.print_face("MidCap", [cs / 2.0, cs / 2.0, 0.0])
    return b


# ---------------------------------------------------------------------------
# Group B: ds_frame_outer & ds_frame_mid
# ---------------------------------------------------------------------------
def build_frame(kind: str) -> SCBuilder:
    assert kind in ("mid", "outer")
    F = P.FRAME
    name = f"ds_frame_{kind}"
    body = "FrameMid" if kind == "mid" else "FrameOuter"
    b = SCBuilder(name)
    b.param("panel_w", f"{F['panel_w']} mm", "Frame width", favorite=True)
    b.param("body_h", f"{F['body_h']} mm", "Frame body height (stack pitch)", favorite=True)
    b.param("thick", f"{F['thick']} mm", "Frame thickness", favorite=True)
    b.param("post_w", f"{F['post_w']} mm", "Post width")
    b.param("slot_w", f"{F['slot_w']} mm", "Slot width")
    b.param("slot_l", f"{F['slot_l']} mm", "Slot length")
    b.param("socket_f", f"{F['socket_f']} mm", "Socket across flats")
    b.param("peg_f", f"{F['peg_f']} mm", "Peg across flats")
    b.param("pin_f", f"{F['pin_f']} mm", "Pin hole across flats")

    open_w = F["open_w"]
    bh = F["body_h"]
    T = F["thick"]
    slot_x = F["slot_x"]
    eps = 0.01

    # 1. Posts (extruded along +Y from 0 to body_h using plane x=+X, y=+Z, normal=-Y?
    #    Use explicit x_dir=(1,0,0), y_dir=(0,0,1): cross = (0,-1,0), so direction='negative' -> +Y!)
    r_post = [(open_w / 2.0 + u, v) for u, v in F["post_profile"]]
    l_post = [(-(open_w / 2.0 + u), v) for u, v in F["post_profile"]]
    sk_pr = b.sketch_plane_explicit((0, 0, 0), (1, 0, 0), (0, 0, 1), "PostR")
    b.sketch_poly(r_post, closed=True)
    b.sketch_finish()
    b.extrude(sk_pr, bh, operation="new", direction="negative", body_name=body, name="PostR")

    sk_pl = b.sketch_plane_explicit((0, 0, 0), (1, 0, 0), (0, 0, 1), "PostL")
    b.sketch_poly(l_post, closed=True)
    b.sketch_finish()
    b.extrude(sk_pl, bh, operation="join", direction="negative", targets=[body], name="PostL")

    # 2. Crossbars (upper always; lower only for mid)
    def add_crossbar(y0: float, h: float, tag: str) -> None:
        cy = y0 + h / 2.0
        pw = open_w - 2.0 * F["pocket_rim"]
        ph = h - 2.0 * F["pocket_rim"]
        sk_cb = b.sketch_plane_explicit((0, 0, 0), (1, 0, 0), (0, 1, 0), f"CB_{tag}")
        b.sketch_rect_2pt((-open_w / 2.0 - eps, y0), (open_w / 2.0 + eps, y0 + h))
        b.sketch_finish()
        b.extrude(sk_cb, F["bar_top"], operation="join", direction="positive", targets=[body], name=f"CB_{tag}")

        # Pocket recess from z = bar_top downward
        b.bore(
            (0.0, cy, F["bar_top"]), "-z", F["pocket_depth"],
            lambda bb: bb.sketch_rect_center((0.0, 0.0), pw, ph),
            entry_ch=F["small_ch"], exit_ch=None, targets=[body], name_prefix=f"Pkt_{tag}",
        )

        # Diagonal hatch ribs clipped to pocket
        rib_w = F["rib_pitch"] / 2.0 * math.sin(math.radians(F["rib_angle"]))
        lim = pw / 2.0 - rib_w / 2.0
        k0 = math.ceil((-lim - F["rib_phase"]) / F["rib_pitch"])
        k1 = math.floor((lim - F["rib_phase"]) / F["rib_pitch"])
        rlen = 2.0 * (pw + ph)
        z_floor = F["bar_top"] - F["pocket_depth"] - eps
        rib_h = F["rib_h"] + eps
        for k in range(k0, k1 + 1):
            rx = F["rib_phase"] + k * F["rib_pitch"]
            raw = rot_rect_poly(rx, cy, rlen, rib_w, F["rib_angle"])
            clipped = clip_poly_rect(raw, -pw / 2.0, cy - ph / 2.0, pw / 2.0, cy + ph / 2.0)
            if len(clipped) >= 3:
                b.chamfer_prism(
                    lambda bb, pts=clipped: bb.sketch_poly(pts, closed=True),
                    (0, 0, z_floor), (1, 0, 0), (0, 1, 0), rib_h,
                    top_ch=F["small_ch"], bot_ch=0.0,
                    operation="join", targets=[body], name_prefix=f"Rib_{tag}_{k - k0}",
                )

    add_crossbar(bh - F["bar_h_top"], F["bar_h_top"], "Top")
    if kind == "mid":
        add_crossbar(0.0, F["bar_h_bot"], "Bot")

    # 3. Mid X-brace plate + raised rims + triangular holes
    if kind == "mid":
        oy0, oh = F["open_y0"], F["open_h"]
        ocy = oy0 + oh / 2.0
        sk_bp = b.sketch_plane_explicit((0, 0, 0), (1, 0, 0), (0, 1, 0), "BracePlate")
        b.sketch_rect_2pt((-open_w / 2.0 - eps, oy0 - eps), (open_w / 2.0 + eps, oy0 + oh + eps))
        b.sketch_finish()
        b.extrude(sk_bp, F["brace_top"], operation="join", direction="positive", targets=[body], name="BracePlate")

        tri_holes = P.x_brace_holes(open_w, oh, F["brace_w"])
        # Raised hole rims clipped to opening
        for ti, tri in enumerate(tri_holes):
            tri_world = [(x, y + ocy) for x, y in tri]
            rim_outer = offset_convex_round(tri_world, F["lip_w"], arc_segs=8)
            clipped_rim = clip_poly_rect(rim_outer, -open_w / 2.0, oy0, open_w / 2.0, oy0 + oh)
            b.chamfer_prism(
                lambda bb, pts=clipped_rim: bb.sketch_poly(pts, closed=True),
                (0, 0, F["brace_top"] - eps), (1, 0, 0), (0, 1, 0), F["lip_h"] + eps,
                top_ch=F["lip_ch"], bot_ch=0.0,
                operation="join", targets=[body], name_prefix=f"Rim{ti}",
            )
        # Cut triangular holes through plate + top rim chamfer
        for ti, tri in enumerate(tri_holes):
            tri_world = [(x, y + ocy) for x, y in tri]
            b.bore(
                (0.0, 0.0, 0.0), "+z", F["brace_top"],
                lambda bb, pts=tri_world: bb.sketch_poly(pts, closed=True),
                entry_ch=F["small_ch"], exit_ch=0.0, targets=[body], name_prefix=f"TriCut{ti}",
            )
            b.bore(
                (0.0, 0.0, F["brace_top"] + F["lip_h"]), "-z", F["lip_h"] + 1.0,
                lambda bb, pts=tri_world: bb.sketch_poly(pts, closed=True),
                entry_ch=F["lip_ch"], exit_ch=None, targets=[body], name_prefix=f"RimCut{ti}",
            )

    # 4. Bottom hex pegs (with pin holes cut before or after join)
    #    OpenSCAD: translate([s*slot_x, 0, T/2]) rotate([90,0,0]) hex_peg(...)
    #    rotate([90,0,0]): local (x,y,z) -> (x, -z, y). So x_dir=(1,0,0), y_dir=(0,0,1), normal=(0,-1,0)!
    for side, s in (("L", -1.0), ("R", 1.0)):
        px = s * slot_x
        hex_peg_solid(
            b, (px, 0.0, T / 2.0), (1, 0, 0), (0, 0, 1),
            F["peg_f"], F["peg_len"], F["peg_t"], F["peg_tip_ch"], F["peg_base_ch"],
            f"Peg{side}", f"Peg{side}",
        )
        # Pin hole along +Z through peg
        b.hex_bore((px, -F["pin_off"], 0.0), "+z", T, F["pin_f"], 90.0,
                   entry_ch=0.0, exit_ch=0.0, targets=[f"Peg{side}_hx"], name_prefix=f"PegPin{side}")
        b.combine(body, [f"Peg{side}_hx"], operation="join", name=f"JoinPeg{side}")

    # 5. Post cuts (slots, screw holes + csk, mid/top pin holes + csk, top hex sockets)
    for side, s in (("L", -1.0), ("R", 1.0)):
        px = s * slot_x
        for yi, y in enumerate(F["slot_ys"]):
            # Slot
            b.bore(
                (px, y, 0.0), "+z", T,
                lambda bb: bb.sketch_poly(P.chamfered_rect_2d(F["slot_w"], F["slot_l"], F["slot_cc"]), closed=True),
                entry_ch=F["slot_ch"], exit_ch=F["slot_ch"],
                targets=[body], name_prefix=f"Slot{side}{yi}",
            )
            # Screw hole along s*+x from inner face
            in_x = s * (open_w / 2.0)
            out_x = s * (F["panel_w"] / 2.0)
            dir_in_to_out = "+x" if s > 0 else "-x"
            dir_out_to_in = "-x" if s > 0 else "+x"
            b.hex_bore(
                (in_x, y, T / 2.0), dir_in_to_out, F["post_w"], F["screw_f"], 0.0,
                entry_ch=0.0, exit_ch=0.0, targets=[body], name_prefix=f"Scr{side}{yi}",
            )
            b.countersink_cone_cut(
                (out_x, y, T / 2.0), dir_out_to_in, F["screw_f"], F["csk_d"],
                targets=[body], name_prefix=f"ScrCsk{side}{yi}",
            )
        # Pin holes (between slots + top)
        for pi, y in enumerate(F["pin_ys"] + [bh - F["pin_off"]]):
            b.hex_bore(
                (px, y, 0.0), "+z", T, F["pin_f"], 0.0,
                entry_ch=F["pin_ch"], exit_ch=F["pin_ch"], targets=[body], name_prefix=f"Pin{side}{pi}",
            )
            b.countersink_cone_cut(
                (px, y, 0.0), "+z", F["pin_f"], F["csk_d"],
                targets=[body], name_prefix=f"PinCsk{side}{pi}",
            )
        # Top hex socket (dir='-y')
        b.hex_bore(
            (px, bh, T / 2.0), "-y", F["socket_depth"], F["socket_f"], 90.0,
            entry_ch=F["socket_ch"], exit_ch=None, targets=[body], name_prefix=f"Sock{side}",
        )

    color = "#4682B4" if kind == "mid" else "#B0C4DE"
    b.appearance([body], color)
    b.print_face(body, [open_w / 2.0 + F["post_w"] / 2.0, bh / 2.0, 0.0])
    return b


# ---------------------------------------------------------------------------
# Group C: ds_board, ds_bracket_*, ds_mid_*, ds_tie_beam, ds_brace_v2
# ---------------------------------------------------------------------------
def build_board() -> SCBuilder:
    bd = P.BOARD
    b = SCBuilder("ds_board")
    L, D, H = bd["board_l"], bd["board_d"], bd["board_t"]
    bw, c1, c2, f, dz = bd["beam_w"], bd["beam_ch"], bd["beam_in_ch"], bd["deck_fil"], bd["deck_z"]
    b.param("board_l", f"{L} mm", "Board length (bay_w - 2*end_gap)", favorite=True)
    b.param("board_d", f"{D} mm", "Board depth (= frame panel_w)", favorite=True)
    b.param("board_t", f"{H} mm", "Board total height", favorite=True)
    b.param("deck_t", f"{bd['deck_t']} mm", "Deck thickness")
    b.param("beam_w", f"{bw} mm", "End beam thickness")

    # Body profile in (Y, Z) extruded along +X: x_dir=(0,1,0), y_dir=(0,0,1), normal=(1,0,0)
    prof = [
        (0, c1), (0, H - c1), (c1, H), (D - c1, H), (D, H - c1), (D, c1), (D - c1, 0),
        (D - bw + c2, 0), (D - bw, c2), (D - bw, dz - f), (D - bw - f, dz),
        (bw + f, dz), (bw, dz - f), (bw, c2), (bw - c2, 0), (c1, 0),
    ]
    sk = b.sketch_plane_explicit((0, 0, 0), (0, 1, 0), (0, 0, 1), "BoardProfile")
    b.sketch_poly(prof, closed=True)
    b.sketch_finish()
    b.extrude(sk, L, operation="new", body_name="Board", name="BoardBody")

    # 4 trapezoidal ribs along Y between the end beams
    rwt, rwb, rh = bd["rib_w_top"], bd["rib_w_bot"], bd["rib_h"]
    eps = 0.01
    for i, rx in enumerate(bd["rib_xs"]):
        rib_prof = [
            (rx - rwt / 2.0, dz + eps),
            (rx + rwt / 2.0, dz + eps),
            (rx + rwb / 2.0, dz - rh),
            (rx - rwb / 2.0, dz - rh),
        ]
        sk_r = b.sketch_plane_explicit((0, bw - eps, 0), (1, 0, 0), (0, 0, 1), f"Rib{i}")
        b.sketch_poly(rib_prof, closed=True)
        b.sketch_finish()
        b.extrude(
            sk_r, D - 2.0 * bw + 2.0 * eps, operation="join", direction="negative",
            targets=["Board"], name=f"Rib{i}",
        )

    # Seam bolt holes (symmetric on both end beams: seam and outer)
    for i, bx in enumerate(bd["bolt_xs"]):
        # Seam beam (y = D - bw -> +y to D)
        b.circle_bore((bx, D - bw, bd["bolt_z"]), "+y", bw, bd["bolt_d"], exit_ch=0.0,
                      targets=["Board"], name_prefix=f"BoltS{i}")
        if i == 0:
            b.countersink_cone_cut((bx, D - bw, bd["bolt_z"]), "+y", bd["bolt_d"], bd["bolt_csk_d"],
                                   targets=["Board"], name_prefix=f"BoltSCsk{i}")
        else:
            b.hex_bore((bx, D - bw, bd["bolt_z"]), "+y", bd["nut_depth"], bd["nut_f"], 0.0,
                       targets=["Board"], name_prefix=f"BoltSNut{i}")
        # Outer beam (y = bw -> -y to 0)
        b.circle_bore((bx, bw, bd["bolt_z"]), "-y", bw, bd["bolt_d"], exit_ch=0.0,
                      targets=["Board"], name_prefix=f"BoltO{i}")
        if i == 0:
            b.hex_bore((bx, bw, bd["bolt_z"]), "-y", bd["nut_depth"], bd["nut_f"], 0.0,
                       targets=["Board"], name_prefix=f"BoltONut{i}")
        else:
            b.countersink_cone_cut((bx, bw, bd["bolt_z"]), "-y", bd["bolt_d"], bd["bolt_csk_d"],
                                   targets=["Board"], name_prefix=f"BoltOCsk{i}")

    # 8 transverse hex holes through ribs along +X
    for yi, hy in enumerate(bd["rib_hole_ys"]):
        b.hex_bore((0.0, hy, H - bd["rib_hole_drop"]), "+x", L, bd["rib_hole_f"], 90.0,
                   entry_ch=0.0, exit_ch=0.0, targets=["Board"], name_prefix=f"RibH{yi}")

    # 2x2 end beam hex screw holes + outer countersinks
    for m in (0, 1):
        my = m * D
        dir_in = "+y" if m == 0 else "-y"
        for xi, sx in enumerate((bd["screw_x"], L - bd["screw_x"])):
            b.hex_bore((sx, my, bd["screw_z"]), dir_in, bw, bd["screw_f"], 90.0 + bd["screw_ang"],
                       entry_ch=0.0, exit_ch=0.0, targets=["Board"], name_prefix=f"EndS_{m}_{xi}")
            b.countersink_cone_cut((sx, my, bd["screw_z"]), dir_in, bd["screw_f"], bd["csk_d"],
                                   targets=["Board"], name_prefix=f"EndSCsk_{m}_{xi}")

    # Move to print orientation: translate([0, D, H]) * rot_x(180)
    M = mat_mul(mat_trans(0.0, D, H), mat_rot_x(180.0))
    b.move_rigid(["Board"], M, name="ToPrint")
    b.appearance(["Board"], "#F5DEB3")
    b.print_face("Board", [L / 2.0, D / 2.0, 0.0])
    return b


def build_bracket(part_name: str, full: bool, screw: bool, hand: int) -> SCBuilder:
    bk = P.BRACKET
    T = P.FRAME["thick"]
    pw = bk["plate_w"]
    py0, py1, sy0 = bk["plate_y0"], bk["plate_y1"], bk["seat_y0"]
    peg_y0, peg_y1 = bk["peg_y0"], bk["peg_y1"]
    peg_z0, peg_z1 = bk["peg_z0"], bk["peg_z1"]
    peg_len = T if full else (T - bk["mid_short"])
    z_low = bk["z_low"]
    ptop = bk["plate_top"]
    eps = 0.01

    b = SCBuilder(part_name)
    body = "Bracket"
    b.param("plate_w", f"{pw} mm", "Plate protrusion (X)", favorite=True)
    b.param("peg_len", f"{peg_len} mm", "Peg length (X)")
    b.param("slope_ch", f"{bk['slope_ch']} mm", "Bottom slope chamfer")
    b.param("nut_f", f"{bk['nut_f']} mm", "M5 nut pocket across flats")

    # 1. Peg (assembly coords, hand=+1)
    #    OpenSCAD: translate([eps, (peg_y0+peg_y1)/2, (peg_z0+peg_z1)/2]) rotate([0,-90,0]) linear_extrude(len+eps) rotate(90) chamfered_rect([peg_y1-peg_y0, peg_z1-peg_z0], peg_cc)
    #    Cross-section in (Y, Z) centered at ((peg_y0+peg_y1)/2, (peg_z0+peg_z1)/2), extruded from x=eps to x=-peg_len
    peg_prof_yz = [
        ((peg_y0 + peg_y1) / 2.0 + u, (peg_z0 + peg_z1) / 2.0 + v)
        for u, v in P.chamfered_rect_2d(peg_y1 - peg_y0, peg_z1 - peg_z0, bk["peg_cc"])
    ]
    sk_peg = b.sketch_plane_explicit((eps, 0, 0), (0, 1, 0), (0, 0, 1), "PegProf")
    b.sketch_poly(peg_prof_yz, closed=True)
    b.sketch_finish()
    b.extrude(sk_peg, peg_len + eps, operation="new", direction="negative", body_name="Peg", name="PegBody")

    if not full:
        inner = hand > 0
        ya = bk["slot_y"] + bk["mid_gap"] / 2.0 if inner else peg_y0 - 1.0
        yb = peg_y1 + 1.0 if inner else bk["slot_y"] - bk["mid_gap"] / 2.0
        sk_hc = b.sketch_plane_explicit((-T - 1.0, 0, 0), (0, 1, 0), (0, 0, 1), "HalfClip")
        b.sketch_rect_2pt((ya, z_low), (yb, peg_z1 + 1.0))
        b.sketch_finish()
        b.extrude(sk_hc, T + 2.0, operation="new", direction="positive", body_name="HalfClip", name="HalfClip")
        b.combine("Peg", ["HalfClip"], operation="intersect", name="ClipPeg")

    # Side frame screw hole through peg
    b.hex_bore(
        (-T / 2.0, peg_y0, bk["slot_z"]), "+y", peg_y1 - peg_y0, P.FRAME["screw_f"], 90.0,
        entry_ch=0.0, exit_ch=0.0, targets=["Peg"], name_prefix="PegScr",
    )

    # 2. Plate + Seat = intersection of 3 solids:
    #    (a) XZ chamfer_prism(plate_y1 - seat_y0, slope_ch, slope_ch) from y=plate_y1 along -Y
    slope_rad = math.radians(bk["slope_ang"])
    xz_poly = [
        (-2.0, peg_z0),
        (bk["slope_x0"], peg_z0),
        (pw + 2.0, bk["slope_z1"] + 2.0 * math.tan(slope_rad)),
        (pw + 2.0, 2.0),
        (-2.0, 2.0),
    ]
    # plane x_dir=(1,0,0), y_dir=(0,0,1), normal=(0,-1,0) -> +normal goes from plate_y1 to seat_y0!
    b.chamfer_prism(
        lambda bb: bb.sketch_poly(xz_poly, closed=True),
        (0, py1, 0), (1, 0, 0), (0, 0, 1), py1 - sy0,
        top_ch=bk["slope_ch"], bot_ch=bk["slope_ch"],
        operation="new", body_name="SlopeXZ", name_prefix="Slope",
    )
    #    (b) YZ plate profile extruded from x=0 to pw (peg already overlaps +eps into x>0)
    sk_yz = b.sketch_plane_explicit((0, 0, 0), (0, 1, 0), (0, 0, 1), "PlateYZ")
    b.sketch_poly(bk["plate_profile"], closed=True)
    b.sketch_finish()
    b.extrude(sk_yz, pw, operation="new", direction="positive", body_name="StepYZ", name="StepYZ")
    #    (c) XY outer-end chamfered box from z=z_low to 1.0
    ec = bk["edge_ch"]
    xy_poly = [(0, sy0), (pw - ec, sy0), (pw, sy0 + ec), (pw, py1 - ec), (pw - ec, py1), (0, py1)]
    sk_xy = b.sketch_plane_explicit((0, 0, z_low), (1, 0, 0), (0, 1, 0), "EndXY")
    b.sketch_poly(xy_poly, closed=True)
    b.sketch_finish()
    b.extrude(sk_xy, 1.0 - z_low, operation="new", direction="positive", body_name="EndXY", name="EndXY")

    # Intersect pairwise so SolidCraft computes (SlopeXZ ∩ StepYZ) ∩ EndXY
    b.combine("SlopeXZ", ["StepYZ"], operation="intersect", name="PlateInt1")
    b.combine("SlopeXZ", ["EndXY"], operation="intersect", name="PlateInt2")
    if screw:
        b.hex_bore(
            (bk["screw_x"], py0, bk["screw_z"]), "+y", py1 - py0, P.BOARD["screw_f"], 90.0 + bk["screw_ang"],
            entry_ch=0.0, exit_ch=0.0, targets=["SlopeXZ"], name_prefix="PlateScr",
        )
        b.hex_bore(
            (bk["screw_x"], py1, bk["screw_z"]), "-y", bk["nut_depth"], bk["nut_f"], 0.0,
            entry_ch=0.0, exit_ch=None, targets=["SlopeXZ"], name_prefix="PlateNut",
        )

    b.combine("Peg", ["SlopeXZ"], operation="join", name="JoinPlate")

    # Hand mirror (if hand == -1, mirror across XZ plane y=0)
    if hand < 0:
        b.mirror_body("Peg", plane="XZ", combine=False, body_name="BracketMir", name="MirrorHand")
        b.cmd("solid.remove", bodies=["Peg"], name="DropPreMir")
        final_body = "BracketMir"
        M = mat_mul(mat_trans(peg_len, ptop, py1), mat_rot_x(90.0))
    else:
        final_body = "Peg"
        M = mat_mul(mat_trans(peg_len, -peg_z0, py1), mat_rot_x(-90.0))

    b.move_rigid([final_body], M, name="ToPrint")
    b.appearance([final_body], "#FF7F50" if full else "#FFA500")
    # Print face is on z=0
    b.print_face(final_body, [peg_len + pw / 2.0, (ptop - peg_z0) / 2.0, 0.0])
    return b


def build_tie_beam() -> SCBuilder:
    tb = P.TIE_BEAM
    L, D, H = tb["board_l"], tb["beam_d"], tb["board_t"]
    bw, c1, c2, fc, f, dz = tb["beam_w"], tb["beam_ch"], tb["beam_in_ch"], tb["flange_ch"], tb["deck_fil"], tb["deck_z"]
    b = SCBuilder("ds_tie_beam")
    b.param("board_l", f"{L} mm", "Beam length", favorite=True)
    b.param("beam_d", f"{D} mm", "Flange depth", favorite=True)
    b.param("board_t", f"{H} mm", "Beam height", favorite=True)

    prof = [
        (0, c1), (0, H - c1), (c1, H), (D - fc, H), (D, H - fc), (D, dz + fc),
        (D - fc, dz), (bw + f, dz), (bw, dz - f), (bw, c2), (bw - c2, 0), (c1, 0),
    ]
    sk = b.sketch_plane_explicit((0, 0, 0), (0, 1, 0), (0, 0, 1), "TBProfile")
    b.sketch_poly(prof, closed=True)
    b.sketch_finish()
    b.extrude(sk, L, operation="new", body_name="TieBeam", name="TBBody")

    for xi, sx in enumerate((tb["screw_x"], L - tb["screw_x"])):
        b.circle_bore((sx, 0.0, tb["screw_z"]), "+y", bw, tb["bolt_d"], exit_ch=0.0,
                      targets=["TieBeam"], name_prefix=f"Hole{xi}")
        b.countersink_cone_cut((sx, 0.0, tb["screw_z"]), "+y", tb["bolt_d"], tb["csk_d"],
                               targets=["TieBeam"], name_prefix=f"Csk{xi}")

    M = mat_mul(mat_trans(0.0, D, H), mat_rot_x(180.0))
    b.move_rigid(["TieBeam"], M, name="ToPrint")
    b.appearance(["TieBeam"], "#F5DEB3")
    b.print_face("TieBeam", [L / 2.0, D / 2.0, 0.0])
    return b


def build_brace_v2() -> SCBuilder:
    bc = P.BRACE_V2
    bay_w = bc["bay_w"]
    Y0, Y1, bt = bc["Y0"], bc["Y1"], bc["brace_t"]
    sg = bc["side_gap"]
    bw, bch, ech = bc["bar_w"], bc["bar_ch"], bc["ear_ch"]
    zt, zb = bc["z_top_c"], bc["z_bot_c"]
    z_top, z_bot, seat_top, dz = bc["z_top"], bc["z_bot"], bc["seat_top"], bc["dz"]
    ear_w = bc["ear_w"]
    bar_len = bc["bar_len"]

    b = SCBuilder("ds_brace_v2")
    body = "BraceV2"
    b.param("bay_w", f"{bay_w} mm", "Clear bay width", favorite=True)
    b.param("brace_t", f"{bt} mm", "Brace thickness (Y)", favorite=True)
    b.param("bar_w", f"{bw} mm", "Diagonal bar width", favorite=True)
    b.param("pocket_depth", f"{bc['pocket_depth']} mm", "Front lightening pocket depth")

    # Helper: XZ chamfered plate extruded from Y1 along -Y (x_dir=+X, y_dir=+Z, normal=-Y)
    def xz_plate(pts: list[tuple[float, float]], bname: str, prefix: str) -> None:
        b.chamfer_prism(
            lambda bb: bb.sketch_poly(pts, closed=True),
            (0, Y1, 0), (1, 0, 0), (0, 0, 1), bt,
            top_ch=bch, bot_ch=bch,
            operation="new", body_name=bname, name_prefix=prefix,
        )

    outer_xz = [(sg, z_bot), (bay_w - sg, z_bot), (bay_w - sg, seat_top), (sg, seat_top)]

    # 1. Diagonal bars: chamfered_rect([bar_w, bt], bch) swept along each diagonal, intersected with outer_xz
    for bi, (za, zbb) in enumerate(((zt, zb), (zb, zt))):
        ang = math.atan2(zbb - za, bay_w)
        ca, sa = math.cos(ang), math.sin(ang)
        # bar axis = (ca, 0, sa), section axes: u = (-sa, 0, ca), v = (0, 1, 0)
        # Note cross(u, v) = (-ca, 0, -sa) -> symmetric extrude centered at mid
        mid = (bay_w / 2.0, (Y0 + Y1) / 2.0, (za + zbb) / 2.0)
        bname = f"Bar{bi}"
        sk_b = b.sketch_plane_explicit(mid, (-sa, 0.0, ca), (0.0, 1.0, 0.0), f"Bar{bi}")
        b.sketch_poly(P.chamfered_rect_2d(bw, bt, bch), closed=True)
        b.sketch_finish()
        b.extrude(sk_b, bar_len + 4.0 * bw, operation="new", direction="symmetric", body_name=bname, name=f"Bar{bi}")
        clip_name = f"BarClip{bi}"
        xz_plate(outer_xz, clip_name, f"BC{bi}")
        b.combine(bname, [clip_name], operation="intersect", name=f"IntBar{bi}")

    # 2. Four chamfered ears (upper L/R, lower L/R)
    u_ear_l = [(sg, seat_top - 4.0), (ear_w, seat_top - 4.0), (ear_w, z_top), (sg + ech, z_top), (sg, z_top - ech)]
    u_ear_r = [(bay_w - x, z) for x, z in reversed(u_ear_l)]
    l_ear_l = [(sg, z_bot), (ear_w, seat_top + dz), (ear_w, z_top + dz), (sg + ech, z_top + dz), (sg, z_top + dz - ech)]
    l_ear_r = [(bay_w - x, z) for x, z in reversed(l_ear_l)]

    xz_plate(u_ear_l, "EarUL", "EarUL")
    xz_plate(u_ear_r, "EarUR", "EarUR")
    xz_plate(l_ear_l, "EarLL", "EarLL")
    xz_plate(l_ear_r, "EarLR", "EarLR")

    # Join all bars + ears into BraceV2
    b.combine("Bar0", ["Bar1", "EarUL", "EarUR", "EarLL", "EarLR"], operation="join", name="UnionBrace")
    # Rename via body? Use Bar0 as main body name:
    body = "Bar0"

    # 3. Front (y = Y0) lightening pocket: exact 2D union of bar strips offset inward by pocket_rim
    #    The two diagonal strips inside [x_pocket_zone0, bay_w - x_pocket_zone0] x [z_bot, seat_top]
    #    After offset(delta = -pocket_rim), the pocket width is (bw - 2*pocket_rim) = 22.0 mm.
    pw_in = bw - 2.0 * bc["pocket_rim"]
    xp0 = bc["x_pocket_end"]
    xp1 = bay_w - xp0
    z_p0 = z_bot + bc["pocket_rim"]
    z_p1 = seat_top - bc["pocket_rim"]
    p_depth = bc["pocket_depth"]
    p_ch = bc["pocket_ch"]
    for bi, (za, zbb) in enumerate(((zt, zb), (zb, zt))):
        raw = rot_rect_poly(bay_w / 2.0, (za + zbb) / 2.0, bar_len + 4.0 * bw, pw_in, math.degrees(math.atan2(zbb - za, bay_w)))
        clipped = clip_poly_rect(raw, xp0, z_p0, xp1, z_p1)
        # Cut from y = Y0 - 1 inward to Y0 + p_depth
        b.bore(
            (0.0, Y0, 0.0), "+y", p_depth,
            lambda bb, pts=[(x, -z) for x, z in clipped]: bb.sketch_poly(pts, closed=True),
            entry_ch=p_ch, exit_ch=None, targets=[body], name_prefix=f"Pkt{bi}",
        )

    # 4. Lightening circular through-holes along each diagonal bar
    h_idx = 0
    for za, zbb in ((zt, zb), (zb, zt)):
        ang = math.atan2(zbb - za, bay_w)
        ca, sa = math.cos(ang), math.sin(ang)
        for sgn in (-1.0, 1.0):
            for s in bc["hole_ss"]:
                hx = bay_w / 2.0 + sgn * s * ca
                hz = (za + zbb) / 2.0 + sgn * s * sa
                b.circle_bore((hx, Y0, hz), "+y", bt, bc["hole_d"], exit_ch=0.0,
                              targets=[body], name_prefix=f"LH{h_idx}")
                h_idx += 1

    # 5. Four corner M5 through-holes + back (y = Y1) hex nut slots
    c_idx = 0
    for sx in (bc["screw_x"], bay_w - bc["screw_x"]):
        for sz in (bc["screw_z_top"], bc["screw_z_bot"]):
            b.circle_bore((sx, Y1, sz), "-y", bt, bc["bolt_d"], exit_ch=0.0,
                          targets=[body], name_prefix=f"MntH{c_idx}")
            b.hex_bore((sx, Y1, sz), "-y", bc["nut_depth"], bc["nut_f"], 0.0,
                       entry_ch=0.0, exit_ch=None, targets=[body], name_prefix=f"MntN{c_idx}")
            c_idx += 1

    # Move to print orientation: translate([-sg, -z_bot, Y1]) * rot_x(-90)
    M = mat_mul(mat_trans(-sg, -z_bot, Y1), mat_rot_x(-90.0))
    b.move_rigid([body], M, name="ToPrint")
    b.appearance([body], "#FF7F50")
    b.print_face(body, [(bay_w - 2.0 * sg) / 2.0, (z_top - z_bot) / 2.0, 0.0])
    return b


# ---------------------------------------------------------------------------
# Group D: ds_t3_beam_end_l/r, ds_t3_beam_mid, ds_t3_top_tile
# ---------------------------------------------------------------------------
def build_t3_beam_end(is_right: bool) -> SCBuilder:
    tb = P.T3_BEAM
    T = P.FRAME["thick"]
    bw = tb["bw"]
    end_l = tb["end_l"]
    end_full_l = tb["end_full_l"]
    lap_l = tb["lap_l"]
    lap_end_t = tb["lap_end_t"]
    z_top, z_bot, cb_z_bot = tb["z_b_top"], tb["z_b_bot"], tb["cb_z_bot"]
    bch, wch, wr = tb["beam_ch"], tb["win_ch"], tb["win_r"]
    ct = tb["chord_t"]
    eps = 0.01

    name = "ds_t3_beam_end_r" if is_right else "ds_t3_beam_end_l"
    b = SCBuilder(name)
    body = "BeamEnd"
    b.param("bw", f"{bw} mm", "Beam thickness (Y)", favorite=True)
    b.param("beam_mid_h", f"{tb['beam_mid_h']} mm", "Mid-span beam height", favorite=True)
    b.param("end_l", f"{end_l} mm", "End segment reach inside span", favorite=True)
    b.param("lap_l", f"{lap_l} mm", "Half-lap joint length")

    # 1. Haunch solid: XZ polygon extruded from y=bw along -Y
    #    x_dir=(1,0,0), y_dir=(0,0,1) -> normal=(0,-1,0), so positive extrude goes from y=bw to y=0!
    main_2d = [(0.0, cb_z_bot), (end_full_l, z_bot), (end_full_l, z_top), (0.0, z_top)]
    sk_m = b.sketch_plane_explicit((0, bw, 0), (1, 0, 0), (0, 0, 1), "Haunch")
    b.sketch_poly(main_2d, closed=True)
    b.sketch_finish()
    b.extrude(sk_m, bw, operation="new", direction="positive", body_name=body, name="Haunch")

    # Top and bottom slanted outer-edge chamfers (bch = 1.5)
    # Build cutting triangles along X in (Y, Z) plane
    if bch > 0:
        for yi, (cy, sgn) in enumerate(((0.0, 1.0), (bw, -1.0))):
            tri_top = [
                (cy - sgn, z_top + 1.0),
                (cy - sgn, z_top - bch - 1.0),
                (cy + sgn * (bch + 1.0), z_top + 1.0),
            ]
            sk_ct = b.sketch_plane_explicit((-1.0, 0, 0), (0, 1, 0), (0, 0, 1), f"TopCh{yi}")
            b.sketch_poly(tri_top, closed=True)
            b.sketch_finish()
            b.extrude(sk_ct, end_full_l + 2.0, operation="cut", direction="positive", targets=[body], name=f"TopCh{yi}")

            k = (z_bot - cb_z_bot) / end_full_l
            # Slanted bottom cut: follow slope vector (1, 0, k)
            # Plane normal = (1, 0, k) / sqrt(1+k^2); let's use simple plane perpendicular to slope!
            # Exact way: shear matrix in OpenSCAD keeps Y constant and shifts Z by k*x -> same Z vertical depth bch!
            # So in (X, Z) at y=cy, the chamfer face is a planar wedge between:
            #   y=cy: z = cb_z_bot + k*x + bch
            #   y=cy + sgn*bch: z = cb_z_bot + k*x
            # Build using 3D-oriented sketch plane perpendicular to (1, 0, k):
            # Or even cleaner: extrude a vertical-Z trapezoid in X? No: create explicit plane whose x_dir=(1,0,k)/norm,
            #   y_dir=(0,1,0), so normal = (-k,0,1)/norm (exact bottom face normal!).
            #   Wait: better yet, place sketch plane at x=-1, y=0, z=cb_z_bot-k with x_dir=(0,1,0), y_dir=(-k,0,1)/norm ->
            #   extrude along (1,0,k) length (end_full_l+2)*sqrt(1+k^2)!
            #   Wait: verify bch along Z: in OpenSCAD multmatrix([[1,0,0,0],[0,1,0,0],[k,0,1,0]]) maps (x, y, z) -> (x, y, z + k*x).
            #   At x=0: z = cb_z_bot + bch at y=cy, and z = cb_z_bot at y = cy + sgn*bch!
            #   So at fixed x, the cross-section in (y, z) is the sheared triangle shifted up by k*x.
            #   The exact 3D extrusion direction is (1, 0, k)!
            #   Compute cross-section on x=0 plane: normal of (1,0,k) is u = (0,1,0), v = (-k,0,1)/hypot(1,k).
            #   Project point (0, y, z) onto (u, v): u = y, v = z / hypot(1,k)!
            inv_h = 1.0 / math.hypot(1.0, k)
            tri_bot_uv = [
                (cy - sgn, (cb_z_bot - 1.0) * inv_h),
                (cy - sgn, (cb_z_bot + bch + 1.0) * inv_h),
                (cy + sgn * (bch + 1.0), (cb_z_bot - 1.0) * inv_h),
            ]
            # At x = -1, shifted Z = cb_z_bot - k
            sk_cb = b.sketch_plane_explicit((-1.0, 0.0, -k), (0, 1, 0), (-k * inv_h, 0.0, inv_h), f"BotCh{yi}")
            b.sketch_poly(tri_bot_uv, closed=True)
            b.sketch_finish()
            # Note: cross((0,1,0), (-k,0,1)) = (1, 0, k)! Positive extrude goes along (1, 0, k)!
            b.extrude(
                sk_cb, (end_full_l + 2.0) * math.hypot(1.0, k),
                operation="cut", direction="positive", targets=[body], name=f"BotCh{yi}",
            )

    # 2. Back half-thickness lap plate (x in [end_full_l - eps, end_l], y in [bw - lap_end_t, bw])
    lap_2d = [
        (bw - lap_end_t, z_bot),
        (bw - bch, z_bot),
        (bw, z_bot + bch),
        (bw, z_top - bch),
        (bw - bch, z_top),
        (bw - lap_end_t, z_top),
    ]
    sk_lp = b.sketch_plane_explicit((end_full_l - eps, 0, 0), (0, 1, 0), (0, 0, 1), "LapPlate")
    b.sketch_poly(lap_2d, closed=True)
    b.sketch_finish()
    b.extrude(sk_lp, lap_l + eps, operation="join", direction="positive", targets=[body], name="LapPlate")

    # 3. Two full pegs (x in [-T, eps], centered at y = bw - cb_t/2, z in cb_slot_zs)
    for pi, sz in enumerate(tb["cb_slot_zs"]):
        peg_yz = [
            (bw - tb["cb_t"] / 2.0 + u, sz + v)
            for u, v in P.chamfered_rect_2d(tb["cb_t"], tb["cb_peg_h"], tb["cb_peg_cc"])
        ]
        sk_p = b.sketch_plane_explicit((eps, 0, 0), (0, 1, 0), (0, 0, 1), f"Peg{pi}")
        b.sketch_poly(peg_yz, closed=True)
        b.sketch_finish()
        b.extrude(sk_p, T + eps, operation="join", direction="negative", targets=[body], name=f"Peg{pi}")

    # 4. Rounded truss windows with double-sided win_ch=1.0 chamfers
    win_top = round_convex_poly(
        [(14.0, z_bot + ct), (end_full_l - 14.0, z_bot + ct), (end_full_l - 14.0, z_top - ct), (14.0, z_top - ct)],
        wr, arc_segs=8,
    )
    win_bot = round_convex_poly(
        [(14.0, cb_z_bot + 15.64), (end_full_l - 23.0, z_bot), (14.0, z_bot)],
        wr, arc_segs=8,
    )
    for wi, wpoly in enumerate((win_top, win_bot)):
        b.bore(
            (0.0, bw, 0.0), "-y", bw,
            lambda bb, pts=wpoly: bb.sketch_poly(pts, closed=True),
            entry_ch=wch, exit_ch=wch, targets=[body], name_prefix=f"Win{wi}",
        )

    # 5. Side frame hex screw holes through pegs
    for pi, sz in enumerate(tb["cb_slot_zs"]):
        b.hex_bore((-T / 2.0, bw - tb["cb_t"], sz), "+y", tb["cb_t"], P.FRAME["screw_f"], 90.0,
                   entry_ch=0.0, exit_ch=0.0, targets=[body], name_prefix=f"PegScr{pi}")

    # 6. Top chord vertical M5 hole + bottom hex nut slot
    hx = tb["beam_top_hole_end_x"]
    b.circle_bore((hx, bw / 2.0, z_top - ct), "+z", ct, tb["m5_d"], exit_ch=0.0,
                  targets=[body], name_prefix="TopM5")
    b.hex_bore((hx, bw / 2.0, z_top - ct), "+z", tb["nut_depth"], tb["nut_f"], 0.0,
               entry_ch=0.0, exit_ch=None, targets=[body], name_prefix="TopNut")

    # 7. 2x2 half-lap M5 holes + y=bw outer hex nut slots
    li = 0
    for lx in tb["lap_xs"]:
        for lz in tb["lap_zs"]:
            b.circle_bore((lx, bw - lap_end_t, lz), "+y", lap_end_t, tb["m5_d"], exit_ch=0.0,
                          targets=[body], name_prefix=f"LapM5_{li}")
            b.hex_bore((lx, bw, lz), "-y", tb["nut_depth"], tb["nut_f"], 0.0,
                       entry_ch=0.0, exit_ch=None, targets=[body], name_prefix=f"LapNut_{li}")
            li += 1

    # Mirror for beam_end_r
    if is_right:
        b.mirror_body(body, plane="YZ", combine=False, body_name="BeamEndR", name="MirrorR")
        b.cmd("solid.remove", bodies=[body], name="DropL")
        body = "BeamEndR"
        # After mirror across YZ: x in [-end_l, T]; shift to match OpenSCAD print:
        # OpenSCAD: translate([T, -cb_z_bot, bw]) * rotate([-90,0,0]) * mirror([1,0,0])
        # -> after mirror x in [-end_l, T], translate([T, ...]) puts max x at 2*T!
        # We normalize min to [0, 0, 0]: shift x by +end_l!
        M = mat_mul(mat_trans(end_l, -cb_z_bot, bw), mat_rot_x(-90.0))
    else:
        M = mat_mul(mat_trans(T, -cb_z_bot, bw), mat_rot_x(-90.0))

    b.move_rigid([body], M, name="ToPrint")
    b.appearance([body], "#FF7F50")
    b.print_face(body, [T + end_full_l / 2.0, (z_top - cb_z_bot) / 2.0, 0.0])
    return b


def build_t3_beam_mid() -> SCBuilder:
    tb = P.T3_BEAM
    bw = tb["bw"]
    mh = tb["beam_mid_h"]
    ct = tb["chord_t"]
    bch, wch, wr = tb["beam_ch"], tb["win_ch"], tb["win_r"]
    z_top, z_bot = tb["z_b_top"], tb["z_b_bot"]
    mid_x0, mid_x1 = tb["mid_x0"], tb["mid_x1"]
    mb0, mb1 = tb["mid_body_x0"], tb["mid_body_x1"]
    mid_cx = tb["mid_cx"]
    lmt = tb["lap_mid_t"]
    eps = 0.01

    b = SCBuilder("ds_t3_beam_mid")
    body = "BeamMid"
    b.param("mid_total_l", f"{tb['mid_total_l']} mm", "Total mid-segment length", favorite=True)
    b.param("beam_mid_h", f"{mh} mm", "Mid-span beam height", favorite=True)
    b.param("bw", f"{bw} mm", "Beam thickness (Y)", favorite=True)

    # 1. Full mid section (4 long edges chamfered)
    mid_yz = [
        (bw / 2.0 + u, (z_bot + z_top) / 2.0 + v)
        for u, v in P.chamfered_rect_2d(bw, mh, bch)
    ]
    sk_m = b.sketch_plane_explicit((mb0, 0, 0), (0, 1, 0), (0, 0, 1), "MidBody")
    b.sketch_poly(mid_yz, closed=True)
    b.sketch_finish()
    b.extrude(sk_m, mb1 - mb0, operation="new", body_name=body, name="MidBody")

    # 2. Left/right front half-thickness lap tongues
    tongue_2d = [(bch, z_bot), (lmt, z_bot), (lmt, z_top), (bch, z_top), (0.0, z_top - bch), (0.0, z_bot + bch)]
    sk_tl = b.sketch_plane_explicit((mid_x0, 0, 0), (0, 1, 0), (0, 0, 1), "TongueL")
    b.sketch_poly(tongue_2d, closed=True)
    b.sketch_finish()
    b.extrude(sk_tl, mb0 - mid_x0 + eps, operation="join", direction="positive", targets=[body], name="TongueL")

    sk_tr = b.sketch_plane_explicit((mb1 - eps, 0, 0), (0, 1, 0), (0, 0, 1), "TongueR")
    b.sketch_poly(tongue_2d, closed=True)
    b.sketch_finish()
    b.extrude(sk_tr, mid_x1 - mb1 + eps, operation="join", direction="positive", targets=[body], name="TongueR")

    # 3. Four Warren truss triangular windows with double-sided win_ch=1.0 chamfers
    win_inv = round_convex_poly([(15.0, z_top - ct), (67.0, z_top - ct), (41.0, z_bot + ct)], wr, arc_segs=8)
    win_up = round_convex_poly([(54.0, z_bot + ct), (108.0, z_bot + ct), (81.0, z_top - ct)], wr, arc_segs=8)
    wi = 0
    for flip in (False, True):
        for raw in (win_inv, win_up):
            pts = [(mid_cx + (-u if flip else u), z) for u, z in raw]
            b.bore(
                (0.0, bw, 0.0), "-y", bw,
                lambda bb, p=pts: bb.sketch_poly(p, closed=True),
                entry_ch=wch, exit_ch=wch, targets=[body], name_prefix=f"Win{wi}",
            )
            wi += 1

    # 4. Left/right 2x2 M5 countersunk holes on y=0
    li = 0
    all_lap_xs = list(tb["lap_xs"]) + [tb["span_x"] - x for x in tb["lap_xs"]]
    for lx in all_lap_xs:
        for lz in tb["lap_zs"]:
            b.circle_bore((lx, 0.0, lz), "+y", lmt, tb["m5_d"], exit_ch=0.0,
                          targets=[body], name_prefix=f"LapH{li}")
            b.countersink_cone_cut((lx, 0.0, lz), "+y", tb["m5_d"], tb["m5_csk_d"],
                                   targets=[body], name_prefix=f"LapCsk{li}")
            li += 1

    # 5. Top chord 2x vertical M5 holes + bottom nut slots
    for hi, hx in enumerate(tb["beam_top_hole_mid_xs"]):
        b.circle_bore((hx, bw / 2.0, z_top - ct), "+z", ct, tb["m5_d"], exit_ch=0.0,
                      targets=[body], name_prefix=f"TopM5_{hi}")
        b.hex_bore((hx, bw / 2.0, z_top - ct), "+z", tb["nut_depth"], tb["nut_f"], 0.0,
                   entry_ch=0.0, exit_ch=None, targets=[body], name_prefix=f"TopNut_{hi}")

    # 6. Center pier M5 through-hole
    b.circle_bore((mid_cx, 0.0, (z_top + z_bot) / 2.0), "+y", bw, tb["m5_d"], exit_ch=0.0,
                  targets=[body], name_prefix="CenterM5")

    # Print orientation: translate([-mid_x0, z_top, 0]) * rot_x(90)
    M = mat_mul(mat_trans(-mid_x0, z_top, 0.0), mat_rot_x(90.0))
    b.move_rigid([body], M, name="ToPrint")
    b.appearance([body], "#FF6347")
    b.print_face(body, [tb["mid_total_l"] / 2.0, mh / 2.0, 0.0])
    return b


def build_t3_top_tile() -> SCBuilder:
    tt = P.T3_TOP
    tb = P.T3_BEAM
    tw, td = tt["tile_w"], tt["tile_d"]
    dt = tb["tile_deck_t"]
    rh, rw = tt["tile_rib_h"], tt["tile_rib_w"]
    eps = 0.01

    b = SCBuilder("ds_t3_top_tile")
    body = "TopTile"
    b.param("tile_w", f"{tw} mm", "Tile width (X)", favorite=True)
    b.param("tile_d", f"{td} mm", "Tile depth (Y)", favorite=True)
    b.param("tile_deck_t", f"{dt} mm", "Deck thickness", favorite=True)
    b.param("tile_rib_h", f"{rh} mm", "Hanging rib height", favorite=True)

    # 1. Deck plate: z in [-dt, 0]
    b.chamfer_prism(
        lambda bb: bb.sketch_rect_2pt((0.0, 0.0), (tw, td)),
        (0, 0, -dt), (1, 0, 0), (0, 1, 0), dt,
        top_ch=tt["tile_ch"], bot_ch=tt["tile_bot_ch"],
        operation="new", body_name=body, name_prefix="Deck",
    )

    # 2. Hanging rib grid outer frame: z in [-dt - rh, -dt + eps]
    rx0, rx1 = tt["rib_x0"], tt["rib_x1"]
    ry0, ry1 = tt["rib_y0"], tt["rib_y1"]
    b.chamfer_prism(
        lambda bb: bb.sketch_rect_2pt((rx0, ry0), (rx1, ry1)),
        (0, 0, -dt - rh), (1, 0, 0), (0, 1, 0), rh + eps,
        top_ch=0.0, bot_ch=tt["rib_ch"],
        operation="join", targets=[body], name_prefix="RibGrid",
    )
    # Cut 4 rectangular pockets from z = -dt - rh upward
    py0, py1 = tt["rib_py0"], tt["rib_py1"]
    for i in range(tt["tile_rib_n"] - 1):
        px0 = tt["tile_rib_xs"][i] + rw / 2.0
        px1 = tt["tile_rib_xs"][i + 1] - rw / 2.0
        b.bore(
            ((px0 + px1) / 2.0, (py0 + py1) / 2.0, -dt - rh), "+z", rh + eps,
            lambda bb, w=px1 - px0, h=py1 - py0: bb.sketch_rect_center((0.0, 0.0), w, h),
            entry_ch=tt["rib_ch"], exit_ch=None, targets=[body], name_prefix=f"RibPkt{i}",
        )

    # 3. 4 M5 countersunk holes from top z=0 downward
    hi = 0
    for hx in tt["tile_hole_xs"]:
        for hy in tt["tile_hole_ys"]:
            b.circle_bore((hx, hy, 0.0), "-z", dt, tb["m5_d"], exit_ch=0.0,
                          targets=[body], name_prefix=f"M5_{hi}")
            b.countersink_cone_cut((hx, hy, 0.0), "-z", tb["m5_d"], tb["m5_csk_d"],
                                   targets=[body], name_prefix=f"M5Csk_{hi}")
            hi += 1

    # Print orientation: translate([0, td, 0]) * rot_x(180)
    M = mat_mul(mat_trans(0.0, td, 0.0), mat_rot_x(180.0))
    b.move_rigid([body], M, name="ToPrint")
    b.appearance([body], "#F5DEB3")
    b.print_face(body, [tw / 2.0, td / 2.0, 0.0])
    return b


# ---------------------------------------------------------------------------
# Registry & CLI
# ---------------------------------------------------------------------------
BUILDERS: dict[str, Callable[[], SCBuilder]] = {
    # Group A
    "desk_panel": build_desk_panel,
    "ds_base_seam": build_base_seam,
    "ds_base": build_base,
    "ds_base_x": build_base_x,
    "ds_t3_mid_cap": build_mid_cap,
    # Group B
    "ds_frame_outer": lambda: build_frame("outer"),
    "ds_frame_mid": lambda: build_frame("mid"),
    # Group C
    "ds_board": build_board,
    "ds_bracket_full": lambda: build_bracket("ds_bracket_full", True, True, 1),
    "ds_bracket_full_m": lambda: build_bracket("ds_bracket_full_m", True, True, -1),
    "ds_bracket_full_seam": lambda: build_bracket("ds_bracket_full_seam", True, False, 1),
    "ds_bracket_full_seam_m": lambda: build_bracket("ds_bracket_full_seam_m", True, False, -1),
    "ds_mid_r": lambda: build_bracket("ds_mid_r", False, True, 1),
    "ds_mid_l": lambda: build_bracket("ds_mid_l", False, True, -1),
    "ds_mid_r_seam": lambda: build_bracket("ds_mid_r_seam", False, False, 1),
    "ds_mid_l_seam": lambda: build_bracket("ds_mid_l_seam", False, False, -1),
    "ds_tie_beam": build_tie_beam,
    "ds_brace_v2": build_brace_v2,
    # Group D
    "ds_t3_beam_end_l": lambda: build_t3_beam_end(False),
    "ds_t3_beam_end_r": lambda: build_t3_beam_end(True),
    "ds_t3_beam_mid": build_t3_beam_mid,
    "ds_t3_top_tile": build_t3_top_tile,
}


def main() -> int:
    ap = argparse.ArgumentParser(description="Build SolidCraft native part files")
    ap.add_argument("parts", nargs="*", help="Part names (default: all)")
    ap.add_argument("--keep-scripts", action="store_true", help="Keep generated script JSON in build/scripts/")
    args = ap.parse_args()

    targets = args.parts if args.parts else list(BUILDERS.keys())
    unknown = [t for t in targets if t not in BUILDERS]
    if unknown:
        print(f"Unknown part(s): {unknown}", file=sys.stderr)
        return 2

    PARTS_DIR.mkdir(parents=True, exist_ok=True)
    for name in targets:
        out_sc = PARTS_DIR / f"{name}.sc"
        script_path = (ROOT / "build" / "scripts" / f"{name}.json") if args.keep_scripts else None
        print(f">> building part: {name} -> {out_sc.relative_to(ROOT)}", flush=True)
        builder = BUILDERS[name]()
        res = builder.run_to_sc(out_sc, script_path=script_path)
        stderr = (res.get("stderr") or "").strip()
        if stderr:
            for line in stderr.splitlines():
                if "warn" in line.lower() or "retry" in line.lower() or "error" in line.lower():
                    print(f"   [stderr] {line}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
