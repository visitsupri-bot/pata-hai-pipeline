# generate.py — Cloud Run Job entry point
import asyncio
import datetime
import os
import sys
import traceback
from dotenv import load_dotenv
from builder import build_daily_payload
from uploader import upload_daily_json

load_dotenv()


async def main() -> None:
    today      = datetime.date.today()
    gnews_key  = os.environ["GNEWS_API_KEY"]
    gemini_key = os.environ["GEMINI_API_KEY"]
    bucket     = os.environ["GCS_BUCKET_NAME"]

    print(f"[pata-hai] Generating daily.json for {today}...")
    payload = await build_daily_payload(
        date=today,
        gnews_key=gnews_key,
        gemini_key=gemini_key,
    )
    url = upload_daily_json(payload=payload, bucket_name=bucket, date_str=today.isoformat())
    print(f"[pata-hai] ✅ Uploaded → {url}")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyError as e:
        print(f"[pata-hai] ❌ FATAL: Missing environment variable {e}. "
              f"Ensure GNEWS_API_KEY, GEMINI_API_KEY, GCS_BUCKET_NAME are set in Cloud Run.")
        sys.exit(1)
    except Exception as e:
        print(f"[pata-hai] ❌ FATAL: Unhandled exception — {e}")
        traceback.print_exc()
        sys.exit(1)
