"""
Sathya Review Scraper
- Scrapes Google Maps (headless Chromium) for all 38 branches.
- Date handling is based on an explicit IST reference time, so a delayed
  GitHub Actions run still records the correct day.
- Automatically backfills every missing day between the last stored date and
  yesterday (IST). Use --date to force a specific day, --no-backfill to
  disable gap filling, and --dry-run to inspect the plan without a browser.

Run:  python scripts/scraper.py [--date YYYY-MM-DD] [--no-backfill]
                                [--max-backfill-days N] [--dry-run]
"""
import argparse
import asyncio
import json
import os
import random
import re
import shutil
import sys
import traceback
from datetime import datetime, timedelta, timezone
from pathlib import Path

IST_OFFSET = timedelta(hours=5, minutes=30)
MAX_CONCURRENT = 3
MAX_BACKFILL_DAYS_DEFAULT = 7
BRANCHES = [
    {"id":1, "name":"Tuticorin-1", "place_id":"ChIJ5zJNoJfvAzsR-bJE_3bbNYw", "agm":"Siva"},
    {"id":2, "name":"Tuticorin-2", "place_id":"ChIJH6gY4-PvAzsRJ50skTlx3cs", "agm":"Siva"},
    {"id":3, "name":"Thiruchendur-1", "place_id":"ChIJeXA4vJKRAzsRBovAtv6lMuQ", "agm":"Siva"},
    {"id":4, "name":"Thisayanvilai-1", "place_id":"ChIJVWkvdfh_BDsRdvtimKCLS5Y", "agm":"Siva"},
    {"id":5, "name":"Eral-2", "place_id":"ChIJbwAA0KGMAzsRkQilW5PceeA", "agm":"Siva"},
    {"id":6, "name":"Udankudi", "place_id":"ChIJPQAAACyEAzsRgjznQ1GLom0", "agm":"Siva"},
    {"id":7, "name":"Tirunelveli-1", "place_id":"ChIJ2RU2NvQRBDsRq-Fw7IVwx7k", "agm":"John"},
    {"id":8, "name":"Tirunelveli-3","place_id":"ChIJF4zwLLYRBDsRUlrUxeMkzns","agm":"John"},
    {"id":8, "name":"Valliyur-1", "place_id":"ChIJcVNk6TtnBDsRBoP4zpExt5k", "agm":"John"},
    {"id":9, "name":"Ambasamudram-1", "place_id":"ChIJ9SGeIi85BDsRZk4QdyW9BSY", "agm":"John"},
    {"id":10, "name":"Anjugramam-1", "place_id":"ChIJ4yeJebLtBDsRDceoxujdGyc", "agm":"John"},
    {"id":11, "name":"Kalakadu-1", "place_id":"ChIJI4_1QNFDBDsRgR4C7NzMxwU", "agm":"John"},
    {"id":12, "name":"Nagercoil", "place_id":"ChIJe1LZBiTxBDsRJFLjlbgZoIs", "agm":"Jeeva"},
    {"id":13, "name":"Marthandam", "place_id":"ChIJcWptCRdVBDsRlJh2q0-rnfY", "agm":"Jeeva"},
    {"id":14, "name":"Thuckalay-1", "place_id":"ChIJc9QgEub4BDsRoyDR4Wd6tYA", "agm":"Jeeva"},
    {"id":15, "name":"Colachel-1", "place_id":"ChIJgRkBLw39BDsR58D0lwNo5Ts", "agm":"Jeeva"},
    {"id":16, "name":"Kulasekharam-1", "place_id":"ChIJw0Ep-kNXBDsRe5ad32jAeAk", "agm":"Jeeva"},
    {"id":17, "name":"Monday Market", "place_id":"ChIJTceRGAD5BDsR65i3YNTcYHk", "agm":"Jeeva"},
    {"id":18, "name":"Karungal-1", "place_id":"ChIJfTP5ASr_BDsRgsBaeQltkw4", "agm":"Jeeva"},
    {"id":19, "name":"Kovilpatti", "place_id":"ChIJHY0o-26yBjsRt7wbXB1pDUE", "agm":"Seenivasan"},
    {"id":20, "name":"Ramnad", "place_id":"ChIJNVVVVaGiATsRnunSgOTvbE8", "agm":"Seenivasan"},
    {"id":21, "name":"Paramakudi", "place_id":"ChIJ-dgjBzQHATsRf27FWAJgmsA", "agm":"Seenivasan"},
    {"id":22, "name":"Sayalkudi-1", "place_id":"ChIJRTqudn9lATsR2fYyMmxlOrw", "agm":"Seenivasan"},
    {"id":23, "name":"Villathikullam", "place_id":"ChIJi_wAkwVbATsRtFl3_V5rGrY", "agm":"Seenivasan"},
    {"id":24, "name":"Sattur-2", "place_id":"ChIJNVVVVcHKBjsR7xMX97RFn8Q", "agm":"Seenivasan"},
    {"id":25, "name":"Sankarankovil-1", "place_id":"ChIJE1mKnhSXBjsRKMQ-9JKQf_c", "agm":"Seenivasan"},
    {"id":26, "name":"Kayathar-1", "place_id":"ChIJx5ebtUgRBDsRMquPZNUJVpw", "agm":"Seenivasan"},
    {"id":27, "name":"Ramnad-2", "place_id":"ChIJcWPpFSSZATsR1ai6lxBXkAw", "agm":"Seenivasan"},
    {"id":28, "name":"Thenkasi", "place_id":"ChIJuaqqquEpBDsRVITw0MMYklc", "agm":"Muthuselvam"},
    {"id":29, "name":"Thenkasi-2", "place_id":"ChIJiwqLye6DBjsRo9v1mWXaycI", "agm":"Muthuselvam"},
    {"id":30, "name":"Surandai-1", "place_id":"ChIJpb1_eEOdBjsRjL9IVCVJhi8", "agm":"Muthuselvam"},
    {"id":31, "name":"Puliyankudi-1", "place_id":"ChIJjZqoc46RBjsRQTGHnNC8xxA", "agm":"Muthuselvam"},
    {"id":32, "name":"Sengottai-1", "place_id":"ChIJw3zzKiaBBjsR9KDyGpn1nXU", "agm":"Muthuselvam"},
    {"id":33, "name":"Rajapalayam", "place_id":"ChIJW2ot-NDpBjsRMTfMF2IV-xE", "agm":"Muthuselvam"},
    {"id":34, "name":"Virudhunagar", "place_id":"ChIJN3jzNJgsATsRCU3nrB5ntKE", "agm":"Venkatesh"},
    {"id":35, "name":"Virudhunagar-2", "place_id":"ChIJPezaX7wtATsR9sHhFOG6A1c", "agm":"Venkatesh"},
    {"id":36, "name":"Aruppukottai", "place_id":"ChIJy6qqqgYwATsRbcp-hXnoruM", "agm":"Venkatesh"},
    {"id":37, "name":"Aruppukottai -2", "place_id":"ChIJY04wY58xATsRuoJSichVQQE", "agm":"Venkatesh"},
    {"id":38, "name":"Sivakasi", "place_id":"ChIJI2JvEePOBjsREh8b-x4WF4U", "agm":"Venkatesh"},
]
TOTAL_BRANCHES = len(BRANCHES)


# ---------------------------------------------------------------- paths / io
def find_data_file():
    here = Path(__file__).resolve().parent
    candidates = [
        here / ".." / "docs" / "data" / "reviews.json",
        here / ".." / "data" / "reviews.json",
        Path.cwd() / "docs" / "data" / "reviews.json",
        Path.cwd() / "data" / "reviews.json",
    ]
    try:
        import subprocess
        root = subprocess.check_output(
            ["git", "rev-parse", "--show-toplevel"], stderr=subprocess.DEVNULL
        ).decode().strip()
        if root:
            candidates += [Path(root) / "docs" / "data" / "reviews.json",
                           Path(root) / "data" / "reviews.json"]
    except Exception:
        pass
    for c in candidates:
        if c.parent.exists():
            return str(c.resolve())
    return str(candidates[0].resolve())


DATA_FILE = find_data_file()
DATA_FILE_ALT = str(Path(__file__).resolve().parent / ".." / "data" / "reviews.json")
BACKUP_DIR = str(Path(DATA_FILE).parent / "backups")


def load_data():
    for path in (DATA_FILE, DATA_FILE_ALT):
        if not path or not os.path.exists(path):
            continue
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if data.get("branches"):
                print(f" [Data] Loaded {len(data['branches'])} branches from {path}")
                return data
        except Exception as e:
            print(f" [Data] {path} corrupted ({e})")
    if os.path.isdir(BACKUP_DIR):
        for bf in sorted(os.listdir(BACKUP_DIR), reverse=True):
            if not bf.endswith(".json"):
                continue
            try:
                with open(os.path.join(BACKUP_DIR, bf), "r", encoding="utf-8") as f:
                    data = json.load(f)
                if data.get("branches"):
                    print(f" [Data] Restored from backup {bf}")
                    return data
            except Exception:
                continue
    print(" [Data] No valid data found - starting fresh.")
    return {"branches": {}, "daily": {}, "logs": []}


def save_data(data):
    for path in (DATA_FILE, DATA_FILE_ALT):
        if not path:
            continue
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            tmp = path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2, ensure_ascii=False)
            os.replace(tmp, path)
            print(f" [Data] Saved {path}")
        except Exception as e:
            print(f" [Data] Failed to save {path}: {e}")
    try:
        os.makedirs(BACKUP_DIR, exist_ok=True)
        today = (datetime.now(timezone.utc) + IST_OFFSET).strftime("%Y-%m-%d")
        with open(os.path.join(BACKUP_DIR, f"reviews_{today}.json"), "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        for fname in os.listdir(BACKUP_DIR):
            fpath = os.path.join(BACKUP_DIR, fname)
            try:
                if (datetime.now(timezone.utc) - datetime.fromtimestamp(os.path.getmtime(fpath))).days > 90:
                    os.remove(fpath)
            except Exception:
                pass
    except Exception as e:
        print(f" [Backup] {e}")


# ------------------------------------------------------------------ dates
def parse_args():
    p = argparse.ArgumentParser(description="Sathya Google-review scraper")
    p.add_argument("--date", metavar="YYYY-MM-DD",
                   help="scrape this exact date instead of auto-selecting")
    p.add_argument("--no-backfill", action="store_true",
                   help="only scrape yesterday; do not fill gaps")
    p.add_argument("--max-backfill-days", type=int, default=MAX_BACKFILL_DAYS_DEFAULT,
                   help=f"maximum number of days to backfill (default {MAX_BACKFILL_DAYS_DEFAULT})")
    p.add_argument("--dry-run", action="store_true",
                   help="print the dates that would be scraped, then exit")
    return p.parse_args()


def stored_dates(data):
    out = []
    for d in data.get("daily", {}):
        if isinstance(d, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", d):
            out.append(d)
    return sorted(out)


def planned_dates(data, now_ist, args):
    """Return the ordered list of ISO dates this run should scrape."""
    yesterday = (now_ist.date() - timedelta(days=1)).isoformat()
    if args.date:
        try:
            d = datetime.strptime(args.date, "%Y-%m-%d").date()
        except ValueError:
            raise SystemExit(f"--date must be YYYY-MM-DD, got {args.date!r}")
        if d.isoformat() > yesterday:
            raise SystemExit(f"--date {d} is in the future; latest allowed is {yesterday}")
        return [d.isoformat()]

    all_dates = stored_dates(data)
    if not all_dates:
        return [yesterday]
    last = all_dates[-1]
    if last >= yesterday:
        return []                      # already up to date
    if args.no_backfill:
        return [yesterday]
    gap = (datetime.strptime(yesterday, "%Y-%m-%d") -
           datetime.strptime(last, "%Y-%m-%d")).days
    cap = max(1, args.max_backfill_days)
    if gap > cap:
        print(f"  ! Gap is {gap} days ({last} -> {yesterday}); "
              f"backfilling only the latest {cap} days.")
        start = datetime.strptime(yesterday, "%Y-%m-%d").date() - timedelta(days=cap - 1)
    else:
        start = datetime.strptime(last, "%Y-%m-%d").date() + timedelta(days=1)
    dates, d = [], start
    while d.isoformat() <= yesterday:
        dates.append(d.isoformat())
        d += timedelta(days=1)
    return dates


def resolve_date(rel, now_ist):
    """Resolve a Google relative-date label to YYYY-MM-DD using a fixed reference."""
    if not rel:
        return ""
    r = rel.lower().strip()
    if any(x in r for x in ("just now", "second", "minute", "moment")):
        return now_ist.date().isoformat()
    if "hour" in r:
        m = re.search(r"(\d+)", r)
        hours = int(m.group(1)) if m else 1
        return (now_ist - timedelta(hours=hours)).date().isoformat()
    if "1 day ago" in r or "a day ago" in r or "yesterday" in r:
        return (now_ist - timedelta(days=1)).date().isoformat()
    if "day" in r:
        m = re.search(r"(\d+)", r)
        n = int(m.group(1)) if m else 1
        return (now_ist - timedelta(days=n)).date().isoformat()
    if "week" in r:
        m = re.search(r"(\d+)", r)
        n = int(m.group(1)) if m else 1
        return (now_ist - timedelta(weeks=n)).date().isoformat()
    if "month" in r:
        m = re.search(r"(\d+)", r)
        n = int(m.group(1)) if m else 1
        return (now_ist - timedelta(days=n * 30)).date().isoformat()
    if "year" in r:
        m = re.search(r"(\d+)", r)
        n = int(m.group(1)) if m else 1
        return (now_ist - timedelta(days=n * 365)).date().isoformat()
    for fmt in ("%b %d, %Y", "%d %B %Y", "%B %d, %Y", "%d %b %Y", "%Y-%m-%d",
                "%d/%m/%Y", "%m/%d/%Y", "%d-%m-%Y", "%b %d %Y"):
        try:
            return datetime.strptime(rel.strip(), fmt).strftime("%Y-%m-%d")
        except ValueError:
            pass
    if "edited" in r:
        return resolve_date(re.sub(r"^edited\s+", "", r).strip(), now_ist)
    return ""


# ------------------------------------------------------------ page scraping
async def _get_overall_and_rating(page):
    count, stars = None, None
    try:
        body = await page.locator("body").inner_text(timeout=6000)
        for pat in (r"([\d,]+)\s*reviews", r"([\d,]+)\s*Google\s+reviews"):
            m = re.search(pat, body, re.IGNORECASE)
            if m:
                v = int(m.group(1).replace(",", ""))
                if v > 5:
                    count = v
                    break
        m = re.search(r"(\d\.\d)\s*[★|]", body)
        if m:
            v = float(m.group(1))
            if 1.0 <= v <= 5.0:
                stars = v
        if count and stars:
            return count, stars
    except Exception:
        pass
    try:
        labs = []
        aria_loc = page.locator("[aria-label]")
        n = await aria_loc.count()
        for i in range(min(n, 300)):
            try:
                al = await aria_loc.nth(i).get_attribute("aria-label")
                if al:
                    labs.append(al)
            except Exception:
                continue
        if count is None:
            for lbl in labs:
                m = re.search(r"([\d,]+)\s*reviews?", lbl, re.I)
                if m:
                    v = int(m.group(1).replace(",", ""))
                    if v > 5:
                        count = v
                        break
        if stars is None:
            for lbl in labs:
                m = re.search(r"(\d\.\d)\s*stars?", lbl, re.I)
                if m:
                    v = float(m.group(1))
                    if 1.0 <= v <= 5.0:
                        stars = v
                        break
    except Exception:
        pass
    if count is None or stars is None:
        try:
            html = await page.content()
            if count is None:
                for pat in (r'"userRatingCount"[:\s,]*(\d+)', r'"reviewCount"[:\s,]*(\d+)',
                            r"([\d,]+)\s*reviews"):
                    m = re.search(pat, html, re.I)
                    if m:
                        v = int(m.group(1).replace(",", ""))
                        if v > 5:
                            count = v
                            break
            if stars is None:
                for pat in (r'"ratingValue"[:\s,]*"?([\\d.]+)"?', r"(\d\.\d)\s*stars"):
                    m = re.search(pat, html, re.I)
                    if m:
                        v = float(m.group(1))
                        if 1.0 <= v <= 5.0:
                            stars = v
                            break
        except Exception:
            pass
    return count, stars


async def _count_reviews_by_scroll(page, snap_date, now_ist):
    for sel in ('button[aria-label="Reviews"]', 'button[aria-label*="Reviews"]',
                'div[role="tab"]:has-text("Reviews")', 'button[data-tab-index="1"]'):
        try:
            loc = page.locator(sel).first
            if await loc.count():
                await loc.click(timeout=4000)
                await page.wait_for_timeout(3000)
                break
        except Exception:
            continue
    for sel in ('button[aria-label="Sort reviews"]', 'button[aria-label*="Sort"]',
                'button:has-text("Sort")'):
        try:
            loc = page.locator(sel).first
            if await loc.count():
                await loc.click(timeout=3000)
                await page.wait_for_timeout(1000)
                for ns in ('li[data-index="1"]', 'div[role="menuitemradio"]:has-text("Newest")',
                           'li:has-text("Newest")'):
                    try:
                        n = page.locator(ns).first
                        if await n.count():
                            await n.click(timeout=2000)
                            await page.wait_for_timeout(2000)
                            break
                    except Exception:
                        continue
                break
        except Exception:
            continue
    panel = None
    for psel in ('div[role="feed"]', 'div.m6QErb[aria-label]', 'div.m6QErb'):
        try:
            p = page.locator(psel).first
            if await p.count():
                panel = p
                break
        except Exception:
            continue
    for _ in range(2):
        try:
            await page.keyboard.press("End")
        except Exception:
            pass
        await page.wait_for_timeout(1200)

    seen, count, stop, no_new, attempts = set(), 0, False, 0, 0
    card_sels = ('div[data-review-id]', 'div.jftiEf')
    date_re = re.compile(
        r"(?:\d+\s+(?:hour|minute|second|day|week|month|year)s?\s+ago|"
        r"a\s+(?:day|week|month|year)\s+ago|yesterday|just\s+now|"
        r"(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\s+\d{1,2},?\s+\d{4})",
        re.I,
    )
    while not stop and no_new < 7 and attempts < 22:
        attempts += 1
        cards = []
        for cs in card_sels:
            try:
                loc = page.locator(cs)
                n = await loc.count()
                for i in range(n):
                    cards.append(loc.nth(i))
            except Exception:
                pass
        uniq, seen_ids = [], set()
        for c in cards:
            try:
                rid = await c.get_attribute("data-review-id")
            except Exception:
                rid = None
            rid = rid or f"id-{id(c)}"
            if rid not in seen_ids:
                seen_ids.add(rid)
                uniq.append(c)
        new = 0
        for card in uniq:
            try:
                rid = await card.get_attribute("data-review-id")
            except Exception:
                rid = None
            rid = rid or f"id-{id(card)}"
            if rid in seen:
                continue
            seen.add(rid)
            new += 1
            date_str = ""
            try:
                txt = await card.inner_text(timeout=2000)
                for line in txt.split("\n"):
                    line = line.strip()
                    if date_re.search(line) and not re.match(r"^[\d.★\s]+$", line):
                        date_str = line
                        break
            except Exception:
                pass
            resolved = resolve_date(date_str, now_ist)
            if resolved == snap_date:
                count += 1
            elif resolved and resolved < snap_date:
                stop = True
                break
        no_new = 0 if new else no_new + 1
        if not stop:
            scrolled = False
            if panel:
                try:
                    box = await panel.bounding_box()
                    if box:
                        await page.mouse.move(box["x"] + box["width"] / 2,
                                              box["y"] + box["height"] / 2)
                        await page.mouse.wheel(0, box["height"] * 1.8)
                        scrolled = True
                except Exception:
                    pass
            if not scrolled:
                try:
                    await page.keyboard.press("End")
                except Exception:
                    pass
            await page.wait_for_timeout(random.randint(900, 1400))
    return count


async def scrape_branch(context, branch, snap_date, old_stars, now_ist):
    name, place_id = branch["name"], branch["place_id"]
    result = {"live": None, "stars": None, "daily": 0, "method": "scroll", "error": None}
    for attempt in range(1, 4):
        result["error"] = None
        page = None
        try:
            if attempt > 1:
                await asyncio.sleep(attempt * 2 + random.randint(1, 3))
            page = await context.new_page()
            captured = []

            async def on_response(r):
                try:
                    if any(k in r.url for k in ("/maps/preview/place", "/maps/rpc/listugc",
                                                "/maps/preview/review")):
                        txt = await r.text()
                        if len(txt) > 200:
                            captured.append(txt)
                except Exception:
                    pass

            page.on("response", on_response)
            url = f"https://www.google.com/maps/place/?q=place_id:{place_id}&hl=en&gl=US"
            await page.goto(url, wait_until="load", timeout=45000)
            await page.wait_for_timeout(9000)
            for sel in ('#L2AGLb', 'button:has-text("Accept all")', 'button:has-text("I agree")'):
                try:
                    btn = page.locator(sel).first
                    if await btn.count():
                        await btn.click()
                        await page.wait_for_timeout(2000)
                        await page.goto(url, wait_until="load", timeout=45000)
                        await page.wait_for_timeout(8000)
                        break
                except Exception:
                    pass
            if captured:
                txt = "\n".join(captured)
                for pat in (r'"userRatingCount"[:\s,]*(\d+)', r'"reviewCount"[:\s,]*(\d+)',
                            r'"ratingCount"[:\s,]*(\d+)'):
                    m = re.search(pat, txt)
                    if m and int(m.group(1)) > 0:
                        result["live"] = int(m.group(1))
                        break
                for pat in (r'"ratingValue"[:\s,]*"?([\\d.]+)"?', r'"averageRating"[:\s,]*"?([\\d.]+)"?'):
                    m = re.search(pat, txt)
                    if m:
                        v = float(m.group(1))
                        if 1.0 <= v <= 5.0:
                            result["stars"] = v
                            break
            if result["live"] is None:
                live, stars = await _get_overall_and_rating(page)
                result["live"] = live
                if stars:
                    result["stars"] = stars
            if not result["stars"]:
                result["stars"] = old_stars
            if result["live"] is None:
                for sel in ('div[role="tab"]:has-text("Reviews")', 'button[aria-label*="Reviews"]'):
                    try:
                        loc = page.locator(sel).first
                        if await loc.count():
                            await loc.click(timeout=3000)
                            await page.wait_for_timeout(3000)
                            break
                    except Exception:
                        continue
                live2, _ = await _get_overall_and_rating(page)
                if live2:
                    result["live"] = live2
                    result["method"] = "scroll-header"
            if result["live"] is None:
                result["error"] = "all methods failed (limited view or bot check)"
                continue
            try:
                result["daily"] = await _count_reviews_by_scroll(page, snap_date, now_ist)
            except Exception:
                result["daily"] = 0
            break
        except Exception as e:
            result["error"] = str(e)
        finally:
            if page:
                try:
                    await page.close()
                except Exception:
                    pass
    return result


# ------------------------------------------------------------------ driver
async def scrape_date(context, data, snap_date, now_ist):
    all_dates = stored_dates(data)
    before = [d for d in all_dates if d < snap_date]
    baseline = before[-1] if before else None
    baseline_snap = data["daily"].get(baseline, {}) if baseline else {}
    if baseline:
        gap = (datetime.strptime(snap_date, "%Y-%m-%d") -
               datetime.strptime(baseline, "%Y-%m-%d")).days
        if gap != 1:
            print(f"  ! {gap}-day gap since {baseline}; counts are cumulative until backfill completes")
    if snap_date not in data["daily"]:
        data["daily"][snap_date] = {}

    snap_month = snap_date[:7]
    month_before = [d for d in all_dates if d.startswith(snap_month) and d < snap_date]
    results, success, failed = {}, 0, []
    sem = asyncio.Semaphore(MAX_CONCURRENT)

    async def bounded(b):
        nonlocal success
        async with sem:
            bid = str(b["id"])
            old = data.get("branches", {}).get(bid, {}).get("star_rating", 0)
            prev = baseline_snap.get(bid, {}).get(
                "total_snap", data.get("branches", {}).get(bid, {}).get("overall", 0))
            print(f" [{b['id']:02d}/{TOTAL_BRANCHES}] {b['name']:<25}", end=" ", flush=True)
            try:
                res = await scrape_branch(context, b, snap_date, old, now_ist)
            except Exception as e:
                res = {"live": None, "stars": None, "daily": 0, "method": "error", "error": str(e)}
            if res.get("error"):
                failed.append(b["name"])
                print(f"-> FAILED: {res['error']} x")
            else:
                results[bid] = res
                delta = res["live"] - prev if res["live"] and prev and res["live"] > prev else res["daily"]
                print(f"-> {res['live']:,} total +{delta} new {res['stars']}* ({res['method']})")
                success += 1
            await asyncio.sleep(random.randint(1, 3))

    await asyncio.gather(*[bounded(b) for b in BRANCHES])

    for b in BRANCHES:
        bid = str(b["id"])
        if bid not in results:
            continue
        r = results[bid]
        prev = baseline_snap.get(bid, {}).get(
            "total_snap", data["branches"].get(bid, {}).get("overall", 0))
        if r["daily"] > 0:
            daily = r["daily"]
        elif r["live"] and prev and r["live"] > prev:
            daily = r["live"] - prev
            r["method"] = "delta"
        else:
            daily = max(0, r["daily"])
        month_sum = sum(data["daily"].get(d, {}).get(bid, {}).get("daily_count", 0)
                        for d in month_before)
        monthly = month_sum + daily
        data["daily"][snap_date][bid] = {
            "total_snap": r["live"], "daily_count": daily, "monthly": monthly,
            "star_rating": r["stars"] or 0, "method": r["method"],
        }
        data["branches"][bid] = {
            "id": b["id"], "name": b["name"], "agm": b["agm"],
            "overall": r["live"], "star_rating": r["stars"] or 0, "monthly": monthly,
        }

    data.setdefault("logs", []).insert(0, {
        "ran_at": datetime.now(timezone.utc).isoformat(), "snap_date": snap_date,
        "baseline_date": baseline, "success": success, "failed": len(failed),
        "failed_names": failed,
    })
    data["logs"] = data["logs"][:50]
    data["last_updated"] = datetime.now(timezone.utc).isoformat()
    save_data(data)
    print(f"\nDone: {success}/{TOTAL_BRANCHES} for {snap_date} (failed: {failed})")
    return success, failed


async def run():
    args = parse_args()
    now_utc = datetime.now(timezone.utc)
    now_ist = now_utc + IST_OFFSET
    data = load_data()
    dates = planned_dates(data, now_ist, args)

    print("=== Sathya Review Scraper ===")
    print(f"DATA_FILE   : {DATA_FILE}")
    print(f"Run time IST: {now_ist.strftime('%Y-%m-%d %H:%M IST')}")
    print(f"Stored dates: {stored_dates(data)[-3:] or '(none)'}")
    print(f"To scrape   : {dates or '(nothing - already up to date)'}")
    if args.dry_run:
        return
    if not dates:
        return

    from playwright.async_api import async_playwright   # lazy: --dry-run needs no browser deps
    async with async_playwright() as p:
        brave = (shutil.which("brave") or shutil.which("brave-browser") or
                 shutil.which("google-chrome") or shutil.which("chromium"))
        if not brave:
            for pat in ("chromium-*/chrome-linux/chrome", "chromium-*/chrome-linux/chromium"):
                cands = sorted((Path.home() / ".cache/ms-playwright").glob(pat))
                if cands:
                    brave = str(cands[-1])
                    break
        if not brave:
            print("[FATAL] No browser. Run: playwright install chromium")
            sys.exit(1)
        browser = await p.chromium.launch(
            executable_path=brave, headless=True,
            args=["--no-sandbox", "--disable-gpu", "--disable-dev-shm-usage",
                  "--disable-blink-features=AutomationControlled"],
        )
        context = await browser.new_context(
            locale="en-US", viewport={"width": 1366, "height": 768},
            extra_http_headers={"Accept-Language": "en-US,en;q=0.9"},
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                       "(KHTML, like Gecko) Chrome/136.0.0.0 Safari/537.36",
        )
        await context.add_init_script(
            "Object.defineProperty(navigator, 'webdriver', {get: () => undefined}); "
            "window.chrome = { runtime: {} };"
        )
        print(f" [browser] {brave}")
        try:
            wp = await context.new_page()
            await wp.goto("https://www.google.com/maps?hl=en&gl=US",
                          wait_until="load", timeout=20000)
            await wp.wait_for_timeout(2000)
            for sel in ('#L2AGLb', 'button:has-text("Accept all")'):
                try:
                    btn = wp.locator(sel).first
                    if await btn.count():
                        await btn.click()
                        await wp.wait_for_timeout(1000)
                        break
                except Exception:
                    pass
            await wp.close()
            print(" [warm-up] ok")
        except Exception:
            print(" [warm-up] skipped")

        for snap_date in dates:
            print(f"\n--- Scraping {snap_date} ---")
            await scrape_date(context, data, snap_date, now_ist)
        await browser.close()


if __name__ == "__main__":
    try:
        asyncio.run(run())
    except SystemExit:
        raise
    except Exception as e:
        print(f"\n[FATAL] {e}")
        traceback.print_exc()
        sys.exit(1)
