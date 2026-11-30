"""Collect ALL open and forthcoming EU funding calls into data/eu_calls.json.

Keyword filtering no longer happens here: the dashboard (index.html) filters
in the browser, so every user can keep their own keywords without re-running
this script. Each call carries a 'SearchText' field for that matching.
"""
from datetime import datetime, timezone
import html
import json
import os
import re
import sys

import requests

SEARCH_API_URL = "https://api.tech.ec.europa.eu/search-api/prod/rest/search"
FACET_API_URL = "https://api.tech.ec.europa.eu/search-api/prod/rest/facet"
OUTPUT_PATH = "data/eu_calls.json"
MAX_SEARCH_TEXT = 20000  # characters kept per call for keyword matching

def clean_html(raw_text):
    """Strip HTML tags, decode entities (&nbsp;), and normalize whitespace."""
    if not raw_text:
        return ""
    unescaped = html.unescape(str(raw_text))
    no_tags = re.sub(r"<[^>]+>", " ", unescaped)
    return re.sub(r"\s+", " ", no_tags).strip()

def build_search_text(sections):
    """Lower-case plain text of all descriptive sections, without repeats.
    Hyphens become spaces so 'privacy-preserving' matches 'privacy preserving'."""
    collected = ""
    for section in sections:
        if isinstance(section, list):
            section = " ".join(str(s) for s in section)
        text = clean_html(section).lower()
        text = re.sub(r"\s+", " ", re.sub(r"[-_/]+", " ", text)).strip()
        if text and text not in collected:
            collected = f"{collected} {text}".strip()
    return collected[:MAX_SEARCH_TEXT]

def extract_field(item, keys, default="N/A"):
    """Safely extract field values from root or nested metadata dicts."""
    for k in keys:
        if k in item and item[k]:
            val = item[k]
            return val[0] if isinstance(val, list) else str(val)
    meta = item.get("metadata", {})
    if isinstance(meta, dict):
        for k in keys:
            if k in meta and meta[k]:
                val = meta[k]
                return val[0] if isinstance(val, list) else str(val)
    return default

def fetch_facet_lookup(query_dict):
    """Query the SEDIA Facet API to map numeric reference codes to human-readable labels."""
    lookup = {
        "31094501": "Open",
        "31094502": "Forthcoming",
        "43108390": "Horizon Europe (HORIZON)"
    }

    params = {"apiKey": "SEDIA", "text": "***"}
    files = {
        "query": ("blob", json.dumps(query_dict), "application/json"),
        "languages": ("blob", json.dumps(["en"]), "application/json")
    }

    try:
        response = requests.post(FACET_API_URL, params=params, files=files, timeout=30)
        response.raise_for_status()
        data = response.json()

        for facet in data.get("facets", []):
            for entry in facet.get("values", []):
                code = str(
                    entry.get("rawValue")
                    or entry.get("code")
                    or entry.get("id")
                    or ""
                ).strip()
                label = str(
                    entry.get("value")
                    or entry.get("description")
                    or entry.get("label")
                    or ""
                ).strip()
                if code and label:
                    lookup[code] = label
    except Exception as e:
        print(f"Warning: Facet API lookup failed, using fallback labels ({e})")

    return lookup

def fetch_eu_calls():
    query_dict = {
        "bool": {
            "must": [
                {"terms": {"type": ["1", "2", "8"]}},
                {"terms": {"status": ["31094501", "31094502"]}}
            ]
        }
    }
    sort_dict = {"field": "startDate", "order": "DESC"}

    facet_lookup = fetch_facet_lookup(query_dict)

    all_calls = []
    seen_ids = set()
    page = 1
    page_size = 100

    while True:
        params = {
            "apiKey": "SEDIA",
            "text": "***",
            "pageSize": str(page_size),
            "pageNumber": str(page)
        }
        files = {
            "query": ("blob", json.dumps(query_dict), "application/json"),
            "languages": ("blob", json.dumps(["en"]), "application/json"),
            "sort": ("blob", json.dumps(sort_dict), "application/json")
        }

        try:
            response = requests.post(SEARCH_API_URL, params=params, files=files, timeout=30)
            response.raise_for_status()
            res_data = response.json()
        except Exception as e:
            # Raise so that last week's file is kept instead of incomplete data.
            raise RuntimeError(f"Error fetching EU calls on page {page}: {e}") from e

        results = res_data.get("results", [])
        if not results:
            break

        for item in results:
            lang = extract_field(item, ["language"], "en").lower()
            if lang != "en":
                continue

            meta = item.get("metadata", {}) if isinstance(item.get("metadata"), dict) else {}

            searchable_text = build_search_text([
                item.get("title", ""),
                meta.get("title", ""),
                meta.get("keywords", ""),
                item.get("summary", ""),
                meta.get("descriptionByte", ""),
                item.get("content", ""),
            ])

            topic_id = extract_field(item, ["identifier", "callIdentifier", "rcn"], "N/A").strip()
            if topic_id in seen_ids:
                continue
            seen_ids.add(topic_id)

            title = clean_html(extract_field(item, ["title", "callTitle"], "EU Funding Call"))
            deadline = extract_field(item, ["deadlineDate", "plannedOpeningDate"], "See Call Page")

            status_code = extract_field(item, ["status", "statusCode"], "").strip()
            status_label = facet_lookup.get(
                status_code,
                "Open" if "31094501" in status_code else "Forthcoming"
            )

            prog_code = extract_field(item, ["frameworkProgramme"], "").strip()
            programme_label = facet_lookup.get(
                prog_code,
                extract_field(item, ["programmePeriod"], "EU Funding Programme")
            )

            api_url = extract_field(item, ["url"], "")
            if api_url.startswith("http"):
                topic_url = api_url
            elif topic_id != "N/A":
                topic_url = f"https://ec.europa.eu/info/funding-tenders/opportunities/portal/screen/opportunities/topic-details/{topic_id.lower()}"
            else:
                topic_url = "https://ec.europa.eu/info/funding-tenders/opportunities/portal/screen/opportunities/calls-for-proposals"

            all_calls.append({
                "Title": title[:250],
                "TopicID": topic_id,
                "Deadline": str(deadline),
                "Status": status_label,
                "Programme": programme_label,
                "Url": topic_url,
                "SearchText": searchable_text
            })

        total_results = res_data.get("totalResults", 0)
        if page * page_size >= total_results:
            break
        page += 1

    return all_calls

if __name__ == "__main__":
    try:
        calls_data = fetch_eu_calls()
    except Exception as e:
        print(f"{e}\nLeaving existing data file untouched.")
        sys.exit(1)
    if not calls_data:
        print("The EU API returned no calls - leaving existing data file untouched.")
        sys.exit(1)

    os.makedirs(os.path.dirname(OUTPUT_PATH), exist_ok=True)
    with open(OUTPUT_PATH, "w", encoding="utf-8") as f:
        json.dump(
            {"generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "items": calls_data},
            f, ensure_ascii=False, separators=(",", ":"),
        )
    size_mb = os.path.getsize(OUTPUT_PATH) / 1e6
    print(f"Saved {len(calls_data)} EU calls to {OUTPUT_PATH} ({size_mb:.1f} MB)")
