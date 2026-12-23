import json
import numpy as np
import openslide
from PIL import Image, ImageDraw

Image.MAX_IMAGE_PIXELS = None


def extract_polygons_from_geojson(geojson_path):
    with open(geojson_path, 'r') as f:
        data = json.load(f)
    polygons = []
    for feature in data.get('features', []):
        geom_type = feature['geometry']['type']
        coords = feature['geometry']['coordinates']
        if geom_type == 'Polygon':
            polygons.append(np.array(coords[0], dtype=np.float32))
        elif geom_type == 'MultiPolygon':
            for poly_coords in coords:
                polygons.append(np.array(poly_coords[0], dtype=np.float32))
    return polygons


def render_overlay(wsi_path, geojson_path, out_png, thumb_max_dim=2048,
                    bbox_slide_coords=None):
    """
    bbox_slide_coords: optional (x_min, y_min, x_max, y_max) in FULL-RES
    slide pixel coords, to also draw the tile-grid bbox you checked for
    edge scores, so you can see both the polygon and the checked region
    on the same image.
    """
    slide = openslide.OpenSlide(wsi_path)
    bounds_x = int(slide.properties.get('openslide.bounds-x', 0))
    bounds_y = int(slide.properties.get('openslide.bounds-y', 0))

    thumb = slide.get_thumbnail((thumb_max_dim, thumb_max_dim))
    thumb = thumb.convert("RGB")
    tw, th = thumb.size
    sw, sh = slide.dimensions
    scale_x = tw / sw
    scale_y = th / sh

    draw = ImageDraw.Draw(thumb)

    polygons = extract_polygons_from_geojson(geojson_path)
    print(f"Drawing {len(polygons)} polygon(s) on a {tw}x{th} thumbnail "
          f"(slide dims {sw}x{sh}, bounds offset {bounds_x},{bounds_y})")

    for poly in polygons:
        pts = [((x) * scale_x, (y) * scale_y) for x, y in poly]
        draw.line(pts + [pts[0]], fill=(255, 0, 0), width=4)

    if bbox_slide_coords is not None:
        x_min, y_min, x_max, y_max = bbox_slide_coords
        rect = [x_min * scale_x, y_min * scale_y, x_max * scale_x, y_max * scale_y]
        draw.rectangle(rect, outline=(0, 255, 0), width=4)
        print(f"Drawing checked bbox in green: slide coords {bbox_slide_coords}")

    thumb.save(out_png)
    print(f"Saved overlay to {out_png}")


if __name__ == "__main__":
    WSI_PATH = "/N/project/prostate_cancer_ai/Histopathology_Dataset/IUSM_Prostate_760/SN21-4694_A4.tif"
    GEOJSON_PATH = "/N/project/prostate_cancer_ai/Histopathology_Dataset/IUSM_Prostate_760/Annotations/SN21-4694_A4.geojson"
    OUT_PNG = "SN21-4694_A4_overlay.png"

    # optional: convert the tile-grid bbox you checked back to full-res slide
    # pixel coords so it's drawn too. From your edge-score check:
    #   level=16, tile_size=448, col 10-21, row 2-16
    # scale_factor = 2 ** ((dz.level_count - 1) - level)  -- get this from dz
    # x_min = col_min * tile_size * scale_factor + bounds_x, etc.
    # Fill in scale_factor once you know dz.level_count for this slide, or
    # just leave bbox_slide_coords=None to only draw the polygon.

    render_overlay(WSI_PATH, GEOJSON_PATH, OUT_PNG, bbox_slide_coords=None)
