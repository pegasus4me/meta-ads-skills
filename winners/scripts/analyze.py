#!/usr/bin/env python3
"""Turn an advertiser's active ads (ads.json from fetch_ads.py) into scored ad concepts.

An ad concept is one message (same copy) however many copies of it run. Each concept
gets four signals the Ad Library exposes:
  - longevity: days since its oldest copy launched (advertisers kill losers fast)
  - delivery: best position in Meta's impression-ordered list
  - scale: copies Meta groups under it (collation_count) summed over its ads
  - relaunches: separate launch waves of the same copy (they keep re-buying it)

Usage: analyze.py --run ./run [--now 2026-12-03] [--top 15]
Writes run/analysis.json and run/digest.md.
"""
import argparse
import json
import math
import os
import re
from collections import Counter, defaultdict
from datetime import datetime, timezone

DAY_S = 86_400
CONCEPT_KEY_CHARS = 200
EXCERPT_CHARS = 400
WAVE_GAP_DAYS = 7
PROVEN_MIN_DAYS = 60
LONG_RUNNER_DAYS = 90
SCALING_MAX_AGE_DAYS = 21
TESTING_MAX_AGE_DAYS = 14
TOP_DELIVERY_SHARE = 0.33
SCALE_MIN_VERSIONS = 3
HOT_RANK = 5  # Meta's top few impression slots are a push signal on their own
CADENCE_WEEKS = 12
LIBRARY_URL = "https://www.facebook.com/ads/library/?id={}"
TEMPLATE = re.compile(r"\{\{.*?\}\}")
CREATOR_MARKERS = re.compile(r"(^\s*ad\s*\||#ad\b|#partner|paid partnership)", re.I)


def normalize(text: str) -> str:
    return re.sub(r"[^\w]+", " ", text.lower()).strip()


def ad_text(snapshot: dict) -> str:
    """Body copy, falling back to the first real card copy when the body is a DCO template."""
    body = ((snapshot.get("body") or {}).get("text") or "").strip()
    if body and not TEMPLATE.search(body):
        return body
    for card in snapshot.get("cards") or []:
        for field in ("body", "title"):
            value = (card.get(field) or "").strip()
            if value and not TEMPLATE.search(value):
                return value
    return (snapshot.get("title") or "").strip() if not TEMPLATE.search(snapshot.get("title") or "") else ""


def thumbnail(snapshot: dict) -> str | None:
    for media in (snapshot.get("videos") or []) + (snapshot.get("cards") or []) + (snapshot.get("images") or []):
        url = media.get("video_preview_image_url") or media.get("resized_image_url") or media.get("original_image_url")
        if url:
            return url
    return None


def landing_path(url: str | None) -> str | None:
    if not url:
        return None
    match = re.match(r"https?://(?:www\.)?([^/?#]+)([^?#]*)", url)
    return f"{match.group(1)}{match.group(2).rstrip('/') or '/'}" if match else url


def flatten(raw: dict, rank: int, now_s: float) -> dict | None:
    """One Ad Library result → the fields the analysis uses. Ads without a start date are dropped."""
    start = raw.get("start_date")
    if not start:
        return None
    snapshot = raw.get("snapshot") or {}
    text = ad_text(snapshot)
    return {
        "id": str(raw.get("ad_archive_id")),
        "rank": rank,
        "start_s": start,
        "age_days": max(0, int((now_s - start) // DAY_S)),
        "versions": raw.get("collation_count") or 1,
        "format": snapshot.get("display_format") or "UNKNOWN",
        "text": text,
        "title": (snapshot.get("title") or "") if not TEMPLATE.search(snapshot.get("title") or "") else "",
        "cta": snapshot.get("cta_text"),
        "landing": landing_path(snapshot.get("link_url")),
        "platforms": raw.get("publisher_platform") or [],
        "thumbnail": thumbnail(snapshot),
        "is_creator": bool(snapshot.get("byline") or snapshot.get("branded_content") or CREATOR_MARKERS.search(text)),
        "library_url": LIBRARY_URL.format(raw.get("ad_archive_id")),
    }


def launch_waves(start_times: list[float]) -> int:
    """Count launch waves: launches more than WAVE_GAP_DAYS apart start a new wave."""
    times = sorted(start_times)
    return 1 + sum(1 for a, b in zip(times, times[1:]) if b - a > WAVE_GAP_DAYS * DAY_S)


def classify(concept: dict, fetched: int) -> str:
    is_top = concept["best_rank"] <= max(1, math.ceil(fetched * TOP_DELIVERY_SHARE))
    is_scaled = concept["versions"] >= SCALE_MIN_VERSIONS
    if concept["oldest_days"] >= PROVEN_MIN_DAYS and (is_top or is_scaled or concept["waves"] >= 2):
        return "proven"
    is_recent = concept["newest_days"] <= SCALING_MAX_AGE_DAYS
    if is_recent and (concept["best_rank"] <= HOT_RANK or (is_top and (is_scaled or concept["ads"] >= 2))):
        return "scaling"
    if concept["oldest_days"] >= LONG_RUNNER_DAYS:
        return "long_runner"
    if concept["oldest_days"] <= TESTING_MAX_AGE_DAYS and not is_top:
        return "testing"
    return "steady"


def score(concept: dict, fetched: int) -> float:
    """0–1 ordering score; delivery weighs most because it is Meta's own ranking."""
    delivery = 1 - (concept["best_rank"] - 1) / max(1, fetched)
    longevity = min(concept["oldest_days"] / 180, 1)
    scale = min(concept["versions"] / 10, 1)
    relaunch = min((concept["waves"] - 1) / 2, 1)
    return round(0.4 * delivery + 0.3 * longevity + 0.2 * scale + 0.1 * relaunch, 3)


def build_concepts(ads: list[dict], fetched: int) -> list[dict]:
    groups: dict[str, list[dict]] = defaultdict(list)
    for ad in ads:
        key = normalize(ad["text"])[:CONCEPT_KEY_CHARS] or f"id:{ad['id']}"
        groups[key].append(ad)
    concepts = []
    for members in groups.values():
        lead = min(members, key=lambda ad: ad["rank"])
        concept = {
            "lead_ad": lead["id"],
            "library_url": lead["library_url"],
            "text": lead["text"][:EXCERPT_CHARS],
            "title": lead["title"],
            "ads": len(members),
            "versions": sum(ad["versions"] for ad in members),
            "best_rank": lead["rank"],
            "oldest_days": max(ad["age_days"] for ad in members),
            "newest_days": min(ad["age_days"] for ad in members),
            "waves": launch_waves([ad["start_s"] for ad in members]),
            "formats": sorted({ad["format"] for ad in members}),
            "landings": [path for path, _ in Counter(ad["landing"] for ad in members if ad["landing"]).most_common(3)],
            "cta": lead["cta"],
            "is_creator": any(ad["is_creator"] for ad in members),
            "thumbnail": lead["thumbnail"],
        }
        concept["status"] = classify(concept, fetched)
        concept["score"] = score(concept, fetched)
        concepts.append(concept)
    return sorted(concepts, key=lambda concept: concept["score"], reverse=True)


def page_summary(meta: dict, ads: list[dict], concepts: list[dict], now_s: float) -> dict:
    winners = [c for c in concepts if c["status"] in ("proven", "scaling")]
    weekly = Counter(int((now_s - ad["start_s"]) // (7 * DAY_S)) for ad in ads)
    landing_counts = Counter(ad["landing"] for ad in ads if ad["landing"])
    return {
        **meta,
        "analyzed_ads": len(ads),
        "concepts": len(concepts),
        "status_counts": dict(Counter(c["status"] for c in concepts)),
        "launches_per_week_recent_first": [weekly.get(week, 0) for week in range(CADENCE_WEEKS)],
        "age_buckets": dict(Counter(
            "0-14d" if ad["age_days"] <= 14 else "15-30d" if ad["age_days"] <= 30
            else "31-90d" if ad["age_days"] <= 90 else "90d+" for ad in ads
        )),
        "format_mix_all": dict(Counter(ad["format"] for ad in ads)),
        "format_mix_winners": dict(Counter(f for c in winners for f in c["formats"])),
        "creator_share_all": round(sum(ad["is_creator"] for ad in ads) / max(1, len(ads)), 2),
        "creator_share_winners": round(sum(c["is_creator"] for c in winners) / max(1, len(winners)), 2),
        "top_landings": landing_counts.most_common(6),
    }


def digest(summary: dict, concepts: list[dict], top: int) -> str:
    lines = [
        f"# Ad concepts for page {summary['page_id']} ({summary['country']})",
        f"Active ads: {summary['total_active']} · analyzed: {summary['analyzed_ads']}"
        + (" (PARTIAL read)" if summary["is_partial"] else "")
        + f" · concepts: {summary['concepts']}",
        f"Status counts: {summary['status_counts']}",
        f"Launches per week, this week first: {summary['launches_per_week_recent_first']}",
        f"Age buckets: {summary['age_buckets']}",
        f"Formats (all / winners): {summary['format_mix_all']} / {summary['format_mix_winners']}",
        f"Creator-style share (all / winners): {summary['creator_share_all']} / {summary['creator_share_winners']}",
        f"Top landing pages: {summary['top_landings']}",
        "",
    ]
    for index, c in enumerate(concepts[:top], 1):
        lines += [
            f"## {index}. [{c['status']}] score {c['score']}",
            f"oldest {c['oldest_days']}d · newest {c['newest_days']}d · waves {c['waves']} · "
            f"ads {c['ads']} · copies {c['versions']} · best rank #{c['best_rank']} · "
            f"{'/'.join(c['formats'])} · creator {c['is_creator']} · CTA {c['cta']}",
            f"landing: {', '.join(c['landings']) or 'n/a'}",
            f"ad: {c['library_url']}",
            f"title: {c['title']}" if c["title"] else "",
            f"copy: {c['text']}",
            "",
        ]
    return "\n".join(line for line in lines if line is not None)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", required=True)
    parser.add_argument("--now", help="YYYY-MM-DD, defaults to today (UTC)")
    parser.add_argument("--top", type=int, default=15)
    args = parser.parse_args()
    now = datetime.strptime(args.now, "%Y-%m-%d").replace(tzinfo=timezone.utc) if args.now else datetime.now(timezone.utc)
    now_s = now.timestamp()
    with open(os.path.join(args.run, "ads.json")) as handle:
        data = json.load(handle)
    ads = [ad for rank, raw in enumerate(data["ads"], 1) if (ad := flatten(raw, rank, now_s))]
    concepts = build_concepts(ads, len(data["ads"]))
    summary = page_summary(data["meta"], ads, concepts, now_s)
    with open(os.path.join(args.run, "analysis.json"), "w") as handle:
        json.dump({"summary": summary, "concepts": concepts}, handle, indent=2)
    with open(os.path.join(args.run, "digest.md"), "w") as handle:
        handle.write(digest(summary, concepts, args.top))
    print(json.dumps(summary["status_counts"]))


if __name__ == "__main__":
    main()
