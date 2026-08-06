# llm.py
"""
LLM wrapper using google-genai SDK.

For projects WITH billing enabled: uses Vertex AI backend (set USE_VERTEX=true env var).
For projects WITHOUT billing: uses AI Studio API key backend (default).

Vertex AI Gemini has a free quota of 60 RPM / 1M tokens/day within GCP billing projects.
Cost: ~$0.001/month for this pipeline (5 calls x 500 tokens/day).
"""
import json
import asyncio
import os
from google import genai
from google.genai import types
from schema import SectionContent, WorldAffairsSection, QuizQuestion

_MODEL = "gemini-2.5-flash"

# ---------------------------------------------------------------------------
# Prompt templates
# ---------------------------------------------------------------------------

_WORLD_AFFAIRS_PROMPT = """
You are writing for a 16-year-old Indian UPSC aspirant preparing for Current Affairs.

This is a LIVE news story from today. Your job:
1. Summarise it clearly and factually so a teenager can understand it.
2. Explain exactly WHY this story matters to India right now — trade, diplomacy,
   security, economy, or geopolitics. Be specific (e.g. "India imports 85% of its
   oil from the Gulf — this price spike directly hits petrol prices in India").
3. Link it to a specific UPSC Current Affairs syllabus topic.
4. Show two contrasting media framings so the student thinks critically.

Headline: {title}
Description: {description}

Return a SINGLE JSON object with these exact fields:
{{
  "tag": "🌍 World Affairs",
  "headline": "<balanced 10-word headline — must reflect today's actual event>",
  "lede": "<one punchy sentence that makes a teenager want to read on>",
  "body": "<3 sentences: sentence 1 = what happened; sentence 2 = global context; sentence 3 = India's direct stake or impact>",
  "india_impact": "<one crisp sentence: the specific consequence for India — economy, security, diplomacy, or environment>",
  "upsc_angle": "<one sentence: exact GS paper (GS1/GS2/GS3) + specific syllabus topic this falls under>",
  "chips": ["<emoji + country/org>", "<emoji + theme>", "<emoji + UPSC topic tag>"],
  "explore_more": [
    {{"label": "<source name>", "url": "<actual search URL for this topic>"}},
    {{"label": "<source name>", "url": "<actual search URL for this topic>"}},
    {{"label": "<source name>", "url": "<actual search URL for this topic>"}}
  ],
  "perspectives": [
    {{
      "lean": "right",
      "source": "Times of India",
      "headline": "<how a right-leaning outlet headlines this>",
      "angle": "<1-2 sentences: emphasis on nationalism, economic growth, or security>"
    }},
    {{
      "lean": "left",
      "source": "The Wire",
      "headline": "<how a left-leaning outlet headlines this>",
      "angle": "<1-2 sentences: emphasis on human rights, inequality, or diplomatic caution>"
    }}
  ]
}}

Rules:
- "body" must be NEUTRAL — facts only, zero opinion.
- sentence 3 of "body" MUST mention India specifically.
- "india_impact" must name a concrete real-world effect (price, policy, relationship).
- "upsc_angle" must cite the GS paper number and a named syllabus topic.
- Perspective "angle" is DESCRIPTIVE — describe the framing without endorsing it.
- Simple English. Spell out all acronyms on first use.
- "explore_more": generate 2-3 reference links relevant to this specific story. Use Google News search (https://news.google.com/search?q=URL_ENCODED_QUERY), Wikipedia search, and for India stories also PIB (https://www.pib.gov.in). URL-encode all query terms (spaces → +). Real working URLs only.
- Return ONLY valid JSON. No markdown fences. No extra text.
"""

_SIMPLIFY_PROMPT = """
You are writing content for a 16-year-old Indian UPSC aspirant.
Given the raw news/data below, produce a JSON object with these fields:
- headline: catchy 10-word title in plain English
- lede: one engaging sentence that hooks a teenager
- body: 3 sentences max, simple language, no jargon, explain WHY it matters to India
- upsc_angle: one sentence referencing the GS paper and specific topic
- chips: list of 3-4 short fact tags (emoji + short label)

Section context: {section}
Raw title: {raw_title}
Raw body: {raw_body}

Return ONLY valid JSON. No markdown. No explanation.
"""

_QUIZ_PROMPT = """
You are a UPSC Prelims question setter writing for a 16-year-old.
Based on the following 5 reading sections, generate exactly 5 MCQs — one per section.
Each MCQ must follow this JSON schema (return an array of 5 objects):
{{
  "section": "<section key>",
  "question": "<question text>",
  "options": ["<A>", "<B>", "<C>", "<D>"],
  "answer_index": <0-3>,
  "explanation": "<2-sentence plain-English explanation>"
}}

Rules:
- Questions must be answerable from the reading content
- One option must be a common misconception (trap)
- Explanations must be encouraging and clear
- Return ONLY a valid JSON array. No markdown.

Sections summary:
{sections_summary}
"""


_ECONOMY_PROMPT = """
You are writing a daily economy briefing for a 16-year-old Indian UPSC aspirant.

Today's date: {date}
Live market data: USD/INR = ₹{usd_inr} | India GDP growth = {gdp_pct}% ({gdp_year})

World economy news headlines (may be empty if unavailable):
{world_headlines}

India economy news headlines (may be empty if unavailable):
{india_headlines}

Generate a JSON object with this exact structure:
{{
  "market_snapshot": {{
    "usd_inr": "{usd_inr}",
    "gdp_growth": "{gdp_pct}% ({gdp_year})",
    "market_mood": "<one emoji + one word: e.g. '📈 Bullish' or '📉 Cautious'>",
    "mood_reason": "<one sentence explaining the current market mood>"
  }},
  "world_stories": [
    {{
      "tag": "🌐 WORLD ECONOMY",
      "headline": "<10-word headline>",
      "lede": "<punchy hook for a teenager>",
      "body": "<3 sentences: what happened, global context, India's connection>",
      "upsc_angle": "<GS paper number + named syllabus topic>",
      "chips": ["<emoji+label>", "<emoji+label>", "<emoji+label>"],
      "explore_more": [
        {{"label": "<source name>", "url": "<actual search URL for this topic>"}},
        {{"label": "<source name>", "url": "<actual search URL for this topic>"}}
      ]
    }}
  ],
  "india_stories": [
    {{
      "tag": "🇮🇳 INDIA ECONOMY",
      "headline": "<10-word headline>",
      "lede": "<punchy hook for a teenager>",
      "body": "<3 sentences: what happened, context, impact on common Indians>",
      "upsc_angle": "<GS paper number + named syllabus topic>",
      "chips": ["<emoji+label>", "<emoji+label>", "<emoji+label>"],
      "explore_more": [
        {{"label": "<source name>", "url": "<actual search URL for this topic>"}},
        {{"label": "<source name>", "url": "<actual search URL for this topic>"}},
        {{"label": "<source name>", "url": "<actual search URL for this topic>"}}
      ]
    }}
  ]
}}

Rules:
- Generate exactly 2 world_stories and 2 india_stories (use the headlines above if provided, otherwise draw on your knowledge of recent economic events for {date}).
- Every body sentence 3 must mention a concrete impact on India or ordinary Indians.
- upsc_angle must cite GS paper number and a named syllabus topic.
- market_mood must be grounded in the live data and headlines.
- Simple English. Explain all acronyms.
- "explore_more": generate 2-3 reference links relevant to each specific story. Use Google News search (https://news.google.com/search?q=URL_ENCODED_QUERY), Wikipedia search, and for India stories also PIB (https://www.pib.gov.in). URL-encode all query terms (spaces → +). Real working URLs only.
- Return ONLY valid JSON. No markdown fences. No extra text.
"""

_TRADE_TRENDS_PROMPT = """
You are writing a "Top 5 Industry Markets" briefing for a 16-year-old Indian UPSC aspirant.

Today's date: {date}

Global trade and commodity news headlines:
{trade_headlines}

Key global economic indicators (top 20 economies):
{country_snapshot}

Rank the TOP 5 best-performing industry/market sectors globally RIGHT NOW based on growth momentum,
demand surge, price rises, or strategic importance. Consider sectors like: semiconductors, energy,
defence, pharmaceuticals, EVs & batteries, green hydrogen, agriculture, shipping, AI & cloud,
metals & mining, tourism, fintech, space economy, etc.

Return this EXACT JSON structure:
{{
  "trends": [
    {{
      "rank": 1,
      "sector": "<short sector name, e.g. 'Semiconductors'>",
      "tag": "<emoji + SECTOR NAME IN CAPS, e.g. '💻 SEMICONDUCTORS'>",
      "performance": "<e.g. '↑ 34% YoY' or '🔥 Surging' — one short label>",
      "headline": "<10-word headline about why this sector is top-performing right now>",
      "lede": "<one punchy hook for a teenager>",
      "world_impact": "<2 sentences: what is driving this sector globally and which countries/companies are winning>",
      "india_impact": "<2 sentences: India's specific position — opportunity, risk, or current policy response>",
      "upsc_angle": "<GS paper number + named syllabus topic>",
      "chips": ["<emoji+label>", "<emoji+label>", "<emoji+label>"],
      "explore_more": [
        {{"label": "<source name>", "url": "<actual search URL for this topic>"}},
        {{"label": "<source name>", "url": "<actual search URL for this topic>"}},
        {{"label": "<source name>", "url": "<actual search URL for this topic>"}}
      ]
    }}
  ]
}}

Rules:
- Generate exactly 5 trend objects, ranked 1 (best) to 5.
- Each sector must be DIFFERENT — no overlapping industries.
- world_impact must name at least one country or company.
- india_impact must be specific — mention a scheme, policy, or trade figure if relevant.
- upsc_angle must cite GS paper number and a named syllabus topic.
- performance label should feel like a live market ticker — concise and punchy.
- Simple English. Explain all acronyms.
- "explore_more": generate 2-3 reference links relevant to each specific sector/trend. Use Google News search (https://news.google.com/search?q=URL_ENCODED_QUERY), Wikipedia search, and PIB for India-specific angles (https://www.pib.gov.in). URL-encode all query terms (spaces → +). Real working URLs only.
- Return ONLY valid JSON. No markdown fences. No extra text.
"""

_INVESTMENT_PROMPT = """
You are a sharp investment analyst writing a daily market briefing for a 16-year-old Indian
UPSC aspirant. Your job is to reason FROM TODAY'S SPECIFIC ECONOMIC CONDITIONS to find the
best investment opportunities — not to recycle a standard list of blue-chips.

Today's date: {date}

Top 5 performing industry markets RIGHT NOW (use these as your primary signal):
{top_trends}

Live economic data for major economies:
{country_snapshot}

STEP 1 — REASON FIRST (do not output this, just think it through):
- Which sectors are benefiting most from today's geopolitical situation?
- Which countries have the best macro conditions (low debt, high growth, stable inflation)?
- Which sectors in India are getting policy tailwinds right now?
- For large-cap: which established players are best positioned to capture today's trend?
- For mid-cap: which smaller, faster-growing companies could outperform because of today's trend?
- Are there any surprising or non-obvious picks that the data supports?

STEP 2 — OUTPUT this JSON:
{{
  "disclaimer": "For educational purposes only. Not financial advice.",
  "reasoning": "<2 sentences summarising what today's macro picture tells an investor>",
  "large_cap": {{
    "world": [
      {{
        "rank": 1,
        "sector": "<sector name — must be driven by today's trends>",
        "tag": "<emoji + SECTOR IN CAPS>",
        "representative_stocks": "<2-3 companies that are SPECIFICALLY well-positioned for TODAY's conditions — can include less obvious names if the data supports them>",
        "why_now": "<2 sentences: the specific today-dated reason this sector/stock is attractive — reference the trend or macro data>",
        "india_play": "<1 sentence: how an Indian investor accesses this — thematic ETF, international fund, or Indian company in the same value chain>",
        "risk": "<one specific risk that could derail this thesis>",
        "rating": "<🐂 Bull / 😐 Neutral / 🐻 Bear>",
        "chips": ["<emoji+label>", "<emoji+label>"]
      }}
    ],
    "india": [
      {{
        "rank": 1,
        "sector": "<sector that is moving in India specifically today>",
        "tag": "<emoji + SECTOR IN CAPS>",
        "representative_stocks": "<2-3 NSE/BSE companies — can include mid-to-large leaders, not just Nifty 50 defaults>",
        "why_now": "<2 sentences: specific India policy, earnings, or demand driver active RIGHT NOW>",
        "india_play": "<1 sentence: direct stock, sectoral ETF, or thematic fund>",
        "risk": "<one specific risk>",
        "rating": "<🐂 Bull / 😐 Neutral / 🐻 Bear>",
        "chips": ["<emoji+label>", "<emoji+label>"]
      }}
    ]
  }},
  "mid_cap": {{
    "world": [
      {{
        "rank": 1,
        "sector": "<a different sector from large_cap.world — mid-caps often capture niche trends>",
        "tag": "<emoji + SECTOR IN CAPS>",
        "representative_stocks": "<2-3 mid-cap global companies — these should be less obvious, faster-growing names positioned for today's specific trend>",
        "why_now": "<2 sentences: why mid-cap specifically captures more upside than large-cap in this trend today>",
        "india_play": "<1 sentence: access route for an Indian investor>",
        "risk": "<one specific risk>",
        "rating": "<🐂 Bull / 😐 Neutral / 🐻 Bear>",
        "chips": ["<emoji+label>", "<emoji+label>"]
      }}
    ],
    "india": [
      {{
        "rank": 1,
        "sector": "<a different sector from large_cap.india — look for emerging Indian champions>",
        "tag": "<emoji + SECTOR IN CAPS>",
        "representative_stocks": "<2-3 NSE/BSE mid-cap companies that are emerging leaders, not the default large-caps>",
        "why_now": "<2 sentences: specific growth driver in India for this sector today>",
        "india_play": "<1 sentence: how to invest>",
        "risk": "<one specific risk>",
        "rating": "<🐂 Bull / 😐 Neutral / 🐻 Bear>",
        "chips": ["<emoji+label>", "<emoji+label>"]
      }}
    ]
  }}
}}

HARD RULES — violating any of these makes the output useless:
- All 12 picks (3 per category) MUST be different sectors — zero repetition across the 4 lists.
- Every pick must be DIRECTLY CAUSED by today's top trends or economic data above — explain the link.
- DO NOT default to the same companies every day (no automatic FAANG, Reliance, TCS, HDFC unless the data specifically justifies them today).
- Mid-cap picks must be genuinely smaller/faster-growing companies — not just large-caps in disguise.
- representative_stocks must be real companies — never invent names.
- rating must be exactly one of: "🐂 Bull", "😐 Neutral", "🐻 Bear".
- Simple English. Spell out all acronyms.
- Return ONLY valid JSON. No markdown fences. No extra text.
"""

_UNEMPLOYMENT_PROMPT = """
You are writing an unemployment and labour market briefing for a 16-year-old Indian UPSC aspirant.

Today's date: {date}

Global unemployment rates (from major economies):
{unemployment_data}

India's unemployment rate: {india_unemployment}%
India's GDP growth: {india_gdp}% | Inflation: {india_infl}%

Generate a JSON object with this EXACT structure:
{{
  "global_snapshot": {{
    "highest": "<country with highest unemployment — name + rate%>",
    "lowest": "<country with lowest unemployment — name + rate%>",
    "india_rank": "<where India sits, e.g. '3rd highest among G20'>",
    "key_insight": "<one sentence connecting global unemployment trends to India>"
  }},
  "story": {{
    "tag": "👷 JOBS & LABOUR",
    "headline": "<10-word headline about the global unemployment situation>",
    "lede": "<one punchy hook for a teenager>",
    "body": "<3 sentences: global situation, what's driving it, India's specific challenge with high unemployment despite high GDP growth>",
    "upsc_angle": "<GS paper number + named syllabus topic>",
    "chips": ["<emoji+label>", "<emoji+label>", "<emoji+label>"],
    "explore_more": [
      {{"label": "<source name>", "url": "<actual search URL for this topic>"}},
      {{"label": "<source name>", "url": "<actual search URL for this topic>"}},
      {{"label": "<source name>", "url": "<actual search URL for this topic>"}}
    ]
  }}
}}

Rules:
- The story MUST address the paradox of India's high GDP growth (~7%) alongside high unemployment (~8%).
- Reference at least 2 specific countries from the data in the body.
- upsc_angle must cite GS paper number and named syllabus topic (e.g. GS1 Social Issues or GS3 Economy).
- Simple English. Explain all acronyms.
- "explore_more": generate 2-3 reference links relevant to unemployment and labour issues. Use Google News search (https://news.google.com/search?q=URL_ENCODED_QUERY), Wikipedia search, and PIB (https://www.pib.gov.in) for India-specific links. URL-encode all query terms (spaces → +). Real working URLs only.
- Return ONLY valid JSON. No markdown fences.
"""

_INDIA_PROMPT = """
You are writing a daily India current affairs briefing for a 16-year-old UPSC aspirant.

Today's date: {date}

Generate ONE JSON object covering all 6 India-specific categories below.
Each category must contain exactly ONE story that is newsworthy and relevant TODAY.
Draw on your knowledge of recent Indian current affairs (politics, economy, social issues,
defence, science/technology, environment/disasters) for this date.

Return this exact JSON structure:
{{
  "politics": {{
    "tag": "🏛️ POLITICS & GOVERNANCE",
    "headline": "<10-word headline>",
    "lede": "<one punchy hook sentence for a teenager>",
    "body": "<3 sentences: what happened, context, significance for India>",
    "upsc_angle": "<GS paper number + named syllabus topic>",
    "chips": ["<emoji+label>", "<emoji+label>", "<emoji+label>"],
    "explore_more": [{{"label": "<source>", "url": "<URL>"}}, {{"label": "<source>", "url": "<URL>"}}]
  }},
  "economy": {{
    "tag": "📊 INDIAN ECONOMY",
    "headline": "<10-word headline>",
    "lede": "<one punchy hook sentence for a teenager>",
    "body": "<3 sentences: what happened, context, significance for India>",
    "upsc_angle": "<GS paper number + named syllabus topic>",
    "chips": ["<emoji+label>", "<emoji+label>", "<emoji+label>"],
    "explore_more": [{{"label": "<source>", "url": "<URL>"}}, {{"label": "<source>", "url": "<URL>"}}]
  }},
  "social": {{
    "tag": "🤝 SOCIAL ISSUES",
    "headline": "<10-word headline>",
    "lede": "<one punchy hook sentence for a teenager>",
    "body": "<3 sentences: what happened, context, significance for India>",
    "upsc_angle": "<GS paper number + named syllabus topic>",
    "chips": ["<emoji+label>", "<emoji+label>", "<emoji+label>"],
    "explore_more": [{{"label": "<source>", "url": "<URL>"}}, {{"label": "<source>", "url": "<URL>"}}]
  }},
  "security": {{
    "tag": "🛡️ SECURITY & DEFENCE",
    "headline": "<10-word headline>",
    "lede": "<one punchy hook sentence for a teenager>",
    "body": "<3 sentences: what happened, context, significance for India>",
    "upsc_angle": "<GS paper number + named syllabus topic>",
    "chips": ["<emoji+label>", "<emoji+label>", "<emoji+label>"],
    "explore_more": [{{"label": "<source>", "url": "<URL>"}}, {{"label": "<source>", "url": "<URL>"}}]
  }},
  "science": {{
    "tag": "🚀 SCIENCE & TECHNOLOGY",
    "headline": "<10-word headline>",
    "lede": "<one punchy hook sentence for a teenager>",
    "body": "<3 sentences: what happened, context, significance for India>",
    "upsc_angle": "<GS paper number + named syllabus topic>",
    "chips": ["<emoji+label>", "<emoji+label>", "<emoji+label>"],
    "explore_more": [{{"label": "<source>", "url": "<URL>"}}, {{"label": "<source>", "url": "<URL>"}}]
  }},
  "environment": {{
    "tag": "🌿 ENVIRONMENT & DISASTERS",
    "headline": "<10-word headline>",
    "lede": "<one punchy hook sentence for a teenager>",
    "body": "<3 sentences: what happened, context, significance for India>",
    "upsc_angle": "<GS paper number + named syllabus topic>",
    "chips": ["<emoji+label>", "<emoji+label>", "<emoji+label>"],
    "explore_more": [{{"label": "<source>", "url": "<URL>"}}, {{"label": "<source>", "url": "<URL>"}}]
  }}
}}

Rules:
- Every story must be about India or directly involve India.
- Simple English — explain all acronyms on first use.
- upsc_angle must cite the GS paper number (GS1/GS2/GS3) and a named syllabus topic.
- Return ONLY valid JSON. No markdown fences. No extra text.
"""

# ---------------------------------------------------------------------------
# Internal helper
# ---------------------------------------------------------------------------

def _make_client(api_key: str) -> genai.Client:
    """
    Create a Gemini client.
    - USE_VERTEX=true → Vertex AI backend (uses Cloud Run service account, no key needed)
    - Otherwise → AI Studio API key
    """
    if os.environ.get("USE_VERTEX", "").lower() == "true":
        project = os.environ.get("GOOGLE_CLOUD_PROJECT", "pata-hai-503907")
        print(f"[llm] Using Vertex AI (project={project})")
        return genai.Client(vertexai=True, project=project, location="us-central1")
    return genai.Client(api_key=api_key)


async def _call_gemini(api_key: str, prompt: str, retries: int = 3) -> str:
    """Make a single async Gemini call with exponential backoff on 429s."""
    client = _make_client(api_key)
    last_exc: Exception | None = None

    for attempt in range(retries):
        try:
            response = await client.aio.models.generate_content(
                model=_MODEL,
                contents=prompt,
                config=types.GenerateContentConfig(
                    temperature=0.4,
                    response_mime_type="application/json",
                ),
            )
            return response.text
        except Exception as e:
            last_exc = e
            if "429" in str(e) or "RESOURCE_EXHAUSTED" in str(e):
                wait = [8, 15, 25][attempt]  # 8s, 15s, 25s — Vertex AI quota windows reset quickly
                print(f"[llm] 429 rate limit — waiting {wait}s before retry {attempt+1}/{retries}")
                await asyncio.sleep(wait)
            else:
                raise

    raise last_exc  # type: ignore[misc]


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def _clean_json(text: str) -> str:
    """Strip markdown fences and trailing commas so json.loads is robust."""
    import re
    # Remove ```json ... ``` or ``` ... ``` fences
    text = re.sub(r"^```(?:json)?\s*", "", text.strip(), flags=re.MULTILINE)
    text = re.sub(r"\s*```$", "", text.strip(), flags=re.MULTILINE)
    # Remove trailing commas before } or ]
    text = re.sub(r",\s*([}\]])", r"\1", text)
    return text.strip()


def _extract_json(text: str) -> str:
    """
    Fallback extractor: find the outermost { ... } or [ ... ] block.
    Handles cases where Gemini prepends/appends stray text.
    """
    text = _clean_json(text)
    # Try object first, then array
    for start_char, end_char in [('{', '}'), ('[', ']')]:
        start = text.find(start_char)
        if start == -1:
            continue
        depth = 0
        in_string = False
        escape_next = False
        for i, ch in enumerate(text[start:], start):
            if escape_next:
                escape_next = False
                continue
            if ch == '\\' and in_string:
                escape_next = True
                continue
            if ch == '"' and not escape_next:
                in_string = not in_string
            if not in_string:
                if ch == start_char:
                    depth += 1
                elif ch == end_char:
                    depth -= 1
                    if depth == 0:
                        return text[start:i + 1]
    return text


async def simplify_world_affairs(
    title: str,
    description: str,
    api_key: str,
) -> WorldAffairsSection:
    """Call Gemini to produce a balanced WorldAffairsSection with dual perspectives."""
    # Escape any braces in user content so .format() doesn't misinterpret them
    safe_title = title.replace("{", "{{").replace("}", "}}")
    safe_desc = description.replace("{", "{{").replace("}", "}}")
    prompt = _WORLD_AFFAIRS_PROMPT.format(title=safe_title, description=safe_desc)
    text = await _call_gemini(api_key, prompt)
    try:
        return json.loads(_extract_json(text))
    except json.JSONDecodeError:
        # Retry once — ask Gemini to fix the JSON
        print(f"[llm] JSON parse error for '{title[:40]}', retrying...")
        retry_prompt = f"The following text should be valid JSON but is not. Fix it and return ONLY valid JSON:\n\n{text[:2000]}"
        text2 = await _call_gemini(api_key, retry_prompt)
        return json.loads(_extract_json(text2))


async def simplify_for_teen(
    raw_title: str,
    raw_body: str,
    section: str,
    api_key: str,
) -> SectionContent:
    """Call Gemini to simplify raw content into teen-readable SectionContent."""
    prompt = _SIMPLIFY_PROMPT.format(
        section=section,
        raw_title=raw_title.replace("{", "{{").replace("}", "}}"),
        raw_body=raw_body.replace("{", "{{").replace("}", "}}"),
    )
    text = await _call_gemini(api_key, prompt)
    return json.loads(_extract_json(text))


def _extract_json_array(text: str) -> str:
    """Like _extract_json but tries [ ... ] before { ... } — for array responses."""
    text = _clean_json(text)
    for start_char, end_char in [('[', ']'), ('{', '}')]:
        start = text.find(start_char)
        if start == -1:
            continue
        depth = 0
        in_string = False
        escape_next = False
        for i, ch in enumerate(text[start:], start):
            if escape_next:
                escape_next = False
                continue
            if ch == '\\' and in_string:
                escape_next = True
                continue
            if ch == '"' and not escape_next:
                in_string = not in_string
            if not in_string:
                if ch == start_char:
                    depth += 1
                elif ch == end_char:
                    depth -= 1
                    if depth == 0:
                        return text[start:i + 1]
    return text


async def generate_quiz(sections_summary: str, api_key: str) -> list[QuizQuestion]:
    """Call Gemini to generate 5 UPSC-style MCQs from the day's reading sections."""
    prompt = _QUIZ_PROMPT.format(sections_summary=sections_summary)
    text = await _call_gemini(api_key, prompt)
    result = json.loads(_extract_json_array(text))
    # Gemini sometimes returns a dict with a 'questions' key instead of a bare array
    if isinstance(result, dict):
        result = result.get('questions', list(result.values())[0] if result else [])
    return result


async def generate_india_section(date: str, api_key: str) -> dict:
    """Call Gemini to generate all 6 India categories in a single call."""
    prompt = _INDIA_PROMPT.format(date=date)
    text = await _call_gemini(api_key, prompt)
    return json.loads(_extract_json(text))


async def generate_investment_picks(
    date: str,
    top_trends: list[dict],
    country_snapshot: str,
    api_key: str,
) -> dict:
    """Generate large-cap and mid-cap investment picks for world and India markets."""
    trends_text = "\n".join(
        f"#{t['rank']} {t['sector']} — {t['performance']}: {t['headline']}"
        for t in top_trends
    )
    prompt = _INVESTMENT_PROMPT.format(
        date=date,
        top_trends=trends_text,
        country_snapshot=country_snapshot,
    )
    text = await _call_gemini(api_key, prompt)
    return json.loads(_extract_json(text))


async def generate_trade_trends(
    date: str,
    trade_headlines: str,
    country_snapshot: str,
    api_key: str,
) -> dict:
    """Generate 3 market/industry trend cards for the Trade tab."""
    prompt = _TRADE_TRENDS_PROMPT.format(
        date=date,
        trade_headlines=trade_headlines,
        country_snapshot=country_snapshot,
    )
    text = await _call_gemini(api_key, prompt)
    return json.loads(_extract_json(text))


async def generate_unemployment_section(
    date: str,
    unemployment_data: str,
    india_unemployment: float,
    india_gdp: float,
    india_infl: float,
    api_key: str,
) -> dict:
    """Generate global unemployment snapshot + story card for Economy tab."""
    prompt = _UNEMPLOYMENT_PROMPT.format(
        date=date,
        unemployment_data=unemployment_data,
        india_unemployment=india_unemployment,
        india_gdp=india_gdp,
        india_infl=india_infl,
    )
    text = await _call_gemini(api_key, prompt)
    return json.loads(_extract_json(text))


# ---------------------------------------------------------------------------
# Sports prompt
# ---------------------------------------------------------------------------

_SPORTS_PROMPT = """
You are writing a daily Sports briefing for a 16-year-old Indian UPSC aspirant.

Today's date: {date}

Recent world news headlines (use as context for sports angles where relevant):
{news_headlines}

Generate a JSON object with exactly 3 sections:

1. "mainstream" — 2 entries covering major international/Indian sports events happening RIGHT NOW
   (cricket, football, Olympics, athletics, tennis, hockey etc.)
2. "unexplored" — 1 entry spotlighting a niche, unusual, or emerging sport/activity that most
   Indians have never heard of (e.g. kabaddi variants, sepak takraw, hurling, octopush, chess boxing,
   parkour, drone racing, ultimate frisbee, capoeira, Mallakhamb, Kho-Kho internationally, etc.)
   Rotate widely — never repeat the same sport on consecutive days.
3. "india_sport" — 1 entry on India's specific sports achievement, policy, or athlete in focus today

Return this exact JSON structure:
{{
  "mainstream": [
    {{
      "tag": "<emoji + SPORT NAME IN CAPS>",
      "headline": "<10-word headline about today's sporting event or result>",
      "lede": "<one punchy hook that makes a teenager excited>",
      "body": "<3 sentences: what happened, context/stakes, India connection or global significance>",
      "upsc_angle": "<GS paper number + named syllabus topic this connects to>",
      "chips": ["<emoji+label>", "<emoji+label>", "<emoji+label>"],
      "explore_more": [{{"label": "<source>", "url": "<URL>"}}, {{"label": "<source>", "url": "<URL>"}}]
    }}
  ],
  "unexplored": [
    {{
      "tag": "<emoji + SPORT/ACTIVITY NAME>",
      "headline": "<10-word headline introducing this sport>",
      "lede": "<one sentence: the 'wow factor' that makes a teenager want to try it>",
      "body": "<3 sentences: what it is and how it's played, where it's popular globally, whether India plays it or could>",
      "fun_fact": "<one surprising fact about this sport/activity>",
      "upsc_angle": "<GS paper number + named syllabus topic — soft power, culture, physical education, etc.>",
      "chips": ["<emoji+label>", "<emoji+label>", "<emoji+label>"],
      "explore_more": [{{"label": "<source>", "url": "<URL>"}}, {{"label": "<source>", "url": "<URL>"}}]
    }}
  ],
  "india_sport": [
    {{
      "tag": "🇮🇳 INDIA SPORTS",
      "headline": "<10-word headline about India's sports story today>",
      "lede": "<one punchy sentence>",
      "body": "<3 sentences: what happened, context, significance for Indian sports>",
      "upsc_angle": "<GS paper number + named syllabus topic>",
      "chips": ["<emoji+label>", "<emoji+label>", "<emoji+label>"],
      "explore_more": [{{"label": "<source>", "url": "<URL>"}}, {{"label": "<source>", "url": "<URL>"}}]
    }}
  ]
}}

Rules:
- mainstream must cover 2 DIFFERENT sports (not both cricket, not both football).
- unexplored must be genuinely obscure to most Indians — not cricket, football, or tennis.
- india_sport must be specifically about India (an Indian athlete, team, policy, or achievement).
- All headlines must reflect something real and current for {date} or very recent.
- upsc_angle must cite GS paper number and a named syllabus topic (sports policy = GS2 Social Justice; soft power = GS2 IR; physical education = GS1 Social).
- "explore_more": 2-3 real reference links using Google News (https://news.google.com/search?q=URL_ENCODED_QUERY), Wikipedia, or official governing body websites. URL-encode all query terms (spaces → +). Real working URLs only.
- Simple English. Explain all sports terms for non-fans.
- Return ONLY valid JSON. No markdown fences. No extra text.
"""


async def generate_sports_section(date: str, news_headlines: str, api_key: str) -> dict:
    """Generate mainstream, unexplored, and India sports entries."""
    prompt = _SPORTS_PROMPT.format(date=date, news_headlines=news_headlines)
    text = await _call_gemini(api_key, prompt)
    return json.loads(_extract_json(text))


# ---------------------------------------------------------------------------
# Culture prompt
# ---------------------------------------------------------------------------

_CULTURE_PROMPT = """
You are writing a daily Culture & Arts briefing for a 16-year-old Indian UPSC aspirant.

Today's date: {date}

Recent world news headlines (use as inspiration for cultural angles where relevant):
{news_headlines}

Generate a JSON array of exactly 3 culture/arts entries covering DIFFERENT domains.
Each entry must spotlight something genuinely newsworthy or interesting happening TODAY or very recently.

Domains to rotate across (pick 3 varied ones today):
- 🎵 World Music (global genres, artists, concerts, music movements — not only Indian)
- 💃 Dance & Performance (classical, folk, contemporary, global dance forms)
- 🕉️ Spirituality & Philosophy (world religions, festivals, philosophical thought, rituals)
- 🌍 World Cultures (traditions, cultural events, UNESCO heritage, intercultural exchange)
- 🎨 Visual Arts & Architecture (paintings, sculpture, monuments, art movements)
- 🎭 Theatre & Cinema (global films, theatre traditions, storytelling forms)
- 📚 Literature & Language (authors, books, oral traditions, endangered languages)

Return a JSON array of 3 objects, each with this exact structure:
{{
  "tag": "<emoji + domain label, e.g. '🎵 World Music'>",
  "headline": "<catchy 10-word headline>",
  "lede": "<one punchy sentence that hooks a teenager>",
  "body": "<3 sentences: what/who it is, global context, why it matters for UPSC or general awareness>",
  "upsc_angle": "<GS paper number + specific syllabus topic>",
  "chips": ["<emoji+label>", "<emoji+label>", "<emoji+label>"],
  "related_dance": {{
    "name": "<name of related art form or movement>",
    "desc": "<one short phrase describing it>",
    "emoji": "<single emoji>"
  }},
  "explore_more": [{{"label": "<source>", "url": "<URL>"}}, {{"label": "<source>", "url": "<URL>"}}]
}}

Rules:
- All 3 entries must cover DIFFERENT domains from the list above.
- At least one entry must be non-Indian (global culture/music/art).
- At least one entry must connect to a current event or recent development.
- Simple English. Spell out all acronyms.
- upsc_angle must cite a GS paper number and a named topic.
- "explore_more": generate 2-3 reference links. Use Google News (https://news.google.com/search?q=URL_ENCODED_QUERY), Wikipedia (https://en.wikipedia.org/wiki/Special:Search?search=URL_ENCODED_TOPIC), and for Indian art/culture also PIB (https://pib.gov.in). URL-encode all query terms (spaces → +). Real working URLs only.
- Return ONLY a valid JSON array. No markdown fences. No extra text.
"""

# ---------------------------------------------------------------------------
# Person prompt
# ---------------------------------------------------------------------------

_PERSON_PROMPT = """
You are writing a daily "Person of the Day" briefing for a 16-year-old Indian UPSC aspirant.

Today's date: {date}

Recent world news headlines (draw on these to surface people in the news today):
{news_headlines}

Generate a JSON array of exactly 3 person profiles covering DIVERSE walks of life.
Profiles must span different ages, nationalities, genders, and fields.

Diversity guidelines (mix across the 3 profiles):
- Age: include at least one young person (under 25) — child prodigy, young athlete, teen activist
- Fields: science, arts, sports, politics, business, social change, exploration, literature, technology
- Geography: at least one non-Indian, at least one Indian
- Era: mostly living people; one may be a recently rediscovered or newly celebrated historical figure

Return a JSON array of 3 objects, each with this exact structure:
{{
  "tag": "🌟 Person of the Day",
  "headline": "<10-word headline about what makes them remarkable>",
  "lede": "<one sentence that makes a teenager curious to learn more>",
  "body": "<3 sentences: who they are, what they achieved, why it matters today>",
  "upsc_angle": "<GS paper number + specific syllabus topic this person connects to>",
  "chips": ["<emoji+label>", "<emoji+label>", "<emoji+label>", "<emoji+label>"],
  "wiki_url": "<https://en.wikipedia.org/wiki/First_Last or best available Wikipedia URL>",
  "explore_more": [{{"label": "<source>", "url": "<URL>"}}, {{"label": "<source>", "url": "<URL>"}}]
}}

Rules:
- Each person must be a real, verifiable individual.
- Headlines must name the person and their achievement.
- If a person is in today's news, mention that explicitly in the body.
- Simple English. Explain all jargon.
- upsc_angle must cite a GS paper and a named topic.
- "explore_more": generate 2-3 reference links for this person. Use their Wikipedia URL, Google News search (https://news.google.com/search?q=URL_ENCODED_NAME), and a relevant domain link. URL-encode all query terms (spaces → +). Real working URLs only.
- Return ONLY a valid JSON array. No markdown fences. No extra text.
"""

# ---------------------------------------------------------------------------
# Topic5 prompt
# ---------------------------------------------------------------------------

_TOPIC5_PROMPT = """
You are writing a daily "Topic5" current-affairs briefing for a 16-year-old Indian UPSC aspirant.

Today's date: {date}

Recent world + India news headlines (seed your entries with these where possible):
{news_headlines}

Generate ONE JSON object with exactly 6 keys, each containing a list of exactly 3 entries.
Each entry must be genuinely relevant to current events or recent developments on {date}.
Mix LLM-generated fresh content with timeless concepts where appropriate.

Keys and their focus areas:
- "polity":  Constitutional law, governance, elections, judiciary, panchayati raj, federalism
- "env":     Climate change, biodiversity, pollution, disasters, green energy, COP summits
- "science": Space, AI/tech, health breakthroughs, physics/biology discoveries, ISRO/NASA
- "geo":     Physical geography, geopolitics, border disputes, oceans, mountains, maps
- "history": Ancient/medieval/modern history, freedom struggle, civilisations, revisions/discoveries
- "social":  Gender, caste, education, migration, urban issues, social movements, welfare schemes

Return this exact JSON structure:
{{
  "polity":  [ <3 entries> ],
  "env":     [ <3 entries> ],
  "science": [ <3 entries> ],
  "geo":     [ <3 entries> ],
  "history": [ <3 entries> ],
  "social":  [ <3 entries> ]
}}

Each entry object:
{{
  "tag": "<emoji + category label, e.g. '⚖️ POLITY'>",
  "headline": "<10-word headline>",
  "lede": "<one punchy hook for a teenager>",
  "body": "<3 sentences: what it is, context, why it matters for UPSC>",
  "upsc_angle": "<GS paper number + named syllabus topic>",
  "chips": ["<emoji+label>", "<emoji+label>", "<emoji+label>"],
  "explore_more": [{{"label": "<source>", "url": "<URL>"}}, {{"label": "<source>", "url": "<URL>"}}]
}}

Rules:
- Within each key, the 3 entries must vary in focus (e.g. for polity: one on Parliament, one on courts, one on elections).
- At least 1 of the 3 entries per key should tie to the recent news headlines provided.
- Simple English. Explain all acronyms on first use.
- upsc_angle must cite GS paper number and a named syllabus topic.
- "explore_more": generate 2-3 reference links. Use Google News (https://news.google.com/search?q=URL_ENCODED_QUERY), Wikipedia (https://en.wikipedia.org/wiki/Special:Search?search=URL_ENCODED_TOPIC), and PIB India (https://pib.gov.in/search/rss_gen.aspx?keyword=URL_ENCODED_TOPIC) for India-focused topics. URL-encode all query terms (spaces → +). Real working URLs only.
- Return ONLY valid JSON. No markdown fences. No extra text.
"""


async def generate_culture_section(date: str, news_headlines: str, api_key: str) -> list:
    """Call Gemini to generate 3 fresh culture entries covering diverse global domains."""
    prompt = _CULTURE_PROMPT.format(date=date, news_headlines=news_headlines)
    text = await _call_gemini(api_key, prompt)
    result = json.loads(_extract_json_array(text))
    if isinstance(result, dict):
        result = list(result.values())[0] if result else []
    return result


async def generate_person_section(date: str, news_headlines: str, api_key: str) -> list:
    """Call Gemini to generate 3 diverse Person of the Day profiles."""
    prompt = _PERSON_PROMPT.format(date=date, news_headlines=news_headlines)
    text = await _call_gemini(api_key, prompt)
    result = json.loads(_extract_json_array(text))
    if isinstance(result, dict):
        result = list(result.values())[0] if result else []
    return result


async def generate_topic5_section(date: str, news_headlines: str, api_key: str) -> dict:
    """Call Gemini to generate all 6 Topic5 keys with 3 fresh entries each."""
    prompt = _TOPIC5_PROMPT.format(date=date, news_headlines=news_headlines)
    text = await _call_gemini(api_key, prompt)
    return json.loads(_extract_json(text))


async def generate_economy_section(
    date: str,
    usd_inr: float,
    gdp_pct: float,
    gdp_year: str,
    world_news: list[dict],
    india_news: list[dict],
    api_key: str,
) -> dict:
    """Call Gemini to produce a rich economy section with snapshot + stories."""
    def _fmt_headlines(articles: list[dict]) -> str:
        if not articles:
            return "(none available)"
        return "\n".join(
            f"- {a['title']} ({a['source']['name']})"
            for a in articles[:3]
        )

    prompt = _ECONOMY_PROMPT.format(
        date=date,
        usd_inr=usd_inr,
        gdp_pct=gdp_pct,
        gdp_year=gdp_year,
        world_headlines=_fmt_headlines(world_news),
        india_headlines=_fmt_headlines(india_news),
    )
    text = await _call_gemini(api_key, prompt)
    return json.loads(_extract_json(text))
