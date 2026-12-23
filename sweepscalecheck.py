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


def sweep_scale_factors(wsi_path, geojson_path, out_png,
                         candidates=(4, 16), thumb_max_dim=2048):
    slide = openslide.OpenSlide(wsi_path)
    thumb = slide.get_thumbnail((thumb_max_dim, thumb_max_dim)).convert("RGB")
    tw, th = thumb.size
    sw, sh = slide.dimensions
    scale_x = tw / sw
    scale_y = th / sh

    draw = ImageDraw.Draw(thumb)
    polygons = extract_polygons_from_geojson(geojson_path)

    colors = {1: (255, 0, 0), 2: (0, 255, 0), 4: (0, 128, 255),
              8: (255, 165, 0), 16: (255, 0, 255)}

    for factor in candidates:
        color = colors.get(factor, (255, 255, 0))
        for poly in polygons:
            scaled = poly * factor
            pts = [(x * scale_x, y * scale_y) for x, y in scaled]
            draw.line(pts + [pts[0]], fill=color, width=4)
        print(f"factor={factor}: drawn in {color}")

    thumb.save(out_png)
    print(f"Saved multi-candidate overlay to {out_png}")
    print("Look for which color outline actually lands on tissue.")


if __name__ == "__main__":
    WSI_PATH = "/N/project/prostate_cancer_ai/Histopathology_Dataset/IUSM_Prostate_760//S21-29905_A7.tif"
    GEOJSON_PATH = "/N/project/prostate_cancer_ai/Histopathology_Dataset/IUSM_Prostate_760/Annotations/S21-29905_A7.geojson"
    OUT_PNG = "S21-29905_A7_scale_sweep.png"
    sweep_scale_factors(WSI_PATH, GEOJSON_PATH, OUT_PNG)
