#!/usr/bin/env python3
"""Generate clean, origin-centered AC1014 DXF profiles for 30- and 40-series extrusions."""
import math
import os
from dataclasses import dataclass

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DXF_ROOT = os.path.join(ROOT, "dxf_profiles")
ARC_BULGE = math.tan(math.pi / 8.0)  # 90-degree CCW arc


@dataclass(frozen=True)
class SeriesSpec:
    name: str
    pitch: float
    r_corner: float
    w_mouth: float
    d_lip: float
    w_inner: float
    d_chamfer_start: float
    w_floor: float
    d_total: float
    bore_radius: float
    inner_hollow_size: float
    inner_hollow_radius: float = 2.0


SERIES_3030 = SeriesSpec(
    name="3030",
    pitch=30.0,
    r_corner=1.5,
    w_mouth=4.1,
    d_lip=2.0,
    w_inner=8.2,
    d_chamfer_start=4.5,
    w_floor=3.7,
    d_total=9.0,
    bore_radius=3.4,
    inner_hollow_size=12.0,
)

SERIES_4040 = SeriesSpec(
    name="4040",
    pitch=40.0,
    r_corner=2.0,
    w_mouth=5.1,
    d_lip=2.5,
    w_inner=10.2,
    d_chamfer_start=6.5,
    w_floor=4.7,
    d_total=12.0,
    bore_radius=5.1,
    inner_hollow_size=16.0,
)

PROFILES = [
    (SERIES_3030, "3030", 1, 1),
    (SERIES_3030, "3060", 2, 1),
    (SERIES_3030, "3090", 3, 1),
    (SERIES_3030, "6060", 2, 2),
    (SERIES_4040, "4040", 1, 1),
    (SERIES_4040, "4080", 2, 1),
    (SERIES_4040, "40120", 3, 1),
    (SERIES_4040, "8080", 2, 2),
]


def _slot_detour(spec: SeriesSpec) -> list[tuple[float, float]]:
    """Local (u, d) coordinates for one T-slot along a face (u along edge, d inward)."""
    return [
        (-spec.w_mouth, 0.0),
        (-spec.w_mouth, spec.d_lip),
        (-spec.w_inner, spec.d_lip),
        (-spec.w_inner, spec.d_chamfer_start),
        (-spec.w_floor, spec.d_total),
        (spec.w_floor, spec.d_total),
        (spec.w_inner, spec.d_chamfer_start),
        (spec.w_inner, spec.d_lip),
        (spec.w_mouth, spec.d_lip),
        (spec.w_mouth, 0.0),
    ]


def build_outer_vertices(spec: SeriesSpec, nx: int, ny: int) -> list[tuple[float, float, float]]:
    """Return CCW (x, y, bulge) vertices for the closed outer extrusion contour."""
    w = nx * spec.pitch
    h = ny * spec.pitch
    hw = w / 2.0
    hh = h / 2.0
    rc = spec.r_corner
    detour = _slot_detour(spec)

    verts: list[tuple[float, float, float]] = []

    # 1. Bottom edge (y = -hh), left -> right, inward is +y
    verts.append((-hw + rc, -hh, 0.0))
    for i in range(nx):
        cx = -hw + (i + 0.5) * spec.pitch
        for u, d in detour:
            verts.append((cx + u, -hh + d, 0.0))
    verts.append((hw - rc, -hh, ARC_BULGE))

    # 2. Right edge (x = +hw), bottom -> top, inward is -x
    verts.append((hw, -hh + rc, 0.0))
    for j in range(ny):
        cy = -hh + (j + 0.5) * spec.pitch
        for u, d in detour:
            verts.append((hw - d, cy + u, 0.0))
    verts.append((hw, hh - rc, ARC_BULGE))

    # 3. Top edge (y = +hh), right -> left, inward is -y
    verts.append((hw - rc, hh, 0.0))
    for i in range(nx - 1, -1, -1):
        cx = -hw + (i + 0.5) * spec.pitch
        for u, d in detour:
            verts.append((cx - u, hh - d, 0.0))
    verts.append((-hw + rc, hh, ARC_BULGE))

    # 4. Left edge (x = -hw), top -> bottom, inward is +x
    verts.append((-hw, hh - rc, 0.0))
    for j in range(ny - 1, -1, -1):
        cy = -hh + (j + 0.5) * spec.pitch
        for u, d in detour:
            verts.append((-hw + d, cy - u, 0.0))
    verts.append((-hw, -hh + rc, ARC_BULGE))

    return verts


def build_inner_hollow_vertices(size: float, r_fillet: float) -> list[tuple[float, float, float]]:
    """Return CCW (x, y, bulge) vertices for a centered square hollow with corner fillets."""
    hs = size / 2.0
    rf = r_fillet
    return [
        (-hs + rf, -hs, 0.0),
        (hs - rf, -hs, ARC_BULGE),
        (hs, -hs + rf, 0.0),
        (hs, hs - rf, ARC_BULGE),
        (hs - rf, hs, 0.0),
        (-hs + rf, hs, ARC_BULGE),
        (-hs, hs - rf, 0.0),
        (-hs, -hs + rf, ARC_BULGE),
    ]


def _lwpolyline_lines(handle: int, verts: list[tuple[float, float, float]]) -> list[str]:
    lines = [
        "0", "LWPOLYLINE",
        "5", f"{handle:X}",
        "100", "AcDbEntity",
        "8", "0",
        "100", "AcDbPolyline",
        "90", str(len(verts)),
        "70", "1",
        "43", "0.0",
    ]
    for x, y, bulge in verts:
        lines.extend(["10", f"{x:.6f}", "20", f"{y:.6f}"])
        if bulge != 0.0:
            lines.extend(["42", f"{bulge:.12f}"])
    return lines


def _circle_lines(handle: int, cx: float, cy: float, radius: float) -> list[str]:
    return [
        "0", "CIRCLE",
        "5", f"{handle:X}",
        "100", "AcDbEntity",
        "8", "0",
        "100", "AcDbCircle",
        "10", f"{cx:.6f}",
        "20", f"{cy:.6f}",
        "30", "0.0",
        "40", f"{radius:.6f}",
    ]


def render_dxf(spec: SeriesSpec, nx: int, ny: int) -> str:
    """Render a complete AC1014 DXF string for an nx x ny profile."""
    lines = [
        "0", "SECTION",
        "2", "HEADER",
        "9", "$INSUNITS",
        "70", "4",
        "9", "$ACADVER",
        "1", "AC1014",
        "9", "$HANDSEED",
        "5", "FFFF",
        "0", "ENDSEC",
        "0", "SECTION",
        "2", "TABLES",
        "0", "TABLE", "2", "VPORT", "5", "8", "100", "AcDbSymbolTable", "0", "ENDTAB",
        "0", "TABLE", "2", "LTYPE", "5", "5", "100", "AcDbSymbolTable",
        "0", "LTYPE", "5", "14", "100", "AcDbSymbolTableRecord", "100", "AcDbLinetypeTableRecord", "2", "BYBLOCK", "70", "0",
        "0", "LTYPE", "5", "15", "100", "AcDbSymbolTableRecord", "100", "AcDbLinetypeTableRecord", "2", "BYLAYER", "70", "0",
        "0", "ENDTAB",
        "0", "TABLE", "2", "LAYER", "5", "2", "100", "AcDbSymbolTable", "70", "1",
        "0", "LAYER", "5", "50", "100", "AcDbSymbolTableRecord", "100", "AcDbLayerTableRecord", "2", "0", "70", "0", "62", "7", "6", "CONTINUOUS",
        "0", "ENDTAB",
        "0", "TABLE", "2", "STYLE", "5", "3", "100", "AcDbSymbolTable", "70", "1",
        "0", "STYLE", "5", "11", "100", "AcDbSymbolTableRecord", "100", "AcDbTextStyleTableRecord", "2", "STANDARD", "70", "0",
        "0", "ENDTAB",
        "0", "TABLE", "2", "VIEW", "5", "6", "100", "AcDbSymbolTable", "70", "0", "0", "ENDTAB",
        "0", "TABLE", "2", "UCS", "5", "7", "100", "AcDbSymbolTable", "70", "0", "0", "ENDTAB",
        "0", "TABLE", "2", "APPID", "5", "9", "100", "AcDbSymbolTable", "70", "1",
        "0", "APPID", "5", "12", "100", "AcDbSymbolTableRecord", "100", "AcDbRegAppTableRecord", "2", "ACAD", "70", "0",
        "0", "ENDTAB",
        "0", "TABLE", "2", "DIMSTYLE", "5", "A", "100", "AcDbSymbolTable", "70", "0", "0", "ENDTAB",
        "0", "TABLE", "2", "BLOCK_RECORD", "5", "1", "100", "AcDbSymbolTable", "70", "2",
        "0", "BLOCK_RECORD", "5", "1F", "100", "AcDbSymbolTableRecord", "100", "AcDbBlockTableRecord", "2", "*MODEL_SPACE",
        "0", "BLOCK_RECORD", "5", "1B", "100", "AcDbSymbolTableRecord", "100", "AcDbBlockTableRecord", "2", "*PAPER_SPACE",
        "0", "ENDTAB",
        "0", "ENDSEC",
        "0", "SECTION",
        "2", "BLOCKS",
        "0", "BLOCK", "5", "20", "100", "AcDbEntity", "100", "AcDbBlockBegin", "2", "*MODEL_SPACE",
        "0", "ENDBLK", "5", "21", "100", "AcDbEntity", "100", "AcDbBlockEnd",
        "0", "BLOCK", "5", "1C", "100", "AcDbEntity", "100", "AcDbBlockBegin", "2", "*PAPER_SPACE",
        "0", "ENDBLK", "5", "1D", "100", "AcDbEntity", "100", "AcDbBlockEnd",
        "0", "ENDSEC",
        "0", "SECTION",
        "2", "ENTITIES",
    ]

    handle = 0x100
    lines.extend(_lwpolyline_lines(handle, build_outer_vertices(spec, nx, ny)))
    handle += 1

    hw = (nx * spec.pitch) / 2.0
    hh = (ny * spec.pitch) / 2.0
    for j in range(ny):
        cy = -hh + (j + 0.5) * spec.pitch
        for i in range(nx):
            cx = -hw + (i + 0.5) * spec.pitch
            lines.extend(_circle_lines(handle, cx, cy, spec.bore_radius))
            handle += 1

    if nx >= 2 and ny >= 2:
        hollow = build_inner_hollow_vertices(spec.inner_hollow_size, spec.inner_hollow_radius)
        lines.extend(_lwpolyline_lines(handle, hollow))
        handle += 1

    lines.extend([
        "0", "ENDSEC",
        "0", "SECTION",
        "2", "OBJECTS",
        "0", "DICTIONARY", "5", "C", "100", "AcDbDictionary", "3", "ACAD_GROUP", "350", "D",
        "0", "DICTIONARY", "5", "D", "100", "AcDbDictionary",
        "0", "ENDSEC",
        "0", "EOF",
    ])
    return "\n".join(lines) + "\n"


def main():
    for spec, name, nx, ny in PROFILES:
        out_dir = os.path.join(DXF_ROOT, spec.name)
        os.makedirs(out_dir, exist_ok=True)
        out_path = os.path.join(out_dir, f"{name}.dxf")
        with open(out_path, "w", encoding="utf-8", newline="\n") as f:
            f.write(render_dxf(spec, nx, ny))
        print("generated:", os.path.relpath(out_path, ROOT))


if __name__ == "__main__":
    main()
