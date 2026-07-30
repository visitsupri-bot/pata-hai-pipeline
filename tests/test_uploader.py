# tests/test_uploader.py
import pytest
import json
from unittest.mock import MagicMock, patch
from uploader import upload_daily_json

SAMPLE_PAYLOAD = {"date": "2026-07-28", "sections": {}}


def test_upload_writes_to_correct_gcs_path():
    mock_client = MagicMock()
    mock_bucket = MagicMock()
    mock_blob   = MagicMock()
    mock_client.bucket.return_value  = mock_bucket
    mock_bucket.blob.return_value    = mock_blob
    mock_blob.public_url             = "https://storage.googleapis.com/pata-hai-daily/daily/2026-07-28.json"

    with patch("uploader.storage.Client", return_value=mock_client):
        url = upload_daily_json(
            payload=SAMPLE_PAYLOAD,
            bucket_name="pata-hai-daily",
            date_str="2026-07-28",
        )

    mock_client.bucket.assert_called_once_with("pata-hai-daily")
    mock_bucket.blob.assert_called_once_with("daily/2026-07-28.json")
    mock_blob.upload_from_string.assert_called_once()

    # Verify the uploaded content is valid JSON with the right date
    call_args = mock_blob.upload_from_string.call_args
    raw_data = call_args.kwargs.get("data") or call_args[0][0]
    uploaded_json = json.loads(raw_data)
    assert uploaded_json["date"] == "2026-07-28"
    assert url == "https://storage.googleapis.com/pata-hai-daily/daily/2026-07-28.json"
    # make_public() is no longer called — public access is set at bucket IAM level


def test_upload_uses_json_content_type():
    mock_client = MagicMock()
    mock_bucket = MagicMock()
    mock_blob   = MagicMock()
    mock_client.bucket.return_value = mock_bucket
    mock_bucket.blob.return_value   = mock_blob
    mock_blob.public_url            = "https://storage.googleapis.com/test/daily/2026-07-28.json"

    with patch("uploader.storage.Client", return_value=mock_client):
        upload_daily_json(SAMPLE_PAYLOAD, "test", "2026-07-28")

    call_kwargs = mock_blob.upload_from_string.call_args[1]
    assert call_kwargs.get("content_type") == "application/json"
