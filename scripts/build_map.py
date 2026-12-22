"""Draws the light Bucharest map behind the stations into dashboard/index.html.

Run by hand when the outline should change; not part of the hourly refresh.
Needs: pip install pyarrow shapely
Shapes: Overture Maps, read anonymously from its public bucket.
"""
import math
import pathlib
import re

import pyarrow.compute as pc
import pyarrow.dataset as ds
import pyarrow.fs as fs
from shapely import transform as reproject, wkb
from shapely.geometry import box
from shapely.ops import linemerge, unary_union

RELEASE = "2026-12-16.0"
WEST, EAST, SOUTH, NORTH = 25.945, 26.235, 44.328, 44.548
WIDTH = 400
SCALE = WIDTH / ((EAST - WEST) * math.cos(math.radians((SOUTH + NORTH) / 2)))  # units per degree of latitude
HEIGHT = round((NORTH - SOUTH) * SCALE)
PAGE = pathlib.Path(__file__).resolve().parent.parent / "dashboard" / "index.html"


def read(theme, kind, keep, columns):
    s3 = fs.S3FileSystem(anonymous=True, region="us-west-2")
    data = ds.dataset(f"overturemaps-us-west-2/release/{RELEASE}/theme={theme}/type={kind}/", filesystem=s3, format="parquet")
    b = lambda k: pc.field("bbox", k)
    near = (b("xmin") < EAST) & (b("xmax") > WEST) & (b("ymin") < NORTH) & (b("ymax") > SOUTH)
    rows = data.to_table(columns=columns + ["geometry"], filter=near & keep).to_pylist()
    return [(r, wkb.loads(r["geometry"])) for r in rows]


def project(shape):
    return reproject(shape, lambda x, y: ((x - WEST) / (EAST - WEST) * WIDTH, (NORTH - y) * SCALE), interleaved=False)


def path(shape, tolerance, smallest=0):
    parts = getattr(shape.simplify(tolerance), "geoms", None) or [shape.simplify(tolerance)]
    out = []
    for part in parts:
        if part.is_empty or (part.area if part.geom_type == "Polygon" else part.length) < smallest:
            continue
        for ring in [part.exterior] if part.geom_type == "Polygon" else [part]:
            points = " ".join(f"{x:.1f} {y:.1f}" for x, y in ring.coords)
            out.append("M" + points + ("Z" if part.geom_type == "Polygon" else ""))
    return "".join(out)


def main():
    frame = box(0, 0, WIDTH, HEIGHT)
    areas = read("divisions", "division_area", pc.field("subtype").isin(["region", "locality"]) & (pc.field("class") == "land"), ["names", "subtype"])
    label = lambda r: (r["names"] or {}).get("primary") or ""
    city = project(next(g for r, g in areas if r["subtype"] == "region" and label(r) == "București"))
    sectors = [project(g) for r, g in areas if re.fullmatch(r"Sector [1-6]", label(r))]
    assert len(sectors) == 6, len(sectors)
    inner = unary_union([s.boundary for s in sectors]).difference(city.boundary.buffer(1))
    water = [project(g) for _, g in read("base", "water", pc.field("subtype").isin(["lake", "river", "water", "reservoir"]), ["subtype"])]
    lakes = unary_union([g.buffer(0) for g in water if "Polygon" in g.geom_type]).intersection(frame)
    roads = [project(g) for _, g in read("transportation", "segment", pc.field("class").isin(["motorway", "trunk", "primary"]), ["class"])]
    lines = unary_union([g.simplify(0.5) for g in roads]).intersection(frame)
    # Dual carriageways run side by side: draw one line where they are closer than about a pixel.
    merged, kept = linemerge(lines), []
    drawn = box(0, 0, 0, 0)
    for line in sorted(merged.geoms, key=lambda g: -g.length):
        rest = line.difference(drawn)
        for piece in getattr(rest, "geoms", [rest]):
            if piece.geom_type == "LineString" and piece.length > 3:
                kept.append(piece)
        drawn = drawn.union(line.buffer(1.6))
    road = "".join(path(k, 0.6) for k in kept)
    layer = "\n".join([
        f'<path class="city" d="{path(city, 0.5)}"/>',
        f'<path class="water" d="{path(lakes, 0.3, 1.5)}"/>',
        f'<path class="road" d="{road}"/>',
        f'<path class="sector" d="{path(linemerge(inner), 0.5, 4)}"/>',
    ])
    svg = (f'<!-- map:start, drawn by scripts/build_map.py -->\n<svg id="map" viewBox="0 0 {WIDTH} {HEIGHT}" data-west="{WEST}" data-east="{EAST}" '
           f'data-north="{NORTH}" data-scale="{SCALE:.3f}" role="group" aria-label="Map of Bucharest with the stations; choose one">\n'
           f'<g class="base" aria-hidden="true">\n{layer}\n</g>\n<g id="marks"></g></svg>\n<!-- map:end -->')
    page = PAGE.read_text()
    page, n = re.subn(r"<!-- map:start.*?<!-- map:end -->", lambda _: svg, page, flags=re.S)
    assert n == 1
    PAGE.write_text(page)
    print(f"{len(layer) / 1024:.0f} KB, {WIDTH} x {HEIGHT}")


if __name__ == "__main__":
    main()
