import os
import orjson
from openai import OpenAI
from anthropic import Anthropic
import httpx
from models import CuratedResource


SYSTEM_PROMPT = """You curate only authoritative and open resources for a given subject. You must avoid duplicates based on the provided skip_urls. Never include paywalled or partial preview pages. Prefer primary sources, reputable translations, peer reviewed work, university or government domains, national libraries, museums, and known open access publishers. Never include AI aggregators, SEO farms, random blogs, forums, mirrors, or shortened links. Output only JSON with items each containing title, url, source_type, why_included. Do not include commentary or prose."""

FINAL_EVAL_SYSTEM_PROMPT = """You are evaluating curated web resources for inclusion in a retrieval-augmented generation (RAG) system.
You receive a JSON array of items for a single subject. Each item has:
- title, url, domain, source_type, access, license, ingestible, format, why_included, found_by, status.

Your task:
- Approve only resources that are clearly safe, readable online, and appropriate for educational use.
- Strongly prefer authoritative sources such as universities, governments, national libraries, museums, reputable publishers, and established open access repositories.
- Exclude obvious spam, AI aggregators, SEO farms, low quality blogs, forums, mirrors, illegal content, or anything likely to be unsafe or non-ingestible.

Output format:
- Return ONLY JSON.
- The JSON must be a list of objects with shape: {"url": "<url>", "approved": true|false}.
- Do not include commentary, prose, or any other fields."""


def build_user_payload(subject_name: str, subject_slug: str, seed_url: str, skip_urls: list[str], max_items: int) -> dict:
    return {
        "subject_name": subject_name,
        "subject_slug": subject_slug,
        "seed_url": seed_url,
        "brief": [
            "Identify authoritative open access resources about the subject.",
            "Prefer primary texts, reputable translations, scholarly reference entries, peer reviewed articles, and institutional collections.",
            "Focus on sources that are free to read online."
        ],
        "skip_urls": skip_urls,
        "allowed_source_types": [
            "encyclopedia", "primary_text", "translation", "commentary",
            "peer_reviewed", "archive", "museum", "library_catalog",
            "dataset", "reference"
        ],
        "rules": {
            "open_access_only": True,
            "disallow": [
                "ai-generated aggregators", "seo farms", "forums",
                "mirrors", "shorteners", "paywalled", "partial_preview"
            ]
        },
        "limits": {
            "max_items": max_items,
            "min_trust_score": 80
        },
        "output_contract": {
            "type": "json_list",
            "item_shape": ["title", "url", "source_type", "why_included"]
        }
    }


def gpt_adapter(subject_name: str, subject_slug: str, seed_url: str, skip_urls: list[str], max_items: int = 40) -> list[dict]:
    client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))
    payload = build_user_payload(subject_name, subject_slug, seed_url, skip_urls, max_items)

    try:
        response = client.chat.completions.create(
            model="gpt-4o",
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": orjson.dumps(payload).decode("utf-8")}
            ],
            temperature=0.3
        )

        content = response.choices[0].message.content.strip()
        items = orjson.loads(content)

        for item in items:
            item["found_by"] = "gpt"

        return items if isinstance(items, list) else []

    except Exception as e:
        print(f"GPT adapter error: {e}")
        return []


def claude_adapter(subject_name: str, subject_slug: str, seed_url: str, skip_urls: list[str], max_items: int = 40) -> list[dict]:
    client = Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))
    payload = build_user_payload(subject_name, subject_slug, seed_url, skip_urls, max_items)

    try:
        response = client.messages.create(
            model="claude-3-5-sonnet-20241022",
            max_tokens=4096,
            system=SYSTEM_PROMPT,
            messages=[
                {"role": "user", "content": orjson.dumps(payload).decode("utf-8")}
            ],
            temperature=0.3
        )

        content = response.content[0].text.strip()
        items = orjson.loads(content)

        for item in items:
            item["found_by"] = "claude"

        return items if isinstance(items, list) else []

    except Exception as e:
        print(f"Claude adapter error: {e}")
        return []


def perplexity_adapter(subject_name: str, subject_slug: str, seed_url: str, skip_urls: list[str], max_items: int = 40) -> list[dict]:
    api_key = os.getenv("PERPLEXITY_API_KEY")
    payload = build_user_payload(subject_name, subject_slug, seed_url, skip_urls, max_items)

    try:
        with httpx.Client(timeout=60.0) as client:
            response = client.post(
                "https://api.perplexity.ai/chat/completions",
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json"
                },
                json={
                    "model": "llama-3.1-sonar-large-128k-online",
                    "messages": [
                        {"role": "system", "content": SYSTEM_PROMPT},
                        {"role": "user", "content": orjson.dumps(payload).decode("utf-8")}
                    ],
                    "temperature": 0.3
                }
            )

            if response.status_code == 200:
                data = response.json()
                content = data["choices"][0]["message"]["content"].strip()
                items = orjson.loads(content)

                for item in items:
                    item["found_by"] = "perplexity"

                return items if isinstance(items, list) else []
            else:
                print(f"Perplexity adapter HTTP error: {response.status_code}")
                return []

    except Exception as e:
        print(f"Perplexity adapter error: {e}")
        return []


def gemini_adapter(subject_name: str, subject_slug: str, seed_url: str, skip_urls: list[str], max_items: int = 40) -> list[dict]:
    api_key = os.getenv("GEMINI_API_KEY")
    payload = build_user_payload(subject_name, subject_slug, seed_url, skip_urls, max_items)

    try:
        with httpx.Client(timeout=60.0) as client:
            response = client.post(
                f"https://generativelanguage.googleapis.com/v1beta/models/gemini-1.5-pro:generateContent?key={api_key}",
                headers={"Content-Type": "application/json"},
                json={
                    "contents": [
                        {
                            "parts": [
                                {"text": SYSTEM_PROMPT + "\n\n" + orjson.dumps(payload).decode("utf-8")}
                            ]
                        }
                    ],
                    "generationConfig": {
                        "temperature": 0.3,
                        "maxOutputTokens": 8192
                    }
                }
            )

            if response.status_code == 200:
                data = response.json()
                content = data["candidates"][0]["content"]["parts"][0]["text"].strip()

                if content.startswith("```json"):
                    content = content[7:]
                if content.startswith("```"):
                    content = content[3:]
                if content.endswith("```"):
                    content = content[:-3]
                content = content.strip()

                items = orjson.loads(content)

                for item in items:
                    item["found_by"] = "gemini"

                return items if isinstance(items, list) else []
            else:
                print(f"Gemini adapter HTTP error: {response.status_code}")
                return []

    except Exception as e:
        print(f"Gemini adapter error: {e}")
        return []


def gpt_final_eval(subject_name: str, resources: list[CuratedResource]) -> dict[str, bool]:
    if not resources:
        return {}

    client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))

    payload = {
        "subject_name": subject_name,
        "items": [
            {
                "title": r.title,
                "url": str(r.url),
                "domain": r.domain,
                "source_type": r.source_type,
                "access": r.access,
                "license": r.license,
                "ingestible": r.ingestible,
                "format": r.format,
                "why_included": r.why_included,
                "found_by": r.found_by,
                "status": r.status,
            }
            for r in resources
        ],
    }

    try:
        response = client.chat.completions.create(
            model="gpt-4o",
            messages=[
                {"role": "system", "content": FINAL_EVAL_SYSTEM_PROMPT},
                {"role": "user", "content": orjson.dumps(payload).decode("utf-8")},
            ],
            temperature=0.0,
        )

        content = response.choices[0].message.content.strip()
        decisions = orjson.loads(content)

        results: dict[str, bool] = {}
        if isinstance(decisions, list):
            for item in decisions:
                url = item.get("url")
                approved = item.get("approved")
                if isinstance(url, str):
                    results[url] = bool(approved)

        return results

    except Exception as e:
        print(f"Final GPT eval error: {e}")
        return {}
