"""SolidCraft command-script builder helper for parametric B-Rep conversion."""
from __future__ import annotations

import json
import math
import subprocess
from pathlib import Path
from typing import Any, Callable, Sequence

SOLIDCRAFT_CLI = "/opt/homebrew/bin/solidcraft-cli"


def _r(x: float, nd: int = 6) -> float:
    v = round(float(x), nd)
    return 0.0 if v == 0.0 else v


def _pt2(p: Sequence[float | str]) -> list[float | str]:
    return [p[0] if isinstance(p[0], str) else _r(p[0]),
            p[1] if isinstance(p[1], str) else _r(p[1])]


def _pt3(p: Sequence[float | str]) -> list[float | str]:
    return [p[0] if isinstance(p[0], str) else _r(p[0]),
            p[1] if isinstance(p[1], str) else _r(p[1]),
            p[2] if isinstance(p[2], str) else _r(p[2])]


def _norm3(v: Sequence[float]) -> tuple[float, float, float]:
    n = math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2])
    assert n > 1e-12, f"zero vector: {v}"
    return (v[0] / n, v[1] / n, v[2] / n)


def _cross3(a: Sequence[float], b: Sequence[float]) -> tuple[float, float, float]:
    return (
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    )


def _dot3(a: Sequence[float], b: Sequence[float]) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _add3(a: Sequence[float], b: Sequence[float], scale: float = 1.0) -> list[float]:
    return [_r(a[0] + b[0] * scale), _r(a[1] + b[1] * scale), _r(a[2] + b[2] * scale)]


def bore_frame(axis_dir: str) -> tuple[tuple[float, float, float], tuple[float, float, float], tuple[float, float, float]]:
    """Return (x_dir, y_dir, normal) matching OpenSCAD joinery.scad bore() local axes!

    In OpenSCAD joinery.scad:
      +z -> u=x,  v=y,  n=+z
      -z -> u=x,  v=y,  n=-z  (note: mirror([0,0,1])!)
      +x -> u=-z, v=y,  n=+x
      -x -> u=+z, v=y,  n=-x
      +y -> u=x,  v=-z, n=+y
      -y -> u=x,  v=+z, n=-y
    Returns orthonormal (x_dir, y_dir, normal) where normal = x_dir x y_dir (or flipped).
    Wait: for SolidCraft plane, normal is ALWAYS x_dir x y_dir.
    When OpenSCAD bore() has x_dir x y_dir == -normal, we keep right-handed (x_dir, y_dir)
    and extrude in direction='negative' (handled by caller via _bore_plane_and_sign).
    """
    frames = {
        "+z": ((1, 0, 0), (0, 1, 0), (0, 0, 1)),
        "-z": ((1, 0, 0), (0, 1, 0), (0, 0, -1)),
        "+x": ((0, 0, -1), (0, 1, 0), (1, 0, 0)),
        "-x": ((0, 0, 1), (0, 1, 0), (-1, 0, 0)),
        "+y": ((1, 0, 0), (0, 0, -1), (0, 1, 0)),
        "-y": ((1, 0, 0), (0, 0, 1), (0, -1, 0)),
    }
    return frames[axis_dir]


def sc_hex_angle(openscad_ang: float) -> float:
    """Convert OpenSCAD hexagon(f, ang) angle to SolidCraft circumscribed polygon angle.

    OpenSCAD ang=0 puts vertices at +/-u (flats at +/-v).
    SolidCraft angle=0 puts flat side midpoints at +/-u (vertices at +/-v).
    """
    return _r((openscad_ang + 30.0) % 60.0)


def assert_rigid_4x4(m: Sequence[Sequence[float]], tol: float = 1e-6) -> None:
    """Assert 4x4 matrix is a proper rigid transform (R^T R = I, det(R) = +1)."""
    assert len(m) == 4 and all(len(row) == 4 for row in m), "matrix must be 4x4"
    R = [[m[i][j] for j in range(3)] for i in range(3)]
    for i in range(3):
        for j in range(3):
            d = sum(R[k][i] * R[k][j] for k in range(3))
            exp = 1.0 if i == j else 0.0
            assert abs(d - exp) < tol, f"non-orthogonal R^T R[{i},{j}]={d}"
    det = (
        R[0][0] * (R[1][1] * R[2][2] - R[1][2] * R[2][1])
        - R[0][1] * (R[1][0] * R[2][2] - R[1][2] * R[2][0])
        + R[0][2] * (R[1][0] * R[2][1] - R[1][1] * R[2][0])
    )
    assert abs(det - 1.0) < tol, f"det(R)={det}, reflections not allowed in SolidCraft assemblies"


def mat_mul(a: Sequence[Sequence[float]], b: Sequence[Sequence[float]]) -> list[list[float]]:
    return [
        [_r(sum(a[i][k] * b[k][j] for k in range(4)), 9) for j in range(4)]
        for i in range(4)
    ]


def mat_inv_rigid(m: Sequence[Sequence[float]]) -> list[list[float]]:
    assert_rigid_4x4(m)
    R = [[m[i][j] for j in range(3)] for i in range(3)]
    t = [m[i][3] for i in range(3)]
    Rt = [[R[j][i] for j in range(3)] for i in range(3)]
    ti = [-sum(Rt[i][j] * t[j] for j in range(3)) for i in range(3)]
    return [
        [Rt[0][0], Rt[0][1], Rt[0][2], _r(ti[0], 9)],
        [Rt[1][0], Rt[1][1], Rt[1][2], _r(ti[1], 9)],
        [Rt[2][0], Rt[2][1], Rt[2][2], _r(ti[2], 9)],
        [0.0, 0.0, 0.0, 1.0],
    ]


def mat_trans(tx: float, ty: float, tz: float) -> list[list[float]]:
    return [
        [1.0, 0.0, 0.0, _r(tx, 9)],
        [0.0, 1.0, 0.0, _r(ty, 9)],
        [0.0, 0.0, 1.0, _r(tz, 9)],
        [0.0, 0.0, 0.0, 1.0],
    ]


def mat_rot_x(deg: float) -> list[list[float]]:
    c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    return [
        [1.0, 0.0, 0.0, 0.0],
        [0.0, _r(c, 9), _r(-s, 9), 0.0],
        [0.0, _r(s, 9), _r(c, 9), 0.0],
        [0.0, 0.0, 0.0, 1.0],
    ]


def mat_rot_z(deg: float) -> list[list[float]]:
    c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    return [
        [_r(c, 9), _r(-s, 9), 0.0, 0.0],
        [_r(s, 9), _r(c, 9), 0.0, 0.0],
        [0.0, 0.0, 1.0, 0.0],
        [0.0, 0.0, 0.0, 1.0],
    ]


def clean_mat(m: Sequence[Sequence[float]]) -> list[list[float]]:
    return [[_r(v, 9) for v in row] for row in m]


def expr_str(v: float | str, unit: str = "mm") -> str:
    """Pass string expressions through; format numbers with optional unit."""
    if isinstance(v, str):
        return v
    r = _r(v)
    return f"{r} {unit}" if unit else str(r)


def neg_expr(e: str | float) -> str:
    """Return negated SolidCraft length expression."""
    if isinstance(e, (int, float)):
        return expr_str(-float(e))
    s = e.strip()
    if s == "0 mm" or s == "0":
        return "0 mm"
    return f"-({s})"


def add_expr(a: str | float, b: str | float) -> str:
    sa = expr_str(a)
    sb = expr_str(b)
    if sb in ("0 mm", "0", "0.0 mm"):
        return sa
    if sa in ("0 mm", "0", "0.0 mm"):
        return sb
    return f"({sa}) + ({sb})"


def sub_expr(a: str | float, b: str | float) -> str:
    sa = expr_str(a)
    sb = expr_str(b)
    if sb in ("0 mm", "0", "0.0 mm"):
        return sa
    return f"({sa}) - ({sb})"


def assert_rigid_3x3(R: Sequence[Sequence[float]], tol: float = 1e-6) -> None:
    assert len(R) == 3 and all(len(row) == 3 for row in R), "R must be 3x3"
    for i in range(3):
        for j in range(3):
            d = sum(R[k][i] * R[k][j] for k in range(3))
            exp = 1.0 if i == j else 0.0
            assert abs(d - exp) < tol, f"non-orthogonal R^T R[{i},{j}]={d}"
    det = (
        R[0][0] * (R[1][1] * R[2][2] - R[1][2] * R[2][1])
        - R[0][1] * (R[1][0] * R[2][2] - R[1][2] * R[2][0])
        + R[0][2] * (R[1][0] * R[2][1] - R[1][1] * R[2][0])
    )
    assert abs(det - 1.0) < tol, f"det(R)={det}, reflections not allowed"


def expr_mat_4x4(
    R: Sequence[Sequence[float]],
    tx: float | str,
    ty: float | str,
    tz: float | str,
) -> list[list[float | str]]:
    """Build a 4x4 rigid transform matrix with expression translation entries."""
    assert_rigid_3x3(R)
    return [
        [_r(R[0][0], 9), _r(R[0][1], 9), _r(R[0][2], 9), expr_str(tx)],
        [_r(R[1][0], 9), _r(R[1][1], 9), _r(R[1][2], 9), expr_str(ty)],
        [_r(R[2][0], 9), _r(R[2][1], 9), _r(R[2][2], 9), expr_str(tz)],
        [0.0, 0.0, 0.0, 1.0],
    ]


# Axis-plane mapping:
#   "XY": sketch (u, v) = (+X, +Y), offset along +Z, +normal = +Z
#   "XZ": sketch (u, v) = (+X, -Z), offset along +Y, +normal = +Y
#   "YZ": sketch (u, v) = (+Y, +Z), offset along +X, +normal = +X
_AXIS_TO_PLANE = {
    "+z": ("XY", "positive", 1),
    "-z": ("XY", "negative", -1),
    "+y": ("XZ", "positive", 1),
    "-y": ("XZ", "negative", -1),
    "+x": ("YZ", "positive", 1),
    "-x": ("YZ", "negative", -1),
}


def world_to_plane_uv(plane: str, x: str | float, y: str | float, z: str | float) -> tuple[str, str]:
    """Map world (x, y, z) expressions to sketch (u, v) on standard axis plane."""
    if plane == "XY":
        return expr_str(x), expr_str(y)
    if plane == "XZ":
        return expr_str(x), neg_expr(z)
    if plane == "YZ":
        return expr_str(y), expr_str(z)
    raise ValueError(f"Unsupported axis plane: {plane}")


class SCBuilder:
    """Builds a SolidCraft command script JSON with unique names and boolean hygiene."""

    def __init__(self, doc_name: str = "") -> None:
        self.doc_name = doc_name
        self.commands: list[dict[str, Any]] = []
        self._sketch_idx = 0
        self._feat_idx = 0
        self._body_names: set[str] = set()
        self._sketch_names: set[str] = set()

    def _next_sketch(self, prefix: str = "Sk") -> str:
        while True:
            self._sketch_idx += 1
            name = f"{prefix}_{self._sketch_idx}"
            if name not in self._sketch_names:
                self._sketch_names.add(name)
                return name

    def _unique_sketch(self, name: str | None, prefix: str = "Sk") -> str:
        if name is None:
            return self._next_sketch(prefix)
        if name not in self._sketch_names:
            self._sketch_names.add(name)
            return name
        return self._next_sketch(name)

    def _unique_feat(self, name: str | None, prefix: str = "F") -> str:
        self._feat_idx += 1
        return f"{name}" if name else f"{prefix}_{self._feat_idx}"

    def _register_body(self, body_name: str | None) -> str | None:
        if body_name is None:
            return None
        assert body_name not in self._body_names, f"Duplicate body_name: {body_name}"
        self._body_names.add(body_name)
        return body_name

    def cmd(self, command: str, **params: Any) -> dict[str, Any]:
        clean = {k: v for k, v in params.items() if v is not None}
        step = {"command": command, "params": clean}
        self.commands.append(step)
        return step

    def param(
        self,
        name: str,
        expression: str | float,
        comment: str = "",
        favorite: bool = False,
        unit: str | None = None,
    ) -> None:
        params: dict[str, Any] = {"name": name, "expression": str(expression)}
        if comment:
            params["comment"] = comment
        if favorite:
            params["favorite"] = True
        if unit:
            params["unit"] = unit
        self.cmd("parameters.add", **params)

    def sketch_create(
        self,
        name: str | None = None,
        plane: Any = "XY",
        offset: float | str | None = None,
        flip: bool | None = None,
    ) -> str:
        sk = self._unique_sketch(name)
        self.cmd("sketch.create", name=sk, plane=plane, offset=offset, flip=flip)
        return sk

    def sketch_plane_explicit(
        self,
        origin: Sequence[float],
        x_dir: Sequence[float],
        y_dir: Sequence[float],
        name: str | None = None,
    ) -> str:
        """Create sketch on right-handed plane {origin, x_dir, y_dir}.

        Ensures x_dir and y_dir are orthonormal; caller verifies normal = x_dir x y_dir.
        """
        xn = _norm3(x_dir)
        yn = _norm3(y_dir)
        assert abs(_dot3(xn, yn)) < 1e-6, f"x_dir and y_dir not orthogonal: {x_dir}, {y_dir}"
        return self.sketch_create(
            name=name,
            plane={"origin": _pt3(origin), "x_dir": _pt3(xn), "y_dir": _pt3(yn)},
        )

    def sketch_poly(self, pts: Sequence[Sequence[float | str]], closed: bool = True) -> None:
        self.cmd("sketch.line", points=[_pt2(p) for p in pts], closed=closed)

    def sketch_hex(
        self,
        center: Sequence[float | str],
        flat_to_flat: float | str,
        sc_angle_deg: float = 0.0,
    ) -> None:
        self.cmd(
            "sketch.polygon.circumscribed",
            center=_pt2(center),
            sides=6,
            diameter=flat_to_flat if isinstance(flat_to_flat, str) else _r(flat_to_flat),
            angle=_r(sc_angle_deg),
        )

    def sketch_circle(self, center: Sequence[float | str], diameter: float | str) -> None:
        self.cmd(
            "sketch.circle.center",
            center=_pt2(center),
            diameter=diameter if isinstance(diameter, str) else _r(diameter),
        )

    def sketch_rect_center(
        self,
        center: Sequence[float | str],
        w: float | str,
        h: float | str,
    ) -> None:
        if isinstance(w, str) or isinstance(h, str):
            raise ValueError("Use sketch_rect_center_expr for parametric dims")
        cx, cy = float(center[0]), float(center[1])
        self.cmd(
            "sketch.rectangle.center",
            center=_pt2((cx, cy)),
            corner=_pt2((cx + float(w) / 2.0, cy + float(h) / 2.0)),
        )

    def sketch_rect_2pt(
        self,
        p0: Sequence[float | str],
        p1: Sequence[float | str],
    ) -> None:
        self.cmd("sketch.rectangle.two_point", p0=_pt2(p0), p1=_pt2(p1))

    def sketch_rect_rounded(
        self,
        p0: Sequence[float | str],
        p1: Sequence[float | str],
        radius: float | str,
    ) -> None:
        self.cmd(
            "sketch.rectangle.rounded",
            p0=_pt2(p0),
            p1=_pt2(p1),
            radius=radius if isinstance(radius, str) else _r(radius),
        )

    def sketch_finish(self) -> None:
        self.cmd("sketch.finish")

    def extrude(
        self,
        sketch: str,
        distance: float | str,
        operation: str = "new",
        direction: str = "positive",
        taper: float | str | None = None,
        body_name: str | None = None,
        targets: Sequence[str] | None = None,
        name: str | None = None,
        start_offset: float | str | None = None,
        through_all: bool | None = None,
        touching: str | None = None,
    ) -> str:
        bn = self._register_body(body_name) if operation == "new" else body_name
        fn = self._unique_feat(name, "Ext")
        params: dict[str, Any] = {
            "sketch": sketch,
            "operation": operation,
            "direction": direction,
            "name": fn,
        }
        if through_all:
            params["through_all"] = True
        else:
            params["distance"] = distance if isinstance(distance, str) else _r(distance)
        if taper is not None:
            params["taper"] = f"{_r(taper)} deg" if isinstance(taper, (int, float)) else taper
        if bn is not None:
            params["body_name"] = bn
        if targets is not None:
            params["targets"] = list(targets)
        if start_offset is not None:
            params["start_offset"] = start_offset if isinstance(start_offset, str) else _r(start_offset)
        if touching is not None:
            params["touching"] = touching
        self.cmd("solid.extrude", **params)
        return fn

    def chamfer_prism(
        self,
        draw_fn: Callable[[SCBuilder], None],
        origin: Sequence[float],
        x_dir: Sequence[float],
        y_dir: Sequence[float],
        height: float,
        top_ch: float = 0.0,
        bot_ch: float = 0.0,
        operation: str = "new",
        body_name: str | None = None,
        targets: Sequence[str] | None = None,
        name_prefix: str = "CP",
    ) -> str | None:
        """Build OpenSCAD-exact chamfer_prism(h, top=top_ch, bot=bot_ch) along normal = x_dir x y_dir.

        Positive top_ch/bot_ch = chamfer inward by 45 deg.
        Negative top_ch/bot_ch = flare outward by 45 deg (e.g. peg root fillet).
        Uses un-offset profile extruded from shoulder planes with +/-45 deg taper
        and slight overlap (0.01 mm) into the straight body to prevent boolean retries.
        """
        xn = _norm3(x_dir)
        yn = _norm3(y_dir)
        n = _cross3(xn, yn)
        b_abs = abs(bot_ch)
        t_abs = abs(top_ch)
        assert b_abs + t_abs <= height + 1e-6, f"chamfer_prism {name_prefix}: chamfers exceed height"
        mid_h = height - b_abs - t_abs
        ov = 0.01

        cur_op = operation
        cur_body = body_name
        cur_targets = list(targets) if targets else None
        last_body = body_name

        # 1. Straight middle section (or full if no chamfers)
        if mid_h > 1e-6:
            p0 = _add3(origin, n, b_abs)
            sk = self.sketch_plane_explicit(p0, xn, yn, f"{name_prefix}_Mid")
            draw_fn(self)
            self.sketch_finish()
            self.extrude(
                sk,
                mid_h,
                operation=cur_op,
                direction="positive",
                body_name=cur_body,
                targets=cur_targets,
                name=f"{name_prefix}_Mid",
            )
            if cur_op == "new" and cur_body:
                cur_op = "join"
                cur_targets = [cur_body]
                cur_body = None

        # 2. Bottom chamfer / flare (from z = b_abs downward along -n)
        if b_abs > 1e-6:
            p0 = _add3(origin, n, b_abs)
            sk = self.sketch_plane_explicit(p0, xn, yn, f"{name_prefix}_Bot")
            draw_fn(self)
            self.sketch_finish()
            taper_deg = -45.0 if bot_ch > 0 else 45.0
            self.extrude(
                sk,
                b_abs,
                operation=cur_op,
                direction="negative",
                taper=taper_deg,
                body_name=cur_body,
                targets=cur_targets,
                name=f"{name_prefix}_Bot",
            )
            if cur_op == "new" and cur_body:
                cur_op = "join"
                cur_targets = [cur_body]
                cur_body = None

        # 3. Top chamfer / flare (from z = height - t_abs upward along +n)
        if t_abs > 1e-6:
            p0 = _add3(origin, n, height - t_abs)
            sk = self.sketch_plane_explicit(p0, xn, yn, f"{name_prefix}_Top")
            draw_fn(self)
            self.sketch_finish()
            taper_deg = -45.0 if top_ch > 0 else 45.0
            self.extrude(
                sk,
                t_abs,
                operation=cur_op,
                direction="positive",
                taper=taper_deg,
                body_name=cur_body,
                targets=cur_targets,
                name=f"{name_prefix}_Top",
            )
        return last_body

    def _bore_plane_and_dir(self, axis_dir: str) -> tuple[tuple[float, float, float], tuple[float, float, float], str, tuple[float, float, float]]:
        """Return (x_dir, y_dir, extrude_dir, actual_n) for OpenSCAD bore() direction.

        Note: for '-z', OpenSCAD uses mirror([0,0,1]) keeping x=+X, y=+Y so x x y = +Z,
        hence extrude_dir='negative' advances along actual_n=(0,0,-1).
        """
        x_dir, y_dir, n = bore_frame(axis_dir)
        plane_n = _cross3(x_dir, y_dir)
        if _dot3(plane_n, n) > 0:
            return x_dir, y_dir, "positive", n
        return x_dir, y_dir, "negative", n

    def bore(
        self,
        origin: Sequence[float],
        axis_dir: str,
        depth: float,
        draw_fn: Callable[[SCBuilder], None],
        entry_ch: float = 0.0,
        exit_ch: float | None = None,
        targets: Sequence[str] | None = None,
        name_prefix: str = "Bore",
    ) -> None:
        """Exact equivalent of OpenSCAD joinery.scad bore(depth, dir, entry_ch, exit_ch).

        exit_ch=None -> blind hole (depth into solid, entry extended 1 mm outward).
        exit_ch>=0   -> through hole (extended 1 mm on both entry and exit).
        """
        through = exit_ch is not None
        x_dir, y_dir, ext_dir, n = self._bore_plane_and_dir(axis_dir)
        neg_dir = "negative" if ext_dir == "positive" else "positive"

        # Main bore: start 1 mm before entry, extend depth + (2 if through else 1)
        p_start = _add3(origin, n, -1.0)
        sk = self.sketch_plane_explicit(p_start, x_dir, y_dir, f"{name_prefix}")
        draw_fn(self)
        self.sketch_finish()
        self.extrude(
            sk,
            depth + (2.0 if through else 1.0),
            operation="cut",
            direction=ext_dir,
            targets=targets,
            name=f"{name_prefix}",
        )

        # Entry 45 deg flare: from inside at depth=entry_ch back toward -n by (entry_ch + 1.0) with +45 deg taper
        if entry_ch > 0.0:
            p_en = _add3(origin, n, entry_ch)
            sk_en = self.sketch_plane_explicit(p_en, x_dir, y_dir, f"{name_prefix}_EnCh")
            draw_fn(self)
            self.sketch_finish()
            self.extrude(
                sk_en,
                entry_ch + 1.0,
                operation="cut",
                direction=neg_dir,
                taper=45.0,
                targets=targets,
                name=f"{name_prefix}_EnCh",
            )

        # Exit 45 deg flare: from inside at depth - exit_ch forward along +n by (exit_ch + 1.0) with +45 deg taper
        if through and exit_ch is not None and exit_ch > 0.0:
            p_ex = _add3(origin, n, depth - exit_ch)
            sk_ex = self.sketch_plane_explicit(p_ex, x_dir, y_dir, f"{name_prefix}_ExCh")
            draw_fn(self)
            self.sketch_finish()
            self.extrude(
                sk_ex,
                exit_ch + 1.0,
                operation="cut",
                direction=ext_dir,
                taper=45.0,
                targets=targets,
                name=f"{name_prefix}_ExCh",
            )

    def hex_bore(
        self,
        origin: Sequence[float],
        axis_dir: str,
        depth: float,
        flat_to_flat: float,
        openscad_ang: float = 0.0,
        entry_ch: float = 0.0,
        exit_ch: float | None = None,
        targets: Sequence[str] | None = None,
        name_prefix: str = "HexBore",
    ) -> None:
        sa = sc_hex_angle(openscad_ang)
        self.bore(
            origin,
            axis_dir,
            depth,
            lambda b: b.sketch_hex((0.0, 0.0), flat_to_flat, sa),
            entry_ch=entry_ch,
            exit_ch=exit_ch,
            targets=targets,
            name_prefix=name_prefix,
        )

    def circle_bore(
        self,
        origin: Sequence[float],
        axis_dir: str,
        depth: float,
        diameter: float,
        entry_ch: float = 0.0,
        exit_ch: float | None = None,
        targets: Sequence[str] | None = None,
        name_prefix: str = "CirBore",
    ) -> None:
        self.bore(
            origin,
            axis_dir,
            depth,
            lambda b: b.sketch_circle((0.0, 0.0), diameter),
            entry_ch=entry_ch,
            exit_ch=exit_ch,
            targets=targets,
            name_prefix=name_prefix,
        )

    def countersink_cone_cut(
        self,
        origin: Sequence[float],
        axis_dir: str,
        d_clear: float,
        d_head: float,
        targets: Sequence[str] | None = None,
        name_prefix: str = "Csk",
    ) -> None:
        """Cut a 90-degree countersink cone whose mouth is at `origin`, widening toward -axis_dir.

        Works reliably on top of hex bores and avoids face-picking issues.
        Mouth diameter = d_head at origin, tapers at 45 deg down to d_clear at depth = (d_head - d_clear) / 2.
        """
        csk_depth = (d_head - d_clear) / 2.0
        assert csk_depth > 0, "d_head must exceed d_clear"
        x_dir, y_dir, ext_dir, n = self._bore_plane_and_dir(axis_dir)
        neg_dir = "negative" if ext_dir == "positive" else "positive"
        p_bottom = _add3(origin, n, csk_depth)
        sk = self.sketch_plane_explicit(p_bottom, x_dir, y_dir, f"{name_prefix}")
        self.sketch_circle((0.0, 0.0), d_clear)
        self.sketch_finish()
        self.extrude(
            sk,
            csk_depth + 1.0,
            operation="cut",
            direction=neg_dir,
            taper=45.0,
            targets=targets,
            name=f"{name_prefix}",
        )

    def combine(
        self,
        target: str,
        tools: Sequence[str],
        operation: str = "join",
        name: str | None = None,
        touching: str | None = None,
    ) -> None:
        params: dict[str, Any] = {
            "target": target,
            "tools": list(tools),
            "operation": operation,
            "name": self._unique_feat(name, "Comb"),
        }
        if touching is not None:
            params["touching"] = touching
        self.cmd("solid.combine", **params)

    def move_rigid(
        self,
        bodies: Sequence[str],
        matrix: Sequence[Sequence[float]],
        name: str | None = None,
    ) -> None:
        assert_rigid_4x4(matrix)
        self.cmd(
            "solid.move",
            bodies=list(bodies),
            matrix=clean_mat(matrix),
            name=self._unique_feat(name, "Move"),
        )

    def mirror_body(
        self,
        body: str,
        plane: Any,
        combine: bool = False,
        body_name: str | None = None,
        name: str | None = None,
    ) -> None:
        self.cmd(
            "solid.mirror",
            bodies=[body],
            plane=plane,
            combine=combine,
            body_name=body_name,
            name=self._unique_feat(name, "Mir"),
        )

    def appearance(self, bodies: Sequence[str], color: str, opacity: float | None = None) -> None:
        params: dict[str, Any] = {"bodies": list(bodies), "color": color}
        if opacity is not None:
            params["opacity"] = opacity
        self.cmd("appearance.assign", **params)

    def print_face(self, body: str, point: Sequence[float]) -> None:
        self.cmd("body.print_face", body=body, point=_pt3(point))

    def insert_design(
        self,
        path: str,
        name: str | None = None,
        matrix: Sequence[Sequence[float]] | None = None,
        translate: Sequence[float] | None = None,
        axis: Sequence[float] | None = None,
        angle: float | str | None = None,
        origin: Sequence[float] | None = None,
        reuse: bool | None = None,
        structure: bool | None = None,
        parameters: dict[str, str] | None = None,
    ) -> None:
        params: dict[str, Any] = {"path": path}
        if name is not None:
            params["name"] = name
        if matrix is not None:
            assert_rigid_4x4(matrix)
            params["matrix"] = clean_mat(matrix)
        if translate is not None:
            params["translate"] = _pt3(translate)
        if axis is not None:
            params["axis"] = _pt3(axis)
        if angle is not None:
            params["angle"] = angle
        if origin is not None:
            params["origin"] = _pt3(origin)
        if reuse is not None:
            params["reuse"] = reuse
        if structure is not None:
            params["structure"] = structure
        if parameters is not None:
            params["parameters"] = parameters
        self.cmd("component.insert_design", **params)

    # ------------------------------------------------------------------
    # Expression-driven Top-Down multi-component primitives
    # ------------------------------------------------------------------
    def param_group_create(self, name: str, parent: int | None = None) -> None:
        self.cmd("parameters.group.create", name=name, parent=parent)

    def component_create(
        self,
        name: str,
        parent: str = "root",
        activate: bool = True,
        grounded: bool = False,
    ) -> None:
        self.cmd(
            "component.create",
            name=name,
            parent=parent,
            activate=activate,
            grounded=grounded,
        )

    def component_activate(self, component: str = "root") -> None:
        self.cmd("component.activate", component=component)

    def occurrence_copy(self, component: str) -> None:
        self.cmd("occurrence.copy", component=component)

    def occurrence_move_expr(
        self,
        occurrence: str,
        R: Sequence[Sequence[float]],
        tx: float | str,
        ty: float | str,
        tz: float | str,
    ) -> None:
        self.cmd(
            "occurrence.move",
            occurrence=occurrence,
            matrix=expr_mat_4x4(R, tx, ty, tz),
            move_grounded=True,
            capture=True,
        )

    def chamfer_prism_expr(
        self,
        draw_fn: Callable[[SCBuilder], None],
        plane: str,
        offset_expr: float | str,
        height_expr: float | str,
        top_ch_expr: float | str | None = None,
        bot_ch_expr: float | str | None = None,
        bot_flare_expr: float | str | None = None,
        direction: str = "positive",
        operation: str = "new",
        body_name: str | None = None,
        targets: Sequence[str] | None = None,
        name_prefix: str = "CP",
    ) -> None:
        """Expression-driven chamfer_prism on standard axis plane ('XY', 'XZ', 'YZ').

        direction='positive' advances along +plane_normal from offset_expr to offset_expr+height_expr.
        direction='negative' advances along -plane_normal from offset_expr to offset_expr-height_expr.
        bot_ch_expr / top_ch_expr = 45 deg inward chamfer at start / end of prism.
        bot_flare_expr = 45 deg outward flare at start of prism (e.g. peg base fillet).
        """
        assert direction in ("positive", "negative")
        sgn = 1 if direction == "positive" else -1
        opp = "negative" if direction == "positive" else "positive"

        def _off(base: float | str, delta: float | str) -> str:
            return add_expr(base, delta) if sgn > 0 else sub_expr(base, delta)

        b_expr = bot_ch_expr if bot_ch_expr is not None else bot_flare_expr
        has_bot = b_expr is not None
        has_top = top_ch_expr is not None

        mid_h = expr_str(height_expr)
        if has_bot:
            mid_h = sub_expr(mid_h, b_expr)
        if has_top:
            mid_h = sub_expr(mid_h, top_ch_expr)

        cur_op = operation
        cur_body = body_name
        cur_targets = list(targets) if targets else None

        # 1. Straight middle section
        mid_off = _off(offset_expr, b_expr) if has_bot else expr_str(offset_expr)
        sk_m = self.sketch_create(f"{name_prefix}_Mid", plane, offset=mid_off)
        draw_fn(self)
        self.sketch_finish()
        self.extrude(
            sk_m, mid_h, operation=cur_op, direction=direction,
            body_name=cur_body, targets=cur_targets, name=f"{name_prefix}_Mid",
        )
        if cur_op == "new" and cur_body:
            cur_op = "join"
            cur_targets = [cur_body]
            cur_body = None

        # 2. Start (bottom) chamfer or outward flare
        if has_bot:
            taper_str = "45 deg" if bot_flare_expr is not None else "-45 deg"
            sk_b = self.sketch_create(f"{name_prefix}_Bot", plane, offset=_off(offset_expr, b_expr))
            draw_fn(self)
            self.sketch_finish()
            self.extrude(
                sk_b, expr_str(b_expr), operation=cur_op, direction=opp, taper=taper_str,
                body_name=cur_body, targets=cur_targets, name=f"{name_prefix}_Bot",
            )

        # 3. End (top) chamfer
        if has_top:
            top_off = _off(offset_expr, sub_expr(height_expr, top_ch_expr))
            sk_t = self.sketch_create(f"{name_prefix}_Top", plane, offset=top_off)
            draw_fn(self)
            self.sketch_finish()
            self.extrude(
                sk_t, expr_str(top_ch_expr), operation=cur_op, direction=direction, taper="-45 deg",
                body_name=cur_body, targets=cur_targets, name=f"{name_prefix}_Top",
            )

    def bore_expr(
        self,
        axis_dir: str,
        w_entry_expr: float | str,
        depth_expr: float | str,
        draw_fn: Callable[[SCBuilder], None],
        entry_ch_expr: float | str | None = None,
        exit_ch_expr: float | str | None = None,
        through: bool = True,
        targets: Sequence[str] | None = None,
        name_prefix: str = "Bore",
    ) -> list[str]:
        """Expression-driven bore on standard axis plane. Returns created feature names."""
        plane, ext_dir, sgn = _AXIS_TO_PLANE[axis_dir]
        opp_dir = "negative" if ext_dir == "positive" else "positive"
        feats: list[str] = []

        # Main cut starts 1 mm outside entry; if through, extends 1 mm past exit
        p_start = sub_expr(w_entry_expr, "1 mm") if sgn > 0 else add_expr(w_entry_expr, "1 mm")
        d_total = add_expr(depth_expr, "2 mm") if through else add_expr(depth_expr, "1 mm")
        sk = self.sketch_create(name_prefix, plane, offset=p_start)
        draw_fn(self)
        self.sketch_finish()
        feats.append(self.extrude(
            sk, d_total, operation="cut", direction=ext_dir,
            targets=targets, name=name_prefix,
        ))

        if entry_ch_expr is not None:
            p_en = add_expr(w_entry_expr, entry_ch_expr) if sgn > 0 else sub_expr(w_entry_expr, entry_ch_expr)
            sk_en = self.sketch_create(f"{name_prefix}_EnCh", plane, offset=p_en)
            draw_fn(self)
            self.sketch_finish()
            feats.append(self.extrude(
                sk_en, add_expr(entry_ch_expr, "1 mm"), operation="cut", direction=opp_dir,
                taper="45 deg", targets=targets, name=f"{name_prefix}_EnCh",
            ))

        if through and exit_ch_expr is not None:
            w_exit = add_expr(w_entry_expr, depth_expr) if sgn > 0 else sub_expr(w_entry_expr, depth_expr)
            p_ex = sub_expr(w_exit, exit_ch_expr) if sgn > 0 else add_expr(w_exit, exit_ch_expr)
            sk_ex = self.sketch_create(f"{name_prefix}_ExCh", plane, offset=p_ex)
            draw_fn(self)
            self.sketch_finish()
            feats.append(self.extrude(
                sk_ex, add_expr(exit_ch_expr, "1 mm"), operation="cut", direction=ext_dir,
                taper="45 deg", targets=targets, name=f"{name_prefix}_ExCh",
            ))
        return feats

    def hex_bore_expr(
        self,
        axis_dir: str,
        x_expr: float | str,
        y_expr: float | str,
        z_expr: float | str,
        depth_expr: float | str,
        flat_expr: float | str,
        sc_angle_deg: float = 0.0,
        entry_ch_expr: float | str | None = None,
        exit_ch_expr: float | str | None = None,
        through: bool = True,
        targets: Sequence[str] | None = None,
        name_prefix: str = "HexBore",
    ) -> list[str]:
        plane, _ext_dir, _sgn = _AXIS_TO_PLANE[axis_dir]
        w_entry = {"XY": z_expr, "XZ": y_expr, "YZ": x_expr}[plane]
        u, v = world_to_plane_uv(plane, x_expr, y_expr, z_expr)
        return self.bore_expr(
            axis_dir, w_entry, depth_expr,
            lambda b: b.sketch_hex((u, v), flat_expr, sc_angle_deg),
            entry_ch_expr=entry_ch_expr, exit_ch_expr=exit_ch_expr,
            through=through, targets=targets, name_prefix=name_prefix,
        )

    def circle_bore_expr(
        self,
        axis_dir: str,
        x_expr: float | str,
        y_expr: float | str,
        z_expr: float | str,
        depth_expr: float | str,
        diam_expr: float | str,
        entry_ch_expr: float | str | None = None,
        exit_ch_expr: float | str | None = None,
        through: bool = True,
        targets: Sequence[str] | None = None,
        name_prefix: str = "CirBore",
    ) -> list[str]:
        plane, _ext_dir, _sgn = _AXIS_TO_PLANE[axis_dir]
        w_entry = {"XY": z_expr, "XZ": y_expr, "YZ": x_expr}[plane]
        u, v = world_to_plane_uv(plane, x_expr, y_expr, z_expr)
        return self.bore_expr(
            axis_dir, w_entry, depth_expr,
            lambda b: b.sketch_circle((u, v), diam_expr),
            entry_ch_expr=entry_ch_expr, exit_ch_expr=exit_ch_expr,
            through=through, targets=targets, name_prefix=name_prefix,
        )

    def countersink_expr(
        self,
        axis_dir: str,
        x_expr: float | str,
        y_expr: float | str,
        z_expr: float | str,
        d_clear_expr: float | str,
        d_head_expr: float | str,
        targets: Sequence[str] | None = None,
        name_prefix: str = "Csk",
    ) -> str:
        plane, ext_dir, sgn = _AXIS_TO_PLANE[axis_dir]
        opp_dir = "negative" if ext_dir == "positive" else "positive"
        w_entry = {"XY": z_expr, "XZ": y_expr, "YZ": x_expr}[plane]
        u, v = world_to_plane_uv(plane, x_expr, y_expr, z_expr)
        csk_depth = f"(({expr_str(d_head_expr)}) - ({expr_str(d_clear_expr)})) / 2"
        p_bot = add_expr(w_entry, csk_depth) if sgn > 0 else sub_expr(w_entry, csk_depth)
        sk = self.sketch_create(name_prefix, plane, offset=p_bot)
        self.sketch_circle((u, v), expr_str(d_clear_expr))
        self.sketch_finish()
        return self.extrude(
            sk, add_expr(csk_depth, "1 mm"), operation="cut", direction=opp_dir,
            taper="45 deg", targets=targets, name=name_prefix,
        )

    def pattern_rect(
        self,
        features: Sequence[str],
        dir1: Sequence[float],
        count1: int | str,
        spacing1: float | str,
        dir2: Sequence[float] | None = None,
        count2: int | str | None = None,
        spacing2: float | str | None = None,
        name: str | None = None,
    ) -> str:
        fn = self._unique_feat(name, "Pat")
        params: dict[str, Any] = {
            "features": list(features),
            "dir1": _pt3(dir1),
            "count1": count1 if isinstance(count1, int) else str(count1),
            "spacing1": expr_str(spacing1),
            "name": fn,
        }
        if dir2 is not None and count2 is not None and spacing2 is not None:
            params["dir2"] = _pt3(dir2)
            params["count2"] = count2 if isinstance(count2, int) else str(count2)
            params["spacing2"] = expr_str(spacing2)
        self.cmd("solid.pattern.rectangular", **params)
        return fn

    def to_dict(self) -> dict[str, Any]:
        return {"commands": self.commands}

    def run_to_sc(
        self,
        out_sc: Path,
        script_path: Path | None = None,
        script_relative: bool = False,
        validation: str = "each_feature",
    ) -> dict[str, Any]:
        out_sc.parent.mkdir(parents=True, exist_ok=True)
        if script_path is None:
            script_path = out_sc.parent / f"._{out_sc.stem}.script.json"
            cleanup = True
        else:
            script_path.parent.mkdir(parents=True, exist_ok=True)
            cleanup = False
        script_path.write_text(json.dumps(self.to_dict(), indent=2), encoding="utf-8")
        cmd = [
            SOLIDCRAFT_CLI,
            "run",
            str(script_path),
            "--save",
            str(out_sc),
            "--validation",
            validation,
            "--quiet",
        ]
        if script_relative:
            cmd.append("--script-relative")
        proc = subprocess.run(cmd, capture_output=True, text=True)
        if cleanup and script_path.exists():
            script_path.unlink()
        if proc.returncode != 0:
            raise RuntimeError(
                f"solidcraft-cli failed for {out_sc.name} (rc={proc.returncode}):\n"
                f"STDOUT: {proc.stdout}\nSTDERR: {proc.stderr}"
            )
        return {"stdout": proc.stdout, "stderr": proc.stderr}
