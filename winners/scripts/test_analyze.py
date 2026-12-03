#!/usr/bin/env python3
"""Self-check for analyze.py: run with `python3 test_analyze.py`."""
from analyze import DAY_S, ad_text, build_concepts, flatten, launch_waves

NOW = 1_800_000_000


def raw(ad_id, days_ago, text, versions=1, fmt="VIDEO"):
    return {
        "ad_archive_id": ad_id,
        "start_date": NOW - days_ago * DAY_S,
        "collation_count": versions,
        "snapshot": {"display_format": fmt, "body": {"text": text}, "link_url": "https://brand.com/p/x?utm=1"},
    }


def test_dco_template_falls_back_to_card_copy():
    snapshot = {"body": {"text": "{{product.brand}}"}, "cards": [{"body": "{{product.name}}", "title": "Real hook"}]}
    assert ad_text(snapshot) == "Real hook"


def test_waves_split_on_gaps():
    assert launch_waves([0, DAY_S, 30 * DAY_S]) == 2
    assert launch_waves([0]) == 1


def test_classification():
    raws = [
        raw("a", 120, "Old winner copy", versions=4),   # rank 1, old, scaled → proven
        raw("b", 5, "Fresh push copy", versions=3),     # rank 2, new, scaled → scaling
        raw("c", 3, "One-off test"),                    # rank 3 of 9 → still top third
        raw("d", 100, "Evergreen low delivery"),
        raw("e", 40, "Middle"), raw("f", 2, "Late test"), raw("g", 2, "Late test 2"),
        raw("h", 2, "Late test 3"), raw("i", 2, "Late test 4"),
    ]
    ads = [flatten(r, rank, NOW) for rank, r in enumerate(raws, 1)]
    status = {c["lead_ad"]: c["status"] for c in build_concepts(ads, len(raws))}
    assert status["a"] == "proven", status
    assert status["b"] == "scaling", status
    assert status["d"] == "long_runner", status
    assert status["i"] == "testing", status
    assert ads[0]["landing"] == "brand.com/p/x"


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            test()
    print("ok")
