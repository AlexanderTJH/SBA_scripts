"""Collect ALL upcoming conference deadlines into data/conferences.json.

Keyword filtering no longer happens here: the dashboard (index.html) filters
in the browser, so every user can keep their own keywords without re-running
this script.

Sources:
  * sec-deadlines  (security / privacy / crypto conferences and workshops)
  * huggingface/ai-deadlines  (AI / ML conferences; successor of the
    discontinued paperswithcode/ai-deadlines list)
"""
from datetime import date, datetime, timezone
import glob
import io
import json
import os
import re
import sys
import tarfile
import urllib.request

import yaml

SEC_URL = "https://raw.githubusercontent.com/sec-deadlines/sec-deadlines.github.io/master/_data/conferences.yml"
HF_TARBALL_URL = "https://codeload.github.com/huggingface/ai-deadlines/tar.gz/refs/heads/main"
HF_DATA_PREFIX = "src/data/conferences/"
OUTPUT_PATH = "data/conferences.json"

# Fields that never describe the topic of a conference (dates, links, places).
EXCLUDED_FIELDS = {
    "link", "dblp", "place", "location", "timezone", "date", "deadline", "deadlines",
    "abstract_deadline", "start", "end", "year", "hindex", "city", "country", "venue",
    "id", "era_rating", "rankings", "timezone_submission",
}

HTTP_HEADERS = {"User-Agent": "Mozilla/5.0 (MLDM tracker)"}


def http_get(url):
    req = urllib.request.Request(url, headers=HTTP_HEADERS)
    with urllib.request.urlopen(req, timeout=60) as response:
        return response.read()


def parse_date(raw):
    """Return a date from a YAML date/datetime/string, or None."""
    if not raw:
        return None
    if isinstance(raw, datetime):
        return raw.date()
    if isinstance(raw, date):
        return raw
    match = re.search(r"(\d{4}-\d{2}-\d{2})", str(raw))
    if not match:
        return None
    try:
        return datetime.strptime(match.group(1), "%Y-%m-%d").date()
    except ValueError:
        return None


def clean_text(value):
    text = re.sub(r"<[^>]+>", " ", str(value))
    return re.sub(r"\s+", " ", text).strip()


def build_search_text(conf):
    """All descriptive fields in lower case; hyphens/underscores become spaces
    so that a tag like 'machine-learning' matches the keyword 'machine learning'."""
    parts = []
    for key, value in conf.items():
        if key in EXCLUDED_FIELDS or value is None or isinstance(value, dict):
            continue
        if isinstance(value, list):
            parts.extend(str(v) for v in value if not isinstance(v, dict))
        else:
            parts.append(str(value))
    text = clean_text(" ".join(parts)).lower()
    text = re.sub(r"[-_/]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def conference_dates(conf):
    if conf.get("date"):
        return str(conf["date"]).strip()
    start, end = conf.get("start"), conf.get("end")
    if start and end and str(start) != str(end):
        return f"{start} to {end}"
    return str(start or "TBA")


# --------------------------------------------------------------------------
# Source 1: sec-deadlines (one file, 'deadline' is a list of strings)
# --------------------------------------------------------------------------
def load_sec_conferences():
    data = yaml.safe_load(http_get(SEC_URL).decode("utf-8")) or []
    rows = []
    for conf in data:
        if not isinstance(conf, dict):
            continue
        deadlines = conf.get("deadline") or []
        if not isinstance(deadlines, list):
            deadlines = [deadlines]
        abstracts = conf.get("abstract_deadline") or []
        if not isinstance(abstracts, list):
            abstracts = [abstracts] * len(deadlines)

        tags = conf.get("tags") or []
        category = ", ".join(str(t) for t in tags) if isinstance(tags, list) else str(tags)
        name = str(conf.get("name") or "Unknown").strip()
        description = str(conf.get("description") or "").strip()

        for idx, deadline in enumerate(deadlines):
            abstract = abstracts[idx] if idx < len(abstracts) and abstracts[idx] else "N/A"
            rows.append({
                "Title": f"{name} {conf.get('year', '')}".strip(),
                "FullName": description,
                "Deadline": str(deadline).strip(),
                "AbstractDeadline": str(abstract).strip(),
                "ConferenceDate": conference_dates(conf),
                "Location": str(conf.get("place") or "TBA").strip(),
                "Category": category,
                "Url": str(conf.get("link") or "").strip(),
                "Source": "sec-deadlines",
                "SearchText": build_search_text(conf),
            })
    return rows


# --------------------------------------------------------------------------
# Source 2: huggingface/ai-deadlines (one YAML file per conference series,
# 'deadlines' is a list of {type, label, date, timezone})
# --------------------------------------------------------------------------
def iter_hf_yaml_files():
    """Yield YAML texts. HF_DEADLINES_DIR can point to a local checkout (for testing)."""
    local_dir = os.environ.get("HF_DEADLINES_DIR")
    if local_dir:
        for path in sorted(glob.glob(os.path.join(local_dir, HF_DATA_PREFIX, "*.yml"))):
            with open(path, encoding="utf-8") as f:
                yield f.read()
        return
    with tarfile.open(fileobj=io.BytesIO(http_get(HF_TARBALL_URL)), mode="r:gz") as tar:
        for member in tar.getmembers():
            name = member.name.split("/", 1)[-1]  # strip "ai-deadlines-main/"
            if member.isfile() and name.startswith(HF_DATA_PREFIX) and name.endswith(".yml"):
                yield tar.extractfile(member).read().decode("utf-8")


def load_hf_conferences():
    rows = []
    for text in iter_hf_yaml_files():
        try:
            entries = yaml.safe_load(text) or []
        except yaml.YAMLError as e:
            print(f"Warning: skipping unreadable HF file ({e})")
            continue
        for conf in entries if isinstance(entries, list) else []:
            if not isinstance(conf, dict):
                continue
            deadlines = [d for d in conf.get("deadlines") or [] if isinstance(d, dict)]
            papers = [d for d in deadlines if d.get("type") in ("paper", "submission")]
            abstracts = sorted(
                (parse_date(d.get("date")), str(d.get("date")))
                for d in deadlines
                if d.get("type") == "abstract" and parse_date(d.get("date"))
            )
            location = ", ".join(str(conf[k]) for k in ("city", "country") if conf.get(k)) or str(conf.get("venue") or "TBA")
            tags = conf.get("tags") or []
            category = ", ".join(str(t) for t in tags) if isinstance(tags, list) else str(tags)

            for paper in papers:
                paper_dt = parse_date(paper.get("date"))
                abstract = "N/A"
                for abs_dt, abs_raw in abstracts:
                    if paper_dt and abs_dt <= paper_dt:
                        abstract = abs_raw
                label = str(paper.get("label") or "").strip()
                suffix = f" ({label})" if len(papers) > 1 and label else ""
                rows.append({
                    "Title": f"{conf.get('title', 'Unknown')} {conf.get('year', '')}{suffix}".strip(),
                    "FullName": str(conf.get("full_name") or "").strip(),
                    "Deadline": str(paper.get("date")).strip(),
                    "AbstractDeadline": abstract,
                    "ConferenceDate": conference_dates(conf),
                    "Location": location,
                    "Category": category,
                    "Url": str(conf.get("link") or "").strip(),
                    "Source": "huggingface/ai-deadlines",
                    "SearchText": build_search_text(conf),
                })
    return rows


def main():
    rows, failures = [], 0
    for loader in (load_sec_conferences, load_hf_conferences):
        try:
            loaded = loader()
            print(f"{loader.__name__}: {len(loaded)} deadline rows")
            rows.extend(loaded)
        except Exception as e:  # keep going with the other source
            failures += 1
            print(f"Error in {loader.__name__}: {e}")

    if failures == 2:
        # Both sources down: keep last week's file instead of publishing nothing.
        print("All sources failed - leaving existing data file untouched.")
        sys.exit(1)

    today = datetime.now(timezone.utc).date()
    upcoming, seen = [], set()
    for row in rows:
        dl = parse_date(row["Deadline"])
        if dl is None or dl < today:
            continue
        key = (row["Title"], row["Deadline"])
        if key in seen:
            continue
        seen.add(key)
        upcoming.append(row)

    upcoming.sort(key=lambda r: (str(parse_date(r["Deadline"])), r["Title"]))
    os.makedirs(os.path.dirname(OUTPUT_PATH), exist_ok=True)
    with open(OUTPUT_PATH, "w", encoding="utf-8") as f:
        json.dump(
            {"generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "items": upcoming},
            f, ensure_ascii=False, separators=(",", ":"),
        )
    print(f"Saved {len(upcoming)} upcoming conference deadlines to {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
