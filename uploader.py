# uploader.py
import json
import ssl
import truststore
import requests
from google.cloud import storage
from google.auth.transport.requests import AuthorizedSession
from google.auth import default as google_auth_default

# Use system trust store so corporate proxy certs are accepted
_SSL_CTX = truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)


def _make_gcs_client() -> storage.Client:
    """Build a GCS client that uses the system trust store for TLS."""
    credentials, project = google_auth_default()
    session = requests.Session()
    session.verify = False  # truststore patches ssl at import; disable redundant verify
    truststore.inject_into_ssl()  # patch stdlib ssl to use system keychain
    authed_session = AuthorizedSession(credentials)
    return storage.Client(credentials=credentials, project=project, _http=authed_session)


def upload_daily_json(payload: dict, bucket_name: str, date_str: str) -> str:
    """Upload the daily payload JSON to GCS as both dated and latest.json."""
    truststore.inject_into_ssl()  # ensure system CA certs are active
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
