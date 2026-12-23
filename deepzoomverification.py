import numpy as np
from PIL import Image, ImageFilter, ImageStat
import openslide
from openslide.deepzoom import DeepZoomGenerator

Image.MAX_IMAGE_PIXELS = None


def check_edge_scores_in_bbox(wsi_path, level, tile_size,
                               col_min, col_max, row_min, row_max,
                               threshold=15):
    """
    Replays the exact edge/background check the extractor used, for every
    (col,row) tile inside the polygon's bounding box, at the same DeepZoom
    level the extractor actually saved to. This tells you WHY each tile in
    that region was or wasn't saved:
      - edge <= threshold          -> rejected by background_t
      - w != tile_size or h != tile_size -> rejected as a partial/boundary tile
      - both fine                  -> should have been saved; if it's still
                                       missing on disk, something else broke
                                       (crashed job, race condition, etc.)
    """
    slide = openslide.OpenSlide(wsi_path)
    dz = DeepZoomGenerator(slide, tile_size=tile_size, overlap=0, limit_bounds=True)

    rows_out = []
    for row in range(row_min, row_max + 1):
        for col in range(col_min, col_max + 1):
            try:
                tile = dz.get_tile(level, (col, row))
            except Exception as e:
                rows_out.append(dict(col=col, row=row, edge=None,
                                      size=None, reason=f"ERROR: {e}"))
                continue

            w, h = tile.size
            edge_img = tile.filter(ImageFilter.FIND_EDGES)
            edge_val = np.mean(ImageStat.Stat(edge_img).sum) / (tile_size ** 2)

            size_ok = (w == tile_size and h == tile_size)
            edge_ok = edge_val > threshold

            if not size_ok:
                reason = "REJECTED: partial/boundary tile"
            elif not edge_ok:
                reason = "REJECTED: below background_t"
            else:
                reason = "PASSED: should have been saved"

            rows_out.append(dict(col=col, row=row, edge=round(edge_val, 2),
                                  size=(w, h), reason=reason))
    return rows_out


def summarize(rows):
    total = len(rows)
    below_thresh = sum(1 for r in rows if r["reason"] == "REJECTED: below background_t")
    boundary = sum(1 for r in rows if r["reason"] == "REJECTED: partial/boundary tile")
    passed = sum(1 for r in rows if r["reason"] == "PASSED: should have been saved")
    errors = sum(1 for r in rows if r["reason"].startswith("ERROR"))

    print(f"Total tiles checked in bbox: {total}")
    print(f"  Rejected by background_t: {below_thresh}")
    print(f"  Rejected as boundary/partial: {boundary}")
    print(f"  Passed (should exist as saved patches): {passed}")
    print(f"  Errors: {errors}")

    edge_vals = [r["edge"] for r in rows if r["edge"] is not None]
    if edge_vals:
        print(f"  edge score range: min={min(edge_vals):.2f} "
              f"max={max(edge_vals):.2f} mean={np.mean(edge_vals):.2f}")
        # how close to the threshold the rejected ones were
        near_miss = [e for e in edge_vals if 10 <= e <= 15]
        print(f"  edge scores in 10-15 range (near-miss, threshold-sensitive): {len(near_miss)}")


if __name__ == "__main__":
    # fill in for a failing slide, e.g. S21-39903_C3
    WSI_PATH = "/N/project/prostate_cancer_ai/Histopathology_Dataset/IUSM_Prostate_760/S21-39903_C3.tif"
    LEVEL = 16
    TILE_SIZE = 448
    # from the earlier diagnostic: poly maps to x[11.0,20.8] y[3.3,15.3]
    rows = check_edge_scores_in_bbox(WSI_PATH, LEVEL, TILE_SIZE,
                                      col_min=10, col_max=21,
                                      row_min=2, row_max=16,
                                      threshold=15)
    summarize(rows)
