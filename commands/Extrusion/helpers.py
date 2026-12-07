"""Pure Python helpers for the Aluminum Extrusion command (no adsk dependency)."""
import math
import os


def list_series(dxf_parent_dir: str) -> list[str]:
    """Return sorted series directory names that contain at least one .dxf file."""
    if not os.path.isdir(dxf_parent_dir):
        return []
    out = []
    for entry in sorted(os.listdir(dxf_parent_dir)):
        sdir = os.path.join(dxf_parent_dir, entry)
        if os.path.isdir(sdir) and any(f.lower().endswith('.dxf') for f in os.listdir(sdir)):
            out.append(entry)
    return out


def list_profiles(dxf_parent_dir: str, series: str) -> list[str]:
    """Return sorted DXF profile names (without extension) for a series."""
    series_dir = os.path.join(dxf_parent_dir, series)
    if not os.path.isdir(series_dir):
        return []
    return sorted(
        os.path.splitext(f)[0]
        for f in os.listdir(series_dir)
        if f.lower().endswith('.dxf')
    )


def component_name(series: str, profile: str, length_cm: float) -> str:
    """Format component name with length converted from Fusion cm to mm."""
    return f"{series}_{profile}_{round(length_cm * 10)}"


def is_valid_length(length_cm: float) -> bool:
    """Return True if length_cm is a finite positive number (not bool)."""
    return (
        isinstance(length_cm, (int, float))
        and not isinstance(length_cm, bool)
        and math.isfinite(length_cm)
        and length_cm > 0
    )


def select_outer_profile(profiles):
    """Return the profile with the largest area (outer extrusion wall)."""
    count = getattr(profiles, 'count', 0)
    if count <= 0:
        return None
    best = profiles.item(0)
    best_area = -1.0
    for idx in range(count):
        prof = profiles.item(idx)
        try:
            area = float(prof.areaProperties().area)
        except Exception:
            area = -1.0
        if area > best_area:
            best_area = area
            best = prof
    return best
