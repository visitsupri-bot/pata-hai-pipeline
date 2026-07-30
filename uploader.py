# uploader.py
import json
from google.cloud import storage


def upload_daily_json(payload: dict, bucket_name: str, date_str: str) -> str:
    """Upload the daily payload JSON to GCS as both dated and latest.json."""
    client = storage.Client()
    bucket = client.bucket(bucket_name)
    data = json.dumps(payload, ensure_ascii=False, indent=2)

    # Upload dated file (e.g. daily/2026-07-30.json)
    dated_path = f"daily/{date_str}.json"
    dated_blob = bucket.blob(dated_path)
    dated_blob.cache_control = "public, max-age=300"
    dated_blob.upload_from_string(data=data, content_type="application/json")

    # Always overwrite latest.json — app falls back to this if CDN serves stale dated file
    latest_blob = bucket.blob("daily/latest.json")
    latest_blob.cache_control = "public, max-age=300"
    latest_blob.upload_from_string(data=data, content_type="application/json")

    public_url = f"https://storage.googleapis.com/{bucket_name}/{dated_path}"
    print(f"[uploader] ✅ Uploaded {dated_path} + latest.json → {public_url}")
    return public_url
