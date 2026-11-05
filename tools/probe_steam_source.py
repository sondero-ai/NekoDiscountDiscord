#!/usr/bin/env python3
"""Measure the Steam deal sources: the endpoint the bot uses today vs. the store search.

Run this before touching ``src/api/steam_client.py`` so the numbers in
``docs/STEAM_SOURCE_BLUEPRINT.md`` are reproducible:

    .venv/bin/python tools/probe_steam_source.py --region id
    .venv/bin/python tools/probe_steam_source.py --region us --json

It performs no writes and does not import the bot: plain stdlib HTTP, three live requests
plus the free-specials probe. Exit code is 0 when every probe answered, 1 otherwise.
"""

from __future__ import annotations

import argparse
import html as htmllib
import json
import re
import sys
import urllib.error
import urllib.request

UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/131.0 Safari/537.36"}

ROW = re.compile(r'<a href="(?P<href>[^"]+)"(?P<attrs>.*?)</a>', re.S)
APPID = re.compile(r'data-ds-appid="(\d+)"')
TITLE = re.compile(r'<span class="title">(.*?)</span>', re.S)
REVIEW = re.compile(r'<span class="search_review_summary[^"]*"\s+data-tooltip-html="(.*?)"', re.S)
DISCOUNT = re.compile(r'data-discount="(\d+)"')
ORIGINAL = re.compile(r'class="discount_original_price">(.*?)</div>', re.S)
FINAL = re.compile(r'class="discount_final_price">(.*?)</div>', re.S)
PRICE_MINOR = re.compile(r'data-price-final="(\d+)"')

SEARCH_URL = (
    "https://store.steampowered.com/search/results/?query&start=0&count={count}"
    "{extra}&sort_by={sort_by}&infinite=1&cc={region}&l=english"
)
FEATURED_URL = "https://store.steampowered.com/api/featuredcategories?cc={region}"


def get(url: str, timeout: int = 30) -> str:
    request = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.read().decode("utf-8", "replace")


def clean(text: str | None) -> str:
    return re.sub(r"\s+", " ", htmllib.unescape(re.sub("<[^>]+>", "", text or ""))).strip()


def parse_rows(markup: str) -> list[dict]:
    rows = []
    for match in ROW.finditer(markup):
        attrs = match.group("attrs")
        app_id = APPID.search(attrs)
        if not app_id:
            continue
        review = REVIEW.search(attrs)
        tooltip = htmllib.unescape(review.group(1)) if review else ""
        count = re.search(r"([\d,]+) user reviews", tooltip)
        discount = DISCOUNT.search(attrs)
        minor = PRICE_MINOR.search(attrs)
        final = FINAL.search(attrs)
        title = TITLE.search(attrs)
        rows.append(
            {
                "app_id": app_id.group(1),
                "title": clean(title.group(1)) if title else "?",
                "discount_percent": int(discount.group(1)) if discount else 0,
                "price_minor": int(minor.group(1)) if minor else None,
                "price_final": clean(final.group(1)) if final else "",
                "review_label": tooltip.split("<br>")[0].strip() if tooltip else "",
                "review_count": int(count.group(1).replace(",", "")) if count else 0,
                "url": match.group("href").split("?")[0],
            }
        )
    return rows


def search(region: str, sort_by: str, extra: str = "&specials=1", count: int = 100) -> tuple[int, list[dict]]:
    url = SEARCH_URL.format(count=count, extra=extra, sort_by=sort_by, region=region)
    body = json.loads(get(url))
    return int(body.get("total_count") or 0), parse_rows(body.get("results_html", ""))


def featured(region: str) -> list[dict]:
    data = json.loads(get(FEATURED_URL.format(region=region)))
    rows = []
    for category in ("specials", "top_sellers", "new_releases"):
        for item in (data.get(category) or {}).get("items", []):
            rows.append(
                {
                    "category": category,
                    "title": item.get("name", "?"),
                    "discount_percent": item.get("discount_percent", 0),
                }
            )
    return rows


def tier(review_count: int) -> str:
    if review_count >= 100_000:
        return "S"
    if review_count >= 10_000:
        return "A"
    if review_count >= 1_000:
        return "B"
    return "C"


def collect(region: str) -> dict:
    report: dict = {"region": region}
    current = featured(region)
    discounted = [row for row in current if row["discount_percent"] > 0]
    report["current_source"] = {
        "rows": len(current),
        "discounted": len(discounted),
        "at_50_percent_or_more": len([row for row in discounted if row["discount_percent"] >= 50]),
    }

    for sort in ("Discount_DESC", "Reviews_DESC"):
        total, rows = search(region, sort)
        merged = {row["app_id"]: row for row in rows}
        report[f"search_{sort}"] = {
            "total_discounted": total,
            "rows_parsed": len(rows),
            "at_50_percent_or_more": len([row for row in rows if row["discount_percent"] >= 50]),
            "at_80_percent_or_more": len([row for row in rows if row["discount_percent"] >= 80]),
            "tier_a_or_s": len([row for row in rows if tier(row["review_count"]) in ("A", "S")]),
            "top": sorted(rows, key=lambda row: (-row["discount_percent"], -row["review_count"]))[:10],
            "unique_app_ids": len(merged),
        }

    _, free_rows = search(region, "Discount_DESC", extra="&specials=1&maxprice=free", count=20)
    report["free_specials"] = {
        "rows_parsed": len(free_rows),
        "rows": [row for row in free_rows if row["discount_percent"] == 100 or (row["price_minor"] or 1) == 0],
    }

    _, f2p = search(region, "Reviews_DESC", extra="&maxprice=free", count=20)
    report["free_without_specials"] = {"rows_parsed": len(f2p)}
    return report


def print_human(report: dict) -> None:
    region = report["region"]
    current = report["current_source"]
    print(f"region={region}")
    print(
        "current source featuredcategories: "
        f"{current['rows']} rows, {current['discounted']} discounted, "
        f"{current['at_50_percent_or_more']} at >=50%"
    )
    for sort in ("Discount_DESC", "Reviews_DESC"):
        data = report[f"search_{sort}"]
        print(
            f"search sort={sort}: total_discounted={data['total_discounted']} "
            f"parsed={data['rows_parsed']} >=50%={data['at_50_percent_or_more']} "
            f">=80%={data['at_80_percent_or_more']} tierA/S={data['tier_a_or_s']}"
        )
        for row in data["top"]:
            print(
                f"  {row['discount_percent']:>3}% {row['price_final']:<12} "
                f"rev={row['review_count']:<7} {tier(row['review_count'])} "
                f"{row['title'][:42]}"
            )
    free = report["free_specials"]
    print(f"free specials (specials=1&maxprice=free): {free['rows_parsed']} rows")
    for row in free["rows"]:
        print(f"  {row['discount_percent']:>3}% {row['price_final']:<12} {row['title'][:42]}")
    print(f"free without specials (F2P noise): {report['free_without_specials']['rows_parsed']} rows parsed")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Compare the Steam featured endpoint with the store search.")
    parser.add_argument("--region", default="id", help="Steam region code (default: id)")
    parser.add_argument("--json", action="store_true", help="print the raw report as JSON")
    args = parser.parse_args(argv)

    try:
        report = collect(args.region)
    except (urllib.error.URLError, ValueError, KeyError) as exc:
        print(f"probe failed: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=1))
    else:
        print_human(report)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
