# tests/test_economy.py
import pytest
import respx
import httpx
from sources.economy import fetch_economy_snapshot

MOCK_FX = {"rates": {"INR": 84.2, "EUR": 0.92, "GBP": 0.79}}
MOCK_WB = [[{"page": 1}], [{"value": 7.2, "date": "2024"}]]


@pytest.mark.asyncio
@respx.mock
async def test_fetch_economy_snapshot_returns_inr_and_gdp():
    respx.get(url__startswith="https://api.frankfurter.dev/v1/latest").mock(
        return_value=httpx.Response(200, json=MOCK_FX)
    )
    respx.get("https://api.worldbank.org/v2/country/IND/indicator/NY.GDP.MKTP.KD.ZG").mock(
        return_value=httpx.Response(200, json=MOCK_WB)
    )
    result = await fetch_economy_snapshot()
    assert result["usd_inr"] == 84.2
    assert result["india_gdp_growth_pct"] == 7.2
    assert result["gdp_year"] == "2024"


@pytest.mark.asyncio
@respx.mock
async def test_fetch_economy_snapshot_handles_null_gdp():
    """World Bank sometimes returns null value for the latest year — handle gracefully."""
    respx.get(url__startswith="https://api.frankfurter.dev/v1/latest").mock(
        return_value=httpx.Response(200, json=MOCK_FX)
    )
    respx.get("https://api.worldbank.org/v2/country/IND/indicator/NY.GDP.MKTP.KD.ZG").mock(
        return_value=httpx.Response(200, json=[[{"page": 1}], [{"value": None, "date": "2025"}]])
    )
    result = await fetch_economy_snapshot()
    # null value falls back to the hardcoded default (6.4), not 0.0
    assert result["india_gdp_growth_pct"] == 6.4
    assert result["gdp_year"] == "2025"
