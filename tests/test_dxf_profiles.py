import math
import os
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DXF_ROOT = os.path.join(ROOT, "dxf_profiles")


def _parse_dxf_pairs(path: str) -> list[tuple[int, str]]:
    with open(path, "r", encoding="utf-8") as f:
        lines = [line.rstrip("\r\n") for line in f]
    return [(int(lines[i].strip()), lines[i + 1].strip()) for i in range(0, len(lines) - 1, 2)]


def _parse_entities(pairs: list[tuple[int, str]]):
    header = {}
    polylines = []
    circles = []

    section = None
    in_entities = False
    i = 0
    while i < len(pairs):
        code, val = pairs[i]
        if code == 0 and val == "SECTION" and i + 1 < len(pairs) and pairs[i + 1][0] == 2:
            section = pairs[i + 1][1]
            in_entities = (section == "ENTITIES")
            i += 2
            continue
        if code == 0 and val == "ENDSEC":
            section = None
            in_entities = False
            i += 1
            continue

        if section == "HEADER" and code == 9 and i + 1 < len(pairs):
            header[val] = pairs[i + 1][1]
            i += 2
            continue

        if in_entities and code == 0 and val == "LWPOLYLINE":
            poly = {"count": 0, "flags": 0, "verts": []}
            i += 1
            cur_x = None
            while i < len(pairs) and pairs[i][0] != 0:
                c, v = pairs[i]
                if c == 90:
                    poly["count"] = int(v)
                elif c == 70:
                    poly["flags"] = int(v)
                elif c == 10:
                    cur_x = float(v)
                elif c == 20 and cur_x is not None:
                    poly["verts"].append((cur_x, float(v)))
                    cur_x = None
                i += 1
            polylines.append(poly)
            continue

        if in_entities and code == 0 and val == "CIRCLE":
            circ = {"x": 0.0, "y": 0.0, "r": 0.0}
            i += 1
            while i < len(pairs) and pairs[i][0] != 0:
                c, v = pairs[i]
                if c == 10:
                    circ["x"] = float(v)
                elif c == 20:
                    circ["y"] = float(v)
                elif c == 40:
                    circ["r"] = float(v)
                i += 1
            circles.append(circ)
            continue

        i += 1

    return header, polylines, circles


def _signed_area(verts: list[tuple[float, float]]) -> float:
    n = len(verts)
    area = 0.0
    for idx in range(n):
        x1, y1 = verts[idx]
        x2, y2 = verts[(idx + 1) % n]
        area += x1 * y2 - x2 * y1
    return 0.5 * area


def _segments_intersect(a, b, c, d) -> bool:
    def ccw(p1, p2, p3):
        return (p3[1] - p1[1]) * (p2[0] - p1[0]) - (p2[1] - p1[1]) * (p3[0] - p1[0])

    d1 = ccw(a, b, c)
    d2 = ccw(a, b, d)
    d3 = ccw(c, d, a)
    d4 = ccw(c, d, b)
    if ((d1 > 0 and d2 < 0) or (d1 < 0 and d2 > 0)) and ((d3 > 0 and d4 < 0) or (d3 < 0 and d4 > 0)):
        return True
    return False


class TestDxfProfiles(unittest.TestCase):
    SPECS = [
        ("3030", "3030", 30.0, 1, 1, 3.4, False),
        ("3030", "3060", 30.0, 2, 1, 3.4, False),
        ("3030", "3090", 30.0, 3, 1, 3.4, False),
        ("3030", "6060", 30.0, 2, 2, 3.4, True),
        ("4040", "4040", 40.0, 1, 1, 5.1, False),
        ("4040", "4080", 40.0, 2, 1, 5.1, False),
        ("4040", "40120", 40.0, 3, 1, 5.1, False),
        ("4040", "8080", 40.0, 2, 2, 5.1, True),
    ]

    def test_generated_profiles_geometry_and_headers(self):
        for series, name, pitch, nx, ny, bore_r, has_hollow in self.SPECS:
            with self.subTest(series=series, profile=name):
                path = os.path.join(DXF_ROOT, series, f"{name}.dxf")
                self.assertTrue(os.path.isfile(path), path)
                header, polylines, circles = _parse_entities(_parse_dxf_pairs(path))

                self.assertEqual(header.get("$ACADVER"), "AC1014")
                self.assertEqual(header.get("$INSUNITS"), "4")

                expected_polys = 2 if has_hollow else 1
                self.assertEqual(len(polylines), expected_polys)

                outer = polylines[0]
                self.assertEqual(outer["flags"], 1)
                self.assertEqual(outer["count"], len(outer["verts"]))
                self.assertGreater(_signed_area(outer["verts"]), 0.0)

                xs = [p[0] for p in outer["verts"]]
                ys = [p[1] for p in outer["verts"]]
                w = nx * pitch
                h = ny * pitch
                self.assertAlmostEqual(min(xs), -w / 2.0, places=5)
                self.assertAlmostEqual(max(xs), w / 2.0, places=5)
                self.assertAlmostEqual(min(ys), -h / 2.0, places=5)
                self.assertAlmostEqual(max(ys), h / 2.0, places=5)

                # Non-self-intersection check across non-adjacent outer edges
                n = len(outer["verts"])
                for i in range(n):
                    a, b = outer["verts"][i], outer["verts"][(i + 1) % n]
                    for j in range(i + 2, n):
                        if i == 0 and j == n - 1:
                            continue
                        c, d = outer["verts"][j], outer["verts"][(j + 1) % n]
                        self.assertFalse(_segments_intersect(a, b, c, d), f"edges {i} and {j} intersect")

                # Check bores
                self.assertEqual(len(circles), nx * ny)
                expected_centers = sorted(
                    (round(-w / 2.0 + (i + 0.5) * pitch, 6), round(-h / 2.0 + (j + 0.5) * pitch, 6))
                    for j in range(ny)
                    for i in range(nx)
                )
                actual_centers = sorted((round(c["x"], 6), round(c["y"], 6)) for c in circles)
                self.assertEqual(actual_centers, expected_centers)
                for c in circles:
                    self.assertAlmostEqual(c["r"], bore_r, places=5)
                    for vx, vy in outer["verts"]:
                        dist = math.hypot(vx - c["x"], vy - c["y"])
                        self.assertGreater(dist, bore_r + 1.5)

                if has_hollow:
                    hollow = polylines[1]
                    self.assertEqual(hollow["flags"], 1)
                    self.assertEqual(hollow["count"], len(hollow["verts"]))
                    hxs = [p[0] for p in hollow["verts"]]
                    hys = [p[1] for p in hollow["verts"]]
                    self.assertAlmostEqual((min(hxs) + max(hxs)) / 2.0, 0.0, places=5)
                    self.assertAlmostEqual((min(hys) + max(hys)) / 2.0, 0.0, places=5)


if __name__ == "__main__":
    unittest.main()
