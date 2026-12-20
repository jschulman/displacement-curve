#!/usr/bin/env python3
"""
Pricing Shift Collector for the Displacement Curve (Signal 10, UNSCORED).

Counts the distinct companies whose SEC annual and quarterly reports discuss
outcome-based pricing, using EDGAR full-text search. A phrase match is only a
candidate: each matching passage is extracted and looked up in a hand-maintained
label ledger (data/pricing/labels.json). A passage with no label is reported as
`unreviewed` and never counted as adoption.

Labels:
  adopted    - the filer says it prices, or is paid, this way
  exploring  - the filer says it is testing, planning or moving toward it
  risk       - the filer names it as a risk or a market shift, without saying it
               prices this way itself
  noise      - unrelated to how the filer prices its own work

Any failed or incomplete SEC response aborts the run before anything is written,
so a partial collection can never look like a falling count.

Usage:
  python collectors/pricing_shift.py              # live (SEC EDGAR)
  python collectors/pricing_shift.py --mock       # offline sample, no network
"""

import argparse
import hashlib
import html
import json
import os
import re
import sys
import time
from datetime import date, datetime, timedelta, timezone

import requests

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.environ.get("DC_DATA_DIR") or os.path.join(BASE_DIR, "data")
RAW_DIR = os.path.join(DATA_DIR, "pricing", "raw")
OUTPUT_PATH = os.path.join(DATA_DIR, "pricing", "processed", "pricing_shift.json")
LABELS_PATH = os.path.join(DATA_DIR, "pricing", "labels.json")

SEARCH_URL = "https://efts.sec.gov/LATEST/search-index"
ARCHIVE_URL = "https://www.sec.gov/Archives/edgar/data/{cik}/{adsh}/{name}"

# Declared up front. Changing this list changes what the series means, so any
# edit must be noted in METHODOLOGY.md and the whole history re-collected.
PHRASES = [
    "outcome-based pricing",
    "outcome-based fees",
    "outcome-based contracts",
    "outcome-based commercial models",
    "outcome-based billing",
    "results-as-a-service",
]
FORMS = ("10-K", "10-Q", "20-F")

LABELS = ("adopted", "exploring", "risk", "noise")  # strongest first
UNREVIEWED = "unreviewed"
SEGMENTS = ("services", "software", "other")

# Drug and device makers use "outcome-based contracts" for payer rebates tied to
# patient outcomes, which has nothing to do with labor. SIC 2833-2836 pharma,
# 384x/3851 devices, 5047/5122 medical and drug wholesale, 80xx health services.
HEALTH_SIC = re.compile(r"^(283[3-6]|384\d|3851|5047|5122|80\d\d)$")

FIRST_QUARTER = "2022-Q4"
PAGE_SIZE = 100
MAX_RETRIES = 4
CONTEXT_CHARS = 350

try:
    from collectors.sec_ua import sec_user_agent
except ImportError:
    from sec_ua import sec_user_agent


class CollectionError(RuntimeError):
    """The SEC response was missing or incomplete; nothing may be published."""


# ---------------------------------------------------------------------------
# SEC access
# ---------------------------------------------------------------------------

def sec_get(url, params=None):
    headers = {"User-Agent": sec_user_agent(url)}
    last = None
    for attempt in range(1, MAX_RETRIES + 1):
        time.sleep(0.15)  # SEC fair-access limit is 10 requests/second
        try:
            resp = requests.get(url, params=params, headers=headers, timeout=60)
            resp.raise_for_status()
            return resp
        except requests.RequestException as exc:
            last = type(exc).__name__
            status = getattr(getattr(exc, "response", None), "status_code", "")
            print(f"  SEC request failed ({last} {status}) attempt {attempt}/{MAX_RETRIES}")
            time.sleep(2 * attempt)
    raise CollectionError(f"SEC request failed after {MAX_RETRIES} attempts: {last}")


def search(phrase, start, end, get=sec_get):
    """Return every full-text hit for `phrase`, or raise if the set is incomplete."""
    hits, offset, total = [], 0, None
    while total is None or offset < total:
        body = get(SEARCH_URL, params={
            "q": f'"{phrase}"', "forms": ",".join(FORMS), "dateRange": "custom",
            "startdt": start, "enddt": end, "from": offset,
        }).json()
        block = body.get("hits") if isinstance(body, dict) else None
        if not isinstance(block, dict) or "total" not in block or body.get("timed_out"):
            raise CollectionError(f"Unexpected search response for '{phrase}'")
        total = block["total"]["value"]
        page = block.get("hits") or []
        if not page:
            break
        hits.extend(page)
        offset += len(page)
    if len(hits) < (total or 0):
        raise CollectionError(f"'{phrase}': got {len(hits)} of {total} hits")
    return hits


def fetch_document(cik, adsh, name):
    cache = os.path.join(RAW_DIR, f"{adsh}_{os.path.basename(name)}")
    if os.path.exists(cache):
        with open(cache, encoding="utf-8") as f:
            return f.read()
    text = sec_get(ARCHIVE_URL.format(cik=int(cik), adsh=adsh.replace("-", ""), name=name)).text
    os.makedirs(RAW_DIR, exist_ok=True)
    with open(cache, "w", encoding="utf-8") as f:
        f.write(text)
    return text


# ---------------------------------------------------------------------------
# Passages and labels
# ---------------------------------------------------------------------------

def to_text(markup):
    markup = re.sub(r"(?is)<(script|style|ix:header)\b.*?</\1>", " ", markup)
    text = html.unescape(re.sub(r"<[^>]+>", " ", markup))
    text = re.sub(r"[\u2010-\u2015\u2212]", "-", text).replace("\u2019", "'")
    text = re.sub(r"\s+", " ", text)
    # Page furniture lands mid-sentence and would give boilerplate a new id each filing.
    text = re.sub(r"(- ?)?\b\d{1,3}( ?-)? Table of Contents ", "", text)
    return text.strip()


def phrase_pattern(phrase):
    return re.compile(r"[\s-]+".join(re.escape(p) for p in re.split(r"[\s-]+", phrase)), re.I)


def sentence_around(text, start, end):
    """The sentence containing [start, end), bounded by CONTEXT_CHARS each side."""
    lo, hi = max(0, start - CONTEXT_CHARS), min(len(text), end + CONTEXT_CHARS)
    before = list(re.finditer(r"[.!?]\s+(?=[A-Z])", text[lo:start]))
    after = re.search(r"[.!?](?=\s+[A-Z]|$)", text[end:hi])
    s = lo + before[-1].end() if before else lo
    e = end + after.end() if after else hi
    return text[s:e].strip()


def passage_id(cik, sentence):
    """Stable across filings, so boilerplate repeated next quarter keeps its label."""
    norm = re.sub(r"[^a-z]+", " ", sentence.lower()).strip()
    return f"{int(cik)}-{hashlib.sha256(norm.encode()).hexdigest()[:12]}"


def extract_passages(cik, text):
    found = {}
    for phrase in PHRASES:
        for m in phrase_pattern(phrase).finditer(text):
            sentence = sentence_around(text, m.start(), m.end())
            found.setdefault(passage_id(cik, sentence), sentence)
    return found


def load_labels(path=LABELS_PATH):
    with open(path, encoding="utf-8") as f:
        ledger = json.load(f)
    for pid, entry in ledger["passages"].items():
        if entry.get("label") not in LABELS:
            raise ValueError(f"labels.json: {pid} has invalid label {entry.get('label')!r}")
    for cik, entry in ledger["filers"].items():
        if entry.get("segment") not in SEGMENTS:
            raise ValueError(f"labels.json: filer {cik} has invalid segment")
    return ledger


def strongest(labels):
    """A reviewed label outranks `unreviewed`; among reviewed, LABELS order wins."""
    for label in LABELS[:-1]:
        if label in labels:
            return label
    return UNREVIEWED if UNREVIEWED in labels else "noise"


# ---------------------------------------------------------------------------
# Collection and aggregation
# ---------------------------------------------------------------------------

def collect(start, end, ledger):
    documents = {}
    for phrase in PHRASES:
        hits = search(phrase, start, end)
        print(f"  '{phrase}': {len(hits)} documents")
        for hit in hits:
            documents.setdefault(hit["_id"], hit["_source"])

    filings, excluded = [], 0
    for doc_id, src in sorted(documents.items()):
        sic = (src.get("sics") or [""])[0]
        if HEALTH_SIC.match(sic):
            excluded += 1
            continue
        cik = src["ciks"][0].lstrip("0")
        adsh, name = doc_id.split(":", 1)
        passages = extract_passages(cik, to_text(fetch_document(cik, adsh, name)))
        rows = [{
            "id": pid,
            "text": text,
            "label": ledger["passages"].get(pid, {}).get("label", UNREVIEWED),
        } for pid, text in sorted(passages.items())]
        filer = ledger["filers"].get(cik, {})
        filings.append({
            "cik": cik,
            "filer": re.sub(r"\s*\(.*$", "", src["display_names"][0]).strip(),
            "segment": filer.get("segment", "other"),
            "sic": sic,
            "form": src.get("form"),
            "file_type": src.get("file_type"),
            "filed": src["file_date"],
            "url": ARCHIVE_URL.format(cik=cik, adsh=adsh.replace("-", ""), name=name),
            # A hit whose phrase we cannot relocate stays visible as unreviewed.
            "label": strongest({r["label"] for r in rows} or {UNREVIEWED}),
            "passages": rows,
        })
    return filings, excluded


def quarter_end(year, q):
    nxt = date(year + (q == 4), 1 if q == 4 else q * 3 + 1, 1)
    return nxt - timedelta(days=1)


def build_quarters(as_of):
    y, q = int(FIRST_QUARTER[:4]), int(FIRST_QUARTER[-1])
    out = []
    while date(y, (q - 1) * 3 + 1, 1) <= as_of:
        end = quarter_end(y, q)
        out.append((f"{y}-Q{q}", min(end, as_of), as_of < end))
        y, q = (y + 1, 1) if q == 4 else (y, q + 1)
    return out


def aggregate(filings, as_of):
    """Distinct filers per trailing 12 months, so annual filers count in every quarter."""
    series = []
    for name, end, partial in build_quarters(as_of):
        start = date(end.year - 1, end.month, 28 if (end.month, end.day) == (2, 29) else end.day)
        best = {}
        for f in filings:
            if start < date.fromisoformat(f["filed"]) <= end:
                best.setdefault(f["cik"], {"labels": set(), "segment": f["segment"]})["labels"].add(f["label"])
        counts = dict.fromkeys((*LABELS, UNREVIEWED), 0)
        adopted = dict.fromkeys(SEGMENTS, 0)
        for info in best.values():
            label = strongest(info["labels"])
            counts[label] += 1
            if label == "adopted":
                adopted[info["segment"]] += 1
        series.append({
            "quarter": name, "window_end": end.isoformat(), "partial": partial,
            **counts, "adopted_by_segment": adopted,
        })
    return series


def build_output(filings, excluded, as_of, mock=False):
    return {
        "metadata": {
            "source": "SEC EDGAR full-text search",
            "last_updated": as_of.isoformat(),
            "mock": mock,
            "scored": False,
            "unit": "distinct filers, trailing 12 months",
            "phrases": PHRASES,
            "forms": list(FORMS),
            "health_sector_documents_excluded": excluded,
            "unreviewed_passages": len({
                p["id"] for f in filings for p in f["passages"] if p["label"] == UNREVIEWED
            }),
        },
        "quarterly": aggregate(filings, as_of),
        "filings": sorted(filings, key=lambda f: (f["filed"], f["cik"]), reverse=True),
    }


def generate_mock(as_of):
    def row(cik, name, segment, filed, label):
        return {"cik": cik, "filer": name, "segment": segment, "sic": "7371", "form": "10-K",
                "file_type": "10-K", "filed": filed, "url": "https://example.com/", "label": label,
                "passages": [{"id": f"{cik}-mock", "text": "Mock passage.", "label": label}]}
    return build_output([
        row("1", "Mock Services Co", "services", "2023-02-15", "adopted"),
        row("1", "Mock Services Co", "services", "2024-02-15", "adopted"),
        row("2", "Mock Software Co", "software", "2024-05-10", "exploring"),
        row("3", "Mock Risk Co", "software", "2024-08-10", "risk"),
    ], 0, as_of, mock=True)


def save_json(data, path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = f"{path}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
        f.write("\n")
    os.replace(tmp, path)
    print(f"  Saved {path} ({os.path.getsize(path)} bytes)")


def main():
    parser = argparse.ArgumentParser(description="Pricing Shift Collector (SEC EDGAR full-text search)")
    parser.add_argument("--mock", action="store_true", help="Write sample data without network access")
    args = parser.parse_args()
    as_of = datetime.now(timezone.utc).date()

    print(f"Pricing Shift Collector\n  Mode: {'MOCK' if args.mock else 'LIVE (SEC EDGAR)'}")
    if args.mock:
        data = generate_mock(as_of)
    else:
        try:
            # The first quarter's trailing window reaches back twelve months.
            filings, excluded = collect("2022-01-01", as_of.isoformat(), load_labels())
        except CollectionError as exc:
            print(f"  ERROR: {exc}. Nothing written.")
            sys.exit(1)
        data = build_output(filings, excluded, as_of)
        waiting = data["metadata"]["unreviewed_passages"]
        if waiting:
            print(f"  NOTE: {waiting} passages need a label in data/pricing/labels.json")
    save_json(data, OUTPUT_PATH)


if __name__ == "__main__":
    main()
