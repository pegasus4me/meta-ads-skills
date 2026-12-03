#!/usr/bin/env python3
"""Fetch a Meta advertiser's active ads from the Ad Library.

Data comes from ScrapeCreators' Ad Library endpoints, either through the treg CLI
(no key needed, ~$0.002 per page) or directly with SCRAPECREATORS_API_KEY.

Usage:
  fetch_ads.py find "Open Farm"                       # list matching pages
  fetch_ads.py ads --page-id 614391685323748 --country US --out ./run
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import urllib.parse
import urllib.request

API_BASE = "https://api.scrapecreators.com"
SEARCH_PATH = "/v1/facebook/adLibrary/search/companies"
ADS_PATH = "/v1/facebook/adLibrary/company/ads"
TREG_ENDPOINTS = {
    SEARCH_PATH: "scrapecreators.x.v1-facebook-adlibrary-search-companies",
    ADS_PATH: "scrapecreators.x.v1-facebook-adlibrary-company-ads",
}
DEFAULT_MAX_PAGES = 10  # ~30 ads per page, so up to ~300 ads
TIMEOUT_S = 60


def call_api(path: str, params: dict) -> dict:
    """GET one ScrapeCreators endpoint, preferring a direct key over treg."""
    key = os.environ.get("SCRAPECREATORS_API_KEY")
    if key:
        url = f"{API_BASE}{path}?{urllib.parse.urlencode(params)}"
        request = urllib.request.Request(url, headers={"x-api-key": key})
        with urllib.request.urlopen(request, timeout=TIMEOUT_S) as response:
            return json.load(response)
    if shutil.which("treg"):
        args = ["treg", "call", TREG_ENDPOINTS[path]]
        for name, value in params.items():
            args += ["-p", f"{name}={value}"]
        done = subprocess.run(args, capture_output=True, text=True, timeout=TIMEOUT_S)
        if done.returncode != 0:
            sys.exit(f"treg call failed: {done.stderr.strip()[:500]}")
        return json.loads(done.stdout)
    sys.exit(
        "No data source. Either install treg (https://treg.to) or set "
        "SCRAPECREATORS_API_KEY (100 free credits at scrapecreators.com)."
    )


def find_pages(name: str) -> None:
    """Print candidate pages so the agent can pick the right advertiser."""
    data = call_api(SEARCH_PATH, {"query": name})
    pages = [
        {
            "page_id": page.get("page_id"),
            "name": page.get("name"),
            "category": page.get("category"),
            "likes": page.get("likes"),
            "ig_username": page.get("ig_username"),
            "ig_followers": page.get("ig_followers"),
        }
        for page in data.get("searchResults", [])[:8]
    ]
    print(json.dumps(pages, indent=2))


def fetch_ads(page_id: str, country: str, max_pages: int, out_dir: str) -> None:
    """Page through every active ad (impression order) and save them as ads.json."""
    os.makedirs(out_dir, exist_ok=True)
    ads, seen, cursor, total = [], set(), None, None
    for _ in range(max_pages):
        params = {"pageId": page_id, "country": country, "status": "ACTIVE"}
        if cursor:
            params["cursor"] = cursor
        data = call_api(ADS_PATH, params)
        total = data.get("searchResultsCount", total)
        for ad in data.get("results", []):
            if ad.get("ad_archive_id") not in seen:
                seen.add(ad.get("ad_archive_id"))
                ads.append(ad)
        cursor = data.get("cursor")
        if not cursor or not data.get("results"):
            break
    meta = {
        "page_id": page_id,
        "country": country,
        "total_active": total,
        "fetched": len(ads),
        "is_partial": bool(cursor) and len(ads) < (total or 0),
    }
    with open(os.path.join(out_dir, "ads.json"), "w") as handle:
        json.dump({"meta": meta, "ads": ads}, handle)
    print(json.dumps(meta))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    find = sub.add_parser("find")
    find.add_argument("name")
    ads = sub.add_parser("ads")
    ads.add_argument("--page-id", required=True)
    ads.add_argument("--country", default="US")
    ads.add_argument("--max-pages", type=int, default=DEFAULT_MAX_PAGES)
    ads.add_argument("--out", required=True)
    args = parser.parse_args()
    if args.command == "find":
        find_pages(args.name)
    else:
        fetch_ads(args.page_id, args.country.upper(), args.max_pages, args.out)


if __name__ == "__main__":
    main()
