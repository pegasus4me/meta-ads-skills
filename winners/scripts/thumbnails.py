#!/usr/bin/env python3
"""Download the thumbnail of the top concepts so the agent can look at each creative.

Usage: thumbnails.py --run ./run [--top 8]   → run/thumbs/01_<adid>.jpg ...
Video ads only give a preview frame, not the full video.
"""
import argparse
import json
import os
import urllib.request

TIMEOUT_S = 20


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", required=True)
    parser.add_argument("--top", type=int, default=8)
    args = parser.parse_args()
    with open(os.path.join(args.run, "analysis.json")) as handle:
        concepts = json.load(handle)["concepts"][: args.top]
    folder = os.path.join(args.run, "thumbs")
    os.makedirs(folder, exist_ok=True)
    for index, concept in enumerate(concepts, 1):
        if not concept.get("thumbnail"):
            print(f"{index:02d} no thumbnail")
            continue
        path = os.path.join(folder, f"{index:02d}_{concept['lead_ad']}.jpg")
        try:
            with urllib.request.urlopen(concept["thumbnail"], timeout=TIMEOUT_S) as response, open(path, "wb") as out:
                out.write(response.read())
            print(path)
        except OSError as error:  # Meta CDN links expire; a missing image must not stop the run
            print(f"{index:02d} failed: {error}")


if __name__ == "__main__":
    main()
