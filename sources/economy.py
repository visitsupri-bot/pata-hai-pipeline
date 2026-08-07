# sources/economy.py
import asyncio
import ssl
import truststore
import httpx
from typing import TypedDict

_SSL_CTX = truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)

# Module-level flag — set when GNews returns 429 so subsequent calls are skipped
# This conserves the 100 req/day free-tier quota across all sources in one pipeline run
_gnews_rate_limited: bool = False


def _set_gnews_rate_limited() -> None:
    global _gnews_rate_limited
    _gnews_rate_limited = True
    print("[economy] ⚠️  GNews 429 detected — skipping remaining GNews calls to conserve quota")


class EconomySnapshot(TypedDict):
    usd_inr: float
    india_gdp_growth_pct: float
    gdp_year: str
    crude_usd: float        # Brent crude price USD/barrel (fallback 0 if unavailable)
    world_news: list[dict]  # raw GNews articles on world economy
    india_news: list[dict]  # raw GNews articles on India economy


_WORLD_ECONOMY_QUERY = (
    "global economy OR inflation OR Federal Reserve OR ECB OR interest rates "
    "OR trade war OR recession OR commodity prices OR IMF OR World Bank growth"
)

_INDIA_ECONOMY_QUERY = (
    "India economy OR RBI OR Reserve Bank India OR India GDP OR India inflation "
    "OR India budget OR GST India OR India manufacturing OR India exports OR Sensex"
)


async def fetch_economy_snapshot(gnews_key: str = "") -> EconomySnapshot:
    """Fetch USD/INR, crude, India GDP, and economy news headlines."""
    usd_inr = 84.0
    gdp_growth = 6.4
    gdp_year = "2024"
    crude_usd = 0.0
    world_news: list[dict] = []
    india_news: list[dict] = []

    async with httpx.AsyncClient(timeout=15.0, follow_redirects=True, verify=_SSL_CTX) as client:

        # 1. USD/INR rate (Frankfurter)
        try:
            fx_resp = await client.get(
                "https://api.frankfurter.dev/v1/latest",
                params={"base": "USD", "symbols": "INR,EUR,GBP"},
            )
            fx_resp.raise_for_status()
            fx = fx_resp.json()
            usd_inr = round(float(fx["rates"]["INR"]), 2)
        except Exception as e:
            print(f"[economy] Frankfurter failed ({e}) — using fallback INR rate {usd_inr}")

        # 2. India GDP (World Bank)
        try:
            wb_resp = await client.get(
                "https://api.worldbank.org/v2/country/IND/indicator/NY.GDP.MKTP.KD.ZG",
                params={"format": "json", "mrv": 1, "per_page": 1},
            )
            wb_resp.raise_for_status()
            wb = wb_resp.json()
            gdp_entry = wb[1][0] if wb and wb[1] else {}
            gdp_growth = round(float(gdp_entry.get("value") or gdp_growth), 1)
            gdp_year = str(gdp_entry.get("date", gdp_year))
        except Exception as e:
            print(f"[economy] World Bank failed ({e}) — using fallback GDP {gdp_growth}%")

        # 3. World economy news (GNews search)
        if gnews_key and not _gnews_rate_limited:
            try:
                resp = await client.get(
                    "https://gnews.io/api/v4/search",
                    params={
                        "apikey": gnews_key,
                        "lang": "en",
                        "max": 3,
                        "q": _WORLD_ECONOMY_QUERY,
                        "sortby": "publishedAt",
                    },
                )
                resp.raise_for_status()
                world_news = resp.json().get("articles", [])
            except Exception as e:
                if "429" in str(e):
                    _set_gnews_rate_limited()
                print(f"[economy] GNews world economy failed ({e})")

            # 4. India economy news (GNews search) — skip if already rate-limited
            if not _gnews_rate_limited:
                await asyncio.sleep(1)
                try:
                    resp = await client.get(
                        "https://gnews.io/api/v4/search",
                        params={
                            "apikey": gnews_key,
                            "lang": "en",
                            "max": 3,
                            "q": _INDIA_ECONOMY_QUERY,
                            "sortby": "publishedAt",
                        },
                    )
                    resp.raise_for_status()
                    india_news = resp.json().get("articles", [])
                except Exception as e:
                    if "429" in str(e):
                        _set_gnews_rate_limited()
                    print(f"[economy] GNews India economy failed ({e})")

    return EconomySnapshot(
        usd_inr=usd_inr,
        india_gdp_growth_pct=gdp_growth,
        gdp_year=gdp_year,
        crude_usd=crude_usd,
        world_news=world_news,
        india_news=india_news,
    )
