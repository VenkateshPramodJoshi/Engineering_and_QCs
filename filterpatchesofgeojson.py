import os
import glob
import json
import numpy as np
import cv2
import shutil
import openslide
from openslide.deepzoom import DeepZoomGenerator

DEFAULT_SCALE_FACTOR = 4.0  # dominant factor found across the dataset (46/48 slides)


def load_scale_factors(lookup_path):
    if not os.path.exists(lookup_path):
        print(f"WARNING: scale factor lookup not found at {lookup_path}. "
              f"All slides will fall back to DEFAULT_SCALE_FACTOR={DEFAULT_SCALE_FACTOR}. "
              f"Run find_scale_factor_all_slides.py first to generate it.")
        return {}
    with open(lookup_path, 'r') as f:
        return json.load(f)


def extract_polygons_from_geojson(geojson_path, coord_scale_factor=1.0):
    """Parses GeoJSON and extracts exterior rings of Polygons and MultiPolygons,
    scaling raw coordinates up to true level-0 pixel space."""
    with open(geojson_path, 'r') as f:
        data = json.load(f)

    polygons = []
    for feature in data.get('features', []):
        geom_type = feature['geometry']['type']
        coords = feature['geometry']['coordinates']

        if geom_type == 'Polygon':
            polygons.append(np.array(coords[0], dtype=np.float32) * coord_scale_factor)
        elif geom_type == 'MultiPolygon':
            for poly_coords in coords:
                polygons.append(np.array(poly_coords[0], dtype=np.float32) * coord_scale_factor)

    return polygons


def process_single_wsi(wsi_path, geojson_path, patch_folder, output_folder,
                        tile_size=448, coord_scale_factor=1.0):
    patch_paths = glob.glob(os.path.join(patch_folder, "*.png")) + \
                  glob.glob(os.path.join(patch_folder, "*.jpg")) + \
                  glob.glob(os.path.join(patch_folder, "*.jpeg"))

    if not patch_paths:
        print("  -> No patches found in directory! Check your file extensions.")
        return 0

    patch_filenames = [os.path.basename(p) for p in patch_paths]

    slide = openslide.OpenSlide(wsi_path)
    dz = DeepZoomGenerator(slide, tile_size=tile_size, overlap=0, limit_bounds=True)

    bounds_x = int(slide.properties.get('openslide.bounds-x', 0))
    bounds_y = int(slide.properties.get('openslide.bounds-y', 0))

    print(f"  -> Using coord_scale_factor={coord_scale_factor}")
    raw_polygons = extract_polygons_from_geojson(geojson_path, coord_scale_factor)
    if not raw_polygons:
        print("  -> ERROR: No polygons extracted from GeoJSON.")
        return 0

    patches_by_level = {}
    for patch_name in patch_filenames:
        parts = os.path.splitext(patch_name)[0].split('_')
        if len(parts) != 3:
            continue
        lvl, col, row = int(parts[0]), int(parts[1]), int(parts[2])
        if lvl not in patches_by_level:
            patches_by_level[lvl] = []
        patches_by_level[lvl].append((col, row, patch_name))

    valid_patches = []

    for lvl, patches in patches_by_level.items():
        level_tiles_col, level_tiles_row = dz.level_tiles[lvl]
        scale_factor = 2 ** ((dz.level_count - 1) - lvl)

        grid_mask = np.zeros((level_tiles_row, level_tiles_col), dtype=np.uint8)

        for poly in raw_polygons:
            poly_shifted = poly - np.array([bounds_x, bounds_y])
            poly_scaled_to_level = poly_shifted / scale_factor
            poly_grid = poly_scaled_to_level / tile_size

            pts = np.int32(np.round(poly_grid)).reshape((-1, 1, 2))
            cv2.fillPoly(grid_mask, [pts], color=1)
            cv2.polylines(grid_mask, [pts], isClosed=True, color=1, thickness=2)

        for col, row, patch_name in patches:
            if 0 <= row < level_tiles_row and 0 <= col < level_tiles_col:
                if grid_mask[row, col] > 0:
                    valid_patches.append(patch_name)

    if valid_patches:
        os.makedirs(output_folder, exist_ok=True)
        for valid_patch in valid_patches:
            src_path = os.path.join(patch_folder, valid_patch)
            dst_path = os.path.join(output_folder, valid_patch)
            shutil.copy2(src_path, dst_path)

    return len(valid_patches)


def batch_process_all_slides(wsi_dir, geojson_dir, input_patches_dir, output_patches_dir,
                              scale_factors_path, tile_size=448):
    wsi_files = glob.glob(os.path.join(wsi_dir, "*.tif")) + glob.glob(os.path.join(wsi_dir, "*.svs"))
    print(f"Found {len(wsi_files)} slides to process.")

    scale_factors = load_scale_factors(scale_factors_path)

    for wsi_path in wsi_files:
        base_name = os.path.splitext(os.path.basename(wsi_path))[0]

        geojson_path = os.path.join(geojson_dir, f"{base_name}.geojson")
        patch_folder = os.path.join(input_patches_dir, base_name)
        output_folder = os.path.join(output_patches_dir, base_name)

        if not os.path.exists(geojson_path):
            print(f"[{base_name}] Missing GeoJSON. Skipping.")
            continue
        if not os.path.exists(patch_folder):
            print(f"[{base_name}] Missing patch folder. Skipping.")
            continue

        if base_name in scale_factors:
            factor = scale_factors[base_name]
        else:
            print(f"[{base_name}] WARNING: not found in scale factor lookup, "
                  f"falling back to default {DEFAULT_SCALE_FACTOR}. Verify this slide manually.")
            factor = DEFAULT_SCALE_FACTOR

        print(f"\nProcessing [{base_name}]...")
        kept_count = process_single_wsi(wsi_path, geojson_path, patch_folder, output_folder,
                                         tile_size=tile_size, coord_scale_factor=factor)
        print(f"  -> Saved {kept_count} valid patches out of {len(os.listdir(patch_folder))} total.")


if __name__ == "__main__":
    WSI_DIRECTORY = "/N/project/prostate_cancer_ai/Histopathology_Dataset/IUSM_Prostate_760"
    GEOJSON_DIRECTORY = "/N/project/prostate_cancer_ai/Histopathology_Dataset/IUSM_Prostate_760/Annotations"
    INPUT_PATCHES_ROOT = "/N/project/prostate_cancer_ai/Venkatesh/BCR_GECKO/IUSM_760_normalized_patches_3"
    OUTPUT_PATCHES_ROOT = "/N/project/prostate_cancer_ai/Venkatesh/BCR_GECKO/IUSM_760_spie_filteredpatches"
    SCALE_FACTORS_JSON = "./scale_factors.json"  # produced by find_scale_factor_all_slides.py

    batch_process_all_slides(
        WSI_DIRECTORY,
        GEOJSON_DIRECTORY,
        INPUT_PATCHES_ROOT,
        OUTPUT_PATCHES_ROOT,
        SCALE_FACTORS_JSON
    )
