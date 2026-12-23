import requests
import os
import logging

api_cp_app = info['serverRoot'].apps['/api']
info['serverRoot'].mount(api_cp_app.root, '/new_root/api', api_cp_app.config)
del info['serverRoot'].apps['']
logger = logging.getLogger(__name__)
logger.info('My message')
GIRDER_SETTING_CORE_CACHE_ENABLED=true
GIRDER_SETTING_CORE_CACHE_CONFIG='{"cache.global.backend": "dogpile.cache.redis", "cache.global.expiration_time": 7200}'


# ── CONFIG ────────────────────────────────────────────────────────────────────
DSA_URL   = "https://dsa.sca.iu.edu/dsa/api/v1/homepage/assets"
API_KEY   = "IgYTG9Pnt8Lh963e3DPocZZkkXITS8BawA9svIuQ"
FOLDER_ID = "6abd4d56ad69d98de93c7e29"
TIF_DIR   = "/N/project/prostate_cancer_ai/Histopathology_Dataset/IUSM_790_Huron_Yamlak_2/"
Sample_path = "/N/slate/vpjoshi/"
#SVS_DIR   = "/N/project/prostate_cancer_ai/Histopathology_Dataset/790_Motic_Yamlak/"
LOG_FILE  = os.path.join(Sample_path, "upload_log_790_2.txt") #REPLACE WITH TIF_DIR incase of tif images(original version is on tif
CHUNK_SIZE = 64 * 1024 * 1024   # 64 MB per chunk
# ──────────────────────────────────────────────────────────────────────────────

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(message)s",
    handlers=[
        logging.FileHandler(LOG_FILE),
        logging.StreamHandler()
    ]
)
log = logging.getLogger()


def get_headers():
    return {"Girder-Token": API_KEY}


def get_already_uploaded():
    """Return a set of filenames already present in the DSA folder."""
    uploaded = set()
    offset = 0
    limit  = 100
    while True:
        r = requests.get(
            f"{DSA_URL}/item",
            headers=get_headers(),
            params={"folderId": FOLDER_ID, "limit": limit, "offset": offset}
        )
        if r.status_code != 200:
            log.error(f"Could not fetch existing files: {r.status_code} {r.text}")
            break
        items = r.json()
        if not items:
            break
        for item in items:
            uploaded.add(item["name"])
        if len(items) < limit:
            break
        offset += limit
    return uploaded


def upload_file(filepath, filename):
    file_size = os.path.getsize(filepath)

    # Step 1: initialise the upload session
    r = requests.post(
        f"{DSA_URL}/file",
        headers=get_headers(),
        params={
            "parentType": "folder",
            "parentId":   FOLDER_ID,
            "name":       filename,
            "size":       file_size,
            #"mimeType":   "image/svs",
            "mimeType":   "image/tif",
        }
    )
    if r.status_code not in (200, 201):
        log.error(f"  ✗ Failed to init upload for {filename}: {r.status_code} {r.text}")
        return False

    upload_id = r.json().get("_id")
    if not upload_id:
        log.error(f"  ✗ No upload ID returned for {filename}")
        return False

    # Step 2: send file in chunks
    offset = 0
    with open(filepath, "rb") as f:
        chunk_num = 1
        total_chunks = (file_size + CHUNK_SIZE - 1) // CHUNK_SIZE
        while True:
            chunk = f.read(CHUNK_SIZE)
            if not chunk:
                break

            log.info(f"    chunk {chunk_num}/{total_chunks}  offset={offset}  size={len(chunk)/1024/1024:.1f} MB")

            r2 = requests.post(
                f"{DSA_URL}/file/chunk",
                headers=get_headers(),
                params={"uploadId": upload_id, "offset": offset},
                data=chunk
            )

            if r2.status_code not in (200, 201):
                log.error(f"  ✗ Chunk {chunk_num} failed for {filename}: {r2.status_code} {r2.text}")
                return False

            offset += len(chunk)
            chunk_num += 1

    log.info(f"  ✓ Uploaded: {filename}")
    return True


def main():
    # Collect all .tif files
    all_files = sorted([
        f for f in os.listdir(TIF_DIR)
        if f.lower().endswith(".tif") or f.lower().endswith(".tif")
    ])
    total = len(all_files)
    log.info(f"Found {total} .tif file(s) in {TIF_DIR}")

    # Check what's already on DSA
    log.info("Checking already-uploaded files on DSA...")
    already_uploaded = get_already_uploaded()
    log.info(f"  → {len(already_uploaded)} file(s) already uploaded, skipping those.")

    to_upload = [f for f in all_files if f not in already_uploaded]
    log.info(f"  → {len(to_upload)} file(s) remaining to upload.\n")

    if not to_upload:
        log.info("All files are already uploaded. Nothing to do.")
        return

    succeeded = 0
    failed    = []

    for i, filename in enumerate(to_upload, 1):
        filepath = os.path.join(TIF_DIR, filename)
        size_mb  = os.path.getsize(filepath) / (1024 * 1024)
        log.info(f"[{i}/{len(to_upload)}] {filename}  ({size_mb:.1f} MB)")

        ok = upload_file(filepath, filename)
        if ok:
            succeeded += 1
        else:
            failed.append(filename)

    # ── Summary ───────────────────────────────────────────────────────────────
    log.info("\n" + "="*60)
    log.info(f"Upload complete: {succeeded} succeeded, {len(failed)} failed")
    if failed:
        log.info("Failed files:")
        for f in failed:
            log.info(f"  - {f}")
    log.info("="*60)


if __name__ == "__main__":
    main()
