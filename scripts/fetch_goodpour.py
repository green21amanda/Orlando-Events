"""Fetch ticketed events at The Good Pour Longwood from their public Shopify
collection feed. Dates live in the product title ("... • December 10") and
times in the description ("Thursday, December 10 • 6-9pm")."""
import html
import re
import sys
from datetime import date, datetime
from zoneinfo import ZoneInfo

import requests

from schema import make_event, write_source_json

SOURCE = "good-pour"
COLLECTION = "https://goodpour.com/collections/tgp-longwood-events"
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; OrlandoEventsBot/1.0)"}
LOCATION = "The Good Pour Longwood, 2648 W State Rd 434, Longwood"
MONTHS = ["january", "february", "march", "april", "may", "june", "july",
          "august", "september", "october", "november", "december"]
DATE_RE = re.compile(r"\b(" + "|".join(MONTHS) + r")\s+(\d{1,2})\b", re.I)
TIME_RE = re.compile(
    r"\b(\d{1,2})(?::(\d\d))?\s*(am|pm)?\s*[-–]\s*(\d{1,2})(?::(\d\d))?\s*(am|pm)\b", re.I
)
WEEKDAY_RE = re.compile(r"\b(Mon|Tues|Wednes|Thurs|Fri|Satur|Sun)day,")


def resolve_date(month, day, today=None):
    today = today or date.today()
    candidate = date(today.year, month, day)
    if (candidate - today).days < -60:
        candidate = date(today.year + 1, month, day)
    return candidate


def to_24h(hour, meridiem):
    return hour % 12 + (12 if meridiem.lower() == "pm" else 0)


def event_times(day, body):
    """(start, end) ISO strings, or a bare date when no time is listed."""
    m = TIME_RE.search(body)
    if not m:
        return day.isoformat(), None
    end_mer = m.group(6)
    start_mer = m.group(3) or end_mer
    tz = ZoneInfo("America/New_York")

    def at(hour, minute, mer):
        return datetime(day.year, day.month, day.day, to_24h(int(hour), mer),
                        int(minute or 0), tzinfo=tz).isoformat()

    return at(m.group(1), m.group(2), start_mer), at(m.group(4), m.group(5), end_mer)


def main():
    resp = requests.get(f"{COLLECTION}/products.json", params={"limit": 100},
                        headers=HEADERS, timeout=30)
    resp.raise_for_status()
    out = []
    for product in resp.json()["products"]:
        title = product["title"]
        found = DATE_RE.search(title)
        if not found:
            print(f"[{SOURCE}] skipped (no date in title): {title}")
            continue
        day = resolve_date(MONTHS.index(found.group(1).lower()) + 1, int(found.group(2)))
        body = re.sub(r"<[^>]+>", " ", product.get("body_html") or "")
        body = re.sub(r"\s+", " ", html.unescape(body)).strip()
        start, end = event_times(day, body)
        description = WEEKDAY_RE.split(body)[0].strip()
        variants = product.get("variants") or []
        if variants and not any(v.get("available") for v in variants):
            description = "SOLD OUT. " + description
        price = f"${float(variants[0]['price']):.0f}" if variants else None
        images = product.get("images") or []
        out.append(
            make_event(
                title=title.split("•")[0].strip(),
                start=start,
                end=end,
                source=SOURCE,
                url=f"https://goodpour.com/products/{product['handle']}",
                location=LOCATION,
                description=description or None,
                price=price,
                categories=["food-drink"],
                image=images[0]["src"] if images else None,
            )
        )
    write_source_json(SOURCE, out)


if __name__ == "__main__":
    sys.exit(main())
