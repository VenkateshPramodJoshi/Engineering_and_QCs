import os
import glob
import json  # noqa: F401 (already imported, kept for clarity - used to dump the lookup)
import numpy as np
import cv2
import openslide

CANDIDATE_FACTORS = [1, 2, 4, 8, 16]
THUMB_MAX_DIM = 2048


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


def build_tissue_mask(thumb_rgb):
    """
    Tissue is stained (has color/saturation); background is white/near-white.
    Using HSV saturation is more robust than plain luminance since it isn't
    thrown off by lighting/shading gradients in the background.
    """
    hsv = cv2.cvtColor(np.array(thumb_rgb), cv2.COLOR_RGB2HSV)
    sat = hsv[:, :, 1]
    _, mask = cv2.threshold(sat, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    # clean up small speckle noise (dust, marker dots, etc.)
    kernel = np.ones((5, 5), np.uint8)
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel)
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel)
    return mask  # 0/255, same size as thumbnail


def score_factor(polygons, factor, scale_x, scale_y, tissue_mask):
    h, w = tissue_mask.shape
    poly_mask = np.zeros((h, w), dtype=np.uint8)
    total_poly_px = 0
    for poly in polygons:
        pts = (poly * factor) * np.array([scale_x, scale_y])
        pts = np.round(pts).astype(np.int32).reshape((-1, 1, 2))
        cv2.fillPoly(poly_mask, [pts], color=1)
    total_poly_px = int(poly_mask.sum())
    if total_poly_px == 0:
        return 0.0, 0
    overlap_px = int(np.logical_and(poly_mask > 0, tissue_mask > 0).sum())
    return overlap_px / total_poly_px, total_poly_px


def find_best_factor(wsi_path, geojson_path, candidates=CANDIDATE_FACTORS):
    slide = openslide.OpenSlide(wsi_path)
    thumb = slide.get_thumbnail((THUMB_MAX_DIM, THUMB_MAX_DIM)).convert("RGB")
    tw, th = thumb.size
    sw, sh = slide.dimensions
    scale_x = tw / sw
    scale_y = th / sh

    tissue_mask = build_tissue_mask(thumb)
    polygons = extract_polygons_from_geojson(geojson_path)
    if not polygons:
        return None

    scores = {}
    for factor in candidates:
        overlap_frac, poly_px = score_factor(polygons, factor, scale_x, scale_y, tissue_mask)
        scores[factor] = overlap_frac

    best_factor = max(scores, key=scores.get)
    return best_factor, scores


def batch_scan(wsi_dir, geojson_dir, wsi_exts=("*.svs", "*.tif")):
    wsi_files = []
    for ext in wsi_exts:
        wsi_files += glob.glob(os.path.join(wsi_dir, ext))

    print(f"Scanning {len(wsi_files)} slides for the correct annotation scale factor...\n")
    results = []
    for wsi_path in sorted(wsi_files):
        base_name = os.path.splitext(os.path.basename(wsi_path))[0]
        geojson_path = os.path.join(geojson_dir, f"{base_name}.geojson")
        if not os.path.exists(geojson_path):
            continue
        try:
            best_factor, scores = find_best_factor(wsi_path, geojson_path)
        except Exception as e:
            print(f"[{base_name}] ERROR: {e}")
            continue

        best_score = scores[best_factor]
        flag = "" if best_score > 0.5 else "  <-- LOW CONFIDENCE, check manually"
        print(f"[{base_name}] best factor = {best_factor}x "
              f"(overlap={best_score:.2f}) | all: "
              f"{ {k: round(v,2) for k,v in scores.items()} }{flag}")
        results.append((base_name, best_factor, best_score, scores))

    print("\n" + "=" * 60)
    factor_counts = {}
    for _, bf, _, _ in results:
        factor_counts[bf] = factor_counts.get(bf, 0) + 1
    print("Summary of best factor across all slides:", factor_counts)
    low_conf = [r for r in results if r[2] <= 0.5]
    if low_conf:
        print(f"\n{len(low_conf)} slides had low-confidence matches (overlap <= 0.5) "
              f"even at the best-scoring factor - inspect these manually:")
        for r in low_conf:
            print(f"  {r[0]}")

    # Save slide_name -> best_factor lookup for the filter script to consume.
    lookup = {name: best_factor for name, best_factor, _, _ in results}
    lookup_path = os.path.join(os.getcwd(), "scale_factors.json")
    with open(lookup_path, "w") as f:
        json.dump(lookup, f, indent=2)
    print(f"\nSaved per-slide scale factor lookup to {lookup_path}")

    return results


if __name__ == "__main__":
    WSI_DIRECTORY = "/N/project/prostate_cancer_ai/Histopathology_Dataset/IUSM_Prostate_760"
    GEOJSON_DIRECTORY = "/N/project/prostate_cancer_ai/Histopathology_Dataset/IUSM_Prostate_760/Annotations"
    batch_scan(WSI_DIRECTORY, GEOJSON_DIRECTORY)
