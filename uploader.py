# uploader.py
import json
from google.cloud import storage


def upload_daily_json(payload: dict, bucket_name: str, date_str: str) -> str:
    """Upload the daily payload JSON to GCS. Returns the public URL."""
    client = storage.Client()
    bucket = client.bucket(bucket_name)
    blob_path = f"daily/{date_str}.json"
    blob = bucket.blob(blob_path)
    blob.upload_from_string(
        data=json.dumps(payload, ensure_ascii=False, indent=2),
        content_type="application/json",
    )
    # Uniform bucket-level access is enabled — public access is set at bucket level
    # not per-object. The bucket IAM policy already grants allUsers storage.objectViewer.
    public_url = f"https://storage.googleapis.com/{bucket_name}/{blob_path}"
    return public_url
