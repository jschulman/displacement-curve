#!/usr/bin/env python3
"""
Generate agent-readable primary-source surfaces for The Displacement Curve:
  - docs/llms.txt
  - docs/v1/displacement.json
  - docs/v1/displacement.md

Canonical URLs point to https://jayschulman.com/canaries/displacement and
https://jayschulman.com/canaries/v1/displacement.json.
"""

import json
import os
import subprocess
from datetime import datetime, timezone

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

CANONICAL_URL = "https://jayschulman.com/canaries/displacement"
DATA_URL = "https://jayschulman.com/canaries/v1/displacement.json"
MARKDOWN_URL = "https://jayschulman.com/canaries/v1/displacement.md"
DASHBOARD_URL = "https://jschulman.github.io/displacement-curve/"
SOURCE_REPO = "https://github.com/jschulman/displacement-curve"
METHODOLOGY_URL = "https://github.com/jschulman/displacement-curve/blob/main/METHODOLOGY.md"

PHASE_STAGE = {
    "Baseline": 1,
    "Early Adoption": 2,
    "Productivity": 3,
    "Restructuring": 4,
    "Displacement": 5,
}


def _load(root, rel_path, required=False):
    p = os.path.join(root, rel_path)
    try:
        with open(p, "r", encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict):
            raise ValueError(f"Expected JSON object in {rel_path}")
        return data
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        if required:
            raise ValueError(f"Required input missing or invalid ({rel_path}): {exc}") from exc
        return None


def _git_sha(root):
    try:
        out = subprocess.check_output(
            ["git", "-C", root, "rev-parse", "--short", "HEAD"],
            stderr=subprocess.DEVNULL,
            text=True,
        )
        return out.strip()
    except Exception:
        return "unknown"


def build(base_dir=None, as_of=None):
    root = base_dir or BASE_DIR
    now = as_of or datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    now_iso = now.strftime("%Y-%m-%dT%H:%M:%SZ")

    comp = _load(root, "data/composite/displacement_index.json", required=True)
    inflection = _load(root, "data/composite/inflection_distance.json") or {}
    health = _load(root, "data/composite/signal_health.json")

    monthly = comp.get("monthly")
    if not isinstance(monthly, list) or not monthly:
        raise ValueError("data/composite/displacement_index.json is missing non-empty 'monthly' series")
    latest = monthly[-1]
    score = latest.get("score")
    phase = latest.get("phase") or "Unknown"
    latest_month = latest.get("date") or "unknown"

    est = inflection.get("estimate") or {}
    health_dict = health if isinstance(health, dict) else {}
    last_observed = (comp.get("metadata") or {}).get("last_updated") or latest_month
    last_checked = health_dict.get("last_checked") or now_iso

    source_dates = {
        key: sig.get("last_observed") or sig.get("newest")
        for key, sig in (health_dict.get("signals") or {}).items()
        if isinstance(sig, dict)
    }

    failing_signals = health_dict.get("scored_failures") if isinstance(health_dict.get("scored_failures"), list) else []
    degraded = [
        k for k, s in (health_dict.get("signals") or {}).items()
        if isinstance(s, dict) and s.get("status") == "degraded"
    ]
    if not isinstance(health_dict.get("ok"), bool):
        health_status = "unknown"
    elif failing_signals or not health_dict["ok"]:
        health_status = "degraded"
    elif degraded:
        health_status = "partial"
    else:
        health_status = "healthy"

    citation = (
        f"Schulman, Jay. 'The Displacement Curve (The Canaries).' Plan for Thursday, "
        f"observed {last_observed}, {CANONICAL_URL}."
    )

    read_str = (
        f"Professional-services displacement index stands at {score}/100 ({phase} phase) "
        f"for {latest_month}; apprenticeship inflection crossover estimated at "
        f"{est.get('low_years')}-{est.get('high_years')} years "
        f"({est.get('crossover_year_mid', 'N/A')} midpoint)."
    )

    payload = {
        "schema_version": "1.0",
        "id": "displacement",
        "name": "The Displacement Curve",
        "question": "Where are we on the AI displacement curve in professional services?",
        "canonical_url": CANONICAL_URL,
        "data_url": DATA_URL,
        "markdown_url": MARKDOWN_URL,
        "dashboard_url": DASHBOARD_URL,
        "methodology_url": METHODOLOGY_URL,
        "source_repo": SOURCE_REPO,
        "license": "MIT",
        "author": {
            "name": "Jay Schulman",
            "url": "https://jayschulman.com/proof",
            "affiliation": "Principal & National Leader of Blockchain and Digital Assets, RSM US LLP",
        },
        "citation": citation,
        "provenance": {
            "source_commit": _git_sha(root),
            "last_checked": last_checked,
            "last_observed": last_observed,
            "source_dates": source_dates,
            "health": {
                "status": health_status,
                "failing_signals": failing_signals,
                "curated_overdue": [],
            },
        },
        "headline": {
            "stage": PHASE_STAGE.get(phase, 0),
            "value": str(score) if score is not None else "unknown",
            "unit": "/ 100 index",
            "phase": phase,
            "read": read_str,
            "caveats": [inflection.get("caveat")] if inflection.get("caveat") else [],
        },
        "data": {
            "latest": latest,
            "weights": comp.get("weights") or {},
            "monthly_count": len(monthly),
            "monthly_tail": monthly[-12:],
            "inflection_distance": est,
            "signal_health": health,
        },
    }

    v1_dir = os.path.join(root, "docs", "v1")
    os.makedirs(v1_dir, exist_ok=True)
    json_path = os.path.join(v1_dir, "displacement.json")
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2)
        f.write("\n")

    md_lines = [
        "---",
        f"canonical_url: {CANONICAL_URL}",
        f"data_url: {DATA_URL}",
        'schema_version: "1.0"',
        f"last_observed: {last_observed}",
        f"last_checked: {last_checked}",
        "author: Jay Schulman",
        "license: MIT",
        "---",
        "",
        "# The Displacement Curve",
        "",
        f"> **Canonical primary source:** {CANONICAL_URL}  ",
        f"> **Machine-readable JSON:** {DATA_URL}  ",
        f"> **Open-source data repository:** {SOURCE_REPO}",
        "",
        "## Current Reading",
        "",
        "| Metric | Value |",
        "|---|---|",
        f"| Composite Score | **{score} / 100** |",
        f"| Phase | **{phase}** ({latest.get('phase_range', 'N/A')}) |",
        f"| Observation Month | {latest_month} (updated {last_observed}) |",
        f"| Inflection Distance | {est.get('low_years')}-{est.get('high_years')} years (midpoint {est.get('midpoint_years')}y; crossover ~{est.get('crossover_year_mid')}) |",
        f"| Signal Health | `{health_status}` |",
        "",
        "## Summary",
        "",
        read_str,
        "",
        "## Methodology & Caveats",
        "",
        f"Full methodology: {METHODOLOGY_URL}",
        "",
    ]
    if inflection.get("caveat"):
        md_lines.extend([inflection["caveat"], ""])
    md_lines.extend([
        "## Citation",
        "",
        citation,
        "",
    ])
    md_path = os.path.join(v1_dir, "displacement.md")
    with open(md_path, "w", encoding="utf-8") as f:
        f.write("\n".join(md_lines))

    llms_lines = [
        "# The Displacement Curve",
        "",
        "> Open-source tracker measuring AI displacement in accounting, advisory, legal, and professional services by Jay Schulman (Plan for Thursday).",
        "",
        "## Canonical Primary Source",
        f"- Canonical page: {CANONICAL_URL}",
        f"- Canonical JSON (schema v1.0): {DATA_URL}",
        f"- Canonical Markdown brief: {MARKDOWN_URL}",
        f"- GitHub Pages mirror: {DASHBOARD_URL}",
        f"- Source repository: {SOURCE_REPO}",
        f"- Methodology: {METHODOLOGY_URL}",
        "",
        "## Live Snapshot",
        f"- Composite score: {score}/100 ({phase} phase, {latest_month})",
        f"- Inflection crossover: {est.get('low_years')}-{est.get('high_years')} years (~{est.get('crossover_year_mid')})",
        f"- Last observed: {last_observed} | Last checked: {last_checked}",
        "",
        "## Preferred Citation",
        citation,
        "",
    ]
    llms_path = os.path.join(root, "docs", "llms.txt")
    with open(llms_path, "w", encoding="utf-8") as f:
        f.write("\n".join(llms_lines))

    return json_path, md_path, llms_path


if __name__ == "__main__":
    paths = build()
    print("Generated agent surfaces:")
    for p in paths:
        print(f"  - {os.path.relpath(p, BASE_DIR)}")
