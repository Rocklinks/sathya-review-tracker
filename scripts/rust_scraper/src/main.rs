//! Sathya Google-review scraper, Rust edition.
//!
//! Alternate fix for the skipped-day problem: whenever it runs it fills *every*
//! missing date from the last stored date through yesterday (IST), using a
//! fixed IST reference time. It does not depend on when GitHub gets around to
//! running the schedule.
//!
//!   cargo run --release -- --dry-run
//!   cargo run --release -- --date 2026-12-11
//!   cargo run --release --                 # auto backfill

use anyhow::{anyhow, Context, Result};
use chrono::{DateTime, Duration as ChronoDuration, FixedOffset, NaiveDate, Utc};
use playwright_rs::Playwright;
use regex::Regex;
use serde_json::{json, Value};
use std::{
    collections::HashSet,
    env,
    fs,
    path::{Path, PathBuf},
    time::Duration,
};
use tokio::time::sleep;

const IST_SECONDS: i32 = 5 * 3600 + 30 * 60;

#[derive(Clone, Copy)]
struct Branch {
    id: i32,
    name: &'static str,
    place_id: &'static str,
    agm: &'static str,
}

const BRANCHES: &[Branch] = &[
    Branch { id: 1, name: "Tuticorin-1", place_id: "ChIJ5zJNoJfvAzsR-bJE_3bbNYw", agm: "Siva" },
    Branch { id: 2, name: "Tuticorin-2", place_id: "ChIJH6gY4-PvAzsRJ50skTlx3cs", agm: "Siva" },
    Branch { id: 3, name: "Thiruchendur-1", place_id: "ChIJeXA4vJKRAzsRBovAtv6lMuQ", agm: "Siva" },
    Branch { id: 4, name: "Thisayanvilai-1", place_id: "ChIJVWkvdfh_BDsRdvtimKCLS5Y", agm: "Siva" },
    Branch { id: 5, name: "Eral-2", place_id: "ChIJbwAA0KGMAzsRkQilW5PceeA", agm: "Siva" },
    Branch { id: 6, name: "Udankudi", place_id: "ChIJPQAAACyEAzsRgjznQ1GLom0", agm: "Siva" },
    Branch { id: 7, name: "Tirunelveli-1", place_id: "ChIJ2RU2NvQRBDsRq-Fw7IVwx7k", agm: "John" },
    Branch { id: 8, name: "Valliyur-1", place_id: "ChIJcVNk6TtnBDsRBoP4zpExt5k", agm: "John" },
    Branch { id: 9, name: "Ambasamudram-1", place_id: "ChIJ9SGeIi85BDsRZk4QdyW9BSY", agm: "John" },
    Branch { id: 10, name: "Anjugramam-1", place_id: "ChIJ4yeJebLtBDsRDceoxujdGyc", agm: "John" },
    Branch { id: 11, name: "Kalakadu-1", place_id: "ChIJI4_1QNFDBDsRgR4C7NzMxwU", agm: "John" },
    Branch { id: 12, name: "Nagercoil", place_id: "ChIJe1LZBiTxBDsRJFLjlbgZoIs", agm: "Jeeva" },
    Branch { id: 13, name: "Marthandam", place_id: "ChIJcWptCRdVBDsRlJh2q0-rnfY", agm: "Jeeva" },
    Branch { id: 14, name: "Thuckalay-1", place_id: "ChIJc9QgEub4BDsRoyDR4Wd6tYA", agm: "Jeeva" },
    Branch { id: 15, name: "Colachel-1", place_id: "ChIJgRkBLw39BDsR58D0lwNo5Ts", agm: "Jeeva" },
    Branch { id: 16, name: "Kulasekharam-1", place_id: "ChIJw0Ep-kNXBDsRe5ad32jAeAk", agm: "Jeeva" },
    Branch { id: 17, name: "Monday Market", place_id: "ChIJTceRGAD5BDsR65i3YNTcYHk", agm: "Jeeva" },
    Branch { id: 18, name: "Karungal-1", place_id: "ChIJfTP5ASr_BDsRgsBaeQltkw4", agm: "Jeeva" },
    Branch { id: 19, name: "Kovilpatti", place_id: "ChIJHY0o-26yBjsRt7wbXB1pDUE", agm: "Seenivasan" },
    Branch { id: 20, name: "Ramnad", place_id: "ChIJNVVVVaGiATsRnunSgOTvbE8", agm: "Seenivasan" },
    Branch { id: 21, name: "Paramakudi", place_id: "ChIJ-dgjBzQHATsRf27FWAJgmsA", agm: "Seenivasan" },
    Branch { id: 22, name: "Sayalkudi-1", place_id: "ChIJRTqudn9lATsR2fYyMmxlOrw", agm: "Seenivasan" },
    Branch { id: 23, name: "Villathikullam", place_id: "ChIJi_wAkwVbATsRtFl3_V5rGrY", agm: "Seenivasan" },
    Branch { id: 24, name: "Sattur-2", place_id: "ChIJNVVVVcHKBjsR7xMX97RFn8Q", agm: "Seenivasan" },
    Branch { id: 25, name: "Sankarankovil-1", place_id: "ChIJE1mKnhSXBjsRKMQ-9JKQf_c", agm: "Seenivasan" },
    Branch { id: 26, name: "Kayathar-1", place_id: "ChIJx5ebtUgRBDsRMquPZNUJVpw", agm: "Seenivasan" },
    Branch { id: 27, name: "Ramnad-2", place_id: "ChIJcWPpFSSZATsR1ai6lxBXkAw", agm: "Seenivasan" },
    Branch { id: 28, name: "Thenkasi", place_id: "ChIJuaqqquEpBDsRVITw0MMYklc", agm: "Muthuselvam" },
    Branch { id: 29, name: "Thenkasi-2", place_id: "ChIJiwqLye6DBjsRo9v1mWXaycI", agm: "Muthuselvam" },
    Branch { id: 30, name: "Surandai-1", place_id: "ChIJpb1_eEOdBjsRjL9IVCVJhi8", agm: "Muthuselvam" },
    Branch { id: 31, name: "Puliyankudi-1", place_id: "ChIJjZqoc46RBjsRQTGHnNC8xxA", agm: "Muthuselvam" },
    Branch { id: 32, name: "Sengottai-1", place_id: "ChIJw3zzKiaBBjsR9KDyGpn1nXU", agm: "Muthuselvam" },
    Branch { id: 33, name: "Rajapalayam", place_id: "ChIJW2ot-NDpBjsRMTfMF2IV-xE", agm: "Muthuselvam" },
    Branch { id: 34, name: "Virudhunagar", place_id: "ChIJN3jzNJgsATsRCU3nrB5ntKE", agm: "Venkatesh" },
    Branch { id: 35, name: "Virudhunagar-2", place_id: "ChIJPezaX7wtATsR9sHhFOG6A1c", agm: "Venkatesh" },
    Branch { id: 36, name: "Aruppukottai", place_id: "ChIJy6qqqgYwATsRbcp-hXnoruM", agm: "Venkatesh" },
    Branch { id: 37, name: "Aruppukottai -2", place_id: "ChIJY04wY58xATsRuoJSichVQQE", agm: "Venkatesh" },
    Branch { id: 38, name: "Sivakasi", place_id: "ChIJI2JvEePOBjsREh8b-x4WF4U", agm: "Venkatesh" },
];

struct Args {
    repo: PathBuf,
    date: Option<String>,
    no_backfill: bool,
    max_backfill: i64,
    dry_run: bool,
}

fn parse_args() -> Result<Args> {
    let mut args = Args {
        repo: PathBuf::from("."),
        date: None,
        no_backfill: false,
        max_backfill: 7,
        dry_run: false,
    };
    let mut it = env::args().skip(1);
    while let Some(a) = it.next() {
        match a.as_str() {
            "--dry-run" => args.dry_run = true,
            "--no-backfill" => args.no_backfill = true,
            "--repo" => args.repo = PathBuf::from(it.next().context("--repo needs a path")?),
            "--date" => args.date = Some(it.next().context("--date needs YYYY-MM-DD")?),
            "--max-backfill-days" => {
                args.max_backfill = it
                    .next()
                    .context("--max-backfill-days needs a number")?
                    .parse()?;
            }
            "-h" | "--help" => {
                println!("Usage: sathya-review-scraper-rs [--repo PATH] [--date YYYY-MM-DD]");
                println!("       [--no-backfill] [--max-backfill-days N] [--dry-run]");
                std::process::exit(0);
            }
            other => return Err(anyhow!("unknown argument: {other}")),
        }
    }
    Ok(args)
}

fn data_file(repo: &Path) -> PathBuf {
    let p = repo.join("docs/data/reviews.json");
    if p.parent().is_some_and(|x| x.exists()) {
        p
    } else {
        repo.join("data/reviews.json")
    }
}

fn load_data(path: &Path) -> Result<Value> {
    for candidate in [path.to_path_buf(), path.parent().unwrap().join("../data/reviews.json")] {
        if let Ok(txt) = fs::read_to_string(&candidate) {
            if let Ok(v) = serde_json::from_str::<Value>(&txt) {
                if v.get("branches").is_some() {
                    println!("[data] loaded {}", candidate.display());
                    return Ok(v);
                }
            }
        }
    }
    let backup_dir = path.parent().unwrap().join("backups");
    if backup_dir.is_dir() {
        let mut names: Vec<_> = fs::read_dir(&backup_dir)?
            .filter_map(|e| e.ok().map(|e| e.file_name().to_string_lossy().into_owned()))
            .filter(|n| n.ends_with(".json"))
            .collect();
        names.sort_by(|a, b| b.cmp(a));
        for n in names {
            if let Ok(txt) = fs::read_to_string(backup_dir.join(&n)) {
                if let Ok(v) = serde_json::from_str::<Value>(&txt) {
                    if v.get("branches").is_some() {
                        println!("[data] restored from backup {n}");
                        return Ok(v);
                    }
                }
            }
        }
    }
    Ok(json!({"branches": {}, "daily": {}, "logs": []}))
}

fn save_data(path: &Path, data: &Value) -> Result<()> {
    let pretty = serde_json::to_string_pretty(data)?;
    let tmp = path.with_file_name(format!("{}.tmp", path.file_name().unwrap().to_string_lossy()));
    fs::write(&tmp, &pretty)?;
    fs::rename(&tmp, path)?;
    let backup_dir = path.parent().unwrap().join("backups");
    fs::create_dir_all(&backup_dir)?;
    let today = Utc::now()
        .with_timezone(&FixedOffset::east_opt(IST_SECONDS).unwrap())
        .format("%Y-%m-%d");
    fs::write(backup_dir.join(format!("reviews_{today}.json")), &pretty)?;
    println!("[data] saved {}", path.display());
    Ok(())
}

fn stored_dates(data: &Value) -> Vec<String> {
    let mut out: Vec<String> = data
        .get("daily")
        .and_then(|d| d.as_object())
        .map(|m| {
            m.keys()
                .filter(|k| NaiveDate::parse_from_str(k, "%Y-%m-%d").is_ok())
                .cloned()
                .collect()
        })
        .unwrap_or_default();
    out.sort();
    out
}

fn planned_dates(
    data: &Value,
    now_ist: &DateTime<FixedOffset>,
    args: &Args,
) -> Result<Vec<String>> {
    let yesterday = (now_ist.date_naive() - ChronoDuration::days(1)).to_string();
    if let Some(d) = &args.date {
        let parsed = NaiveDate::parse_from_str(d, "%Y-%m-%d")
            .with_context(|| format!("--date must be YYYY-MM-DD, got {d}"))?;
        if parsed.to_string() > yesterday {
            return Err(anyhow!("--date {d} is in the future; latest allowed is {yesterday}"));
        }
        return Ok(vec![parsed.to_string()]);
    }
    let all = stored_dates(data);
    if all.is_empty() {
        return Ok(vec![yesterday]);
    }
    let last = all.last().unwrap().clone();
    if last >= yesterday {
        return Ok(vec![]);
    }
    if args.no_backfill {
        return Ok(vec![yesterday]);
    }
    let last_d = NaiveDate::parse_from_str(&last, "%Y-%m-%d")?;
    let gap = (now_ist.date_naive() - ChronoDuration::days(1) - last_d).num_days();
    let cap = args.max_backfill.max(1);
    let start = if gap > cap {
        println!("! gap {gap} days ({last} -> {yesterday}); backfilling latest {cap}");
        now_ist.date_naive() - ChronoDuration::days(cap)
    } else {
        last_d + ChronoDuration::days(1)
    };
    let mut dates = Vec::new();
    let mut d = start;
    while d <= now_ist.date_naive() - ChronoDuration::days(1) {
        dates.push(d.to_string());
        d += ChronoDuration::days(1);
    }
    Ok(dates)
}

fn first_number(s: &str) -> Option<i64> {
    Regex::new(r"\d+").ok()?.find(s)?.as_str().parse().ok()
}

fn resolve_date(label: &str, now_ist: &DateTime<FixedOffset>) -> Option<String> {
    let r = label.trim().to_lowercase();
    if r.is_empty() {
        return None;
    }
    let day = |days: i64| (now_ist.date_naive() - ChronoDuration::days(days)).to_string();
    if r.contains("just now") || r.contains("second") || r.contains("minute") || r.contains("moment") {
        return Some(day(0));
    }
    if r.contains("hour") {
        return Some(day(first_number(&r).unwrap_or(1) / 24));
    }
    if r.contains("yesterday") || r.contains("a day ago") || r.contains("1 day ago") {
        return Some(day(1));
    }
    if r.contains("day") {
        return Some(day(first_number(&r).unwrap_or(1)));
    }
    if r.contains("week") {
        return Some(day(first_number(&r).unwrap_or(1) * 7));
    }
    if r.contains("month") {
        return Some(day(first_number(&r).unwrap_or(1) * 30));
    }
    if r.contains("year") {
        return Some(day(first_number(&r).unwrap_or(1) * 365));
    }
    for fmt in ["%b %d, %Y", "%d %B %Y", "%B %d, %Y", "%d %b %Y", "%Y-%m-%d",
                "%d/%m/%Y", "%m/%d/%Y", "%d-%m-%Y", "%b %d %Y"] {
        if let Ok(d) = NaiveDate::parse_from_str(label.trim(), fmt) {
            return Some(d.to_string());
        }
    }
    if let Some(rest) = r.strip_prefix("edited ") {
        return resolve_date(rest, now_ist);
    }
    None
}

#[derive(Default)]
struct ScrapeResult {
    live: Option<i64>,
    stars: Option<f64>,
    daily: i64,
    method: String,
    error: Option<String>,
}

fn first_i64(re: &Regex, text: &str, min: i64) -> Option<i64> {
    re.captures(text)
        .and_then(|c| c.get(1))
        .and_then(|m| m.as_str().replace(',', "").parse::<i64>().ok())
        .filter(|v| *v > min)
}

fn first_f64(re: &Regex, text: &str) -> Option<f64> {
    re.captures(text)
        .and_then(|c| c.get(1))
        .and_then(|m| m.as_str().parse::<f64>().ok())
        .filter(|v| (1.0..=5.0).contains(v))
}

async fn click_first(page: &playwright_rs::Page, selectors: &[&str], pause_ms: u64) {
    for sel in selectors {
        let loc = page.locator(*sel);
        if loc.count().await.unwrap_or(0) > 0 && loc.click(None).await.is_ok() {
            sleep(Duration::from_millis(pause_ms)).await;
            return;
        }
    }
}

async fn count_reviews_for_date(
    page: &playwright_rs::Page,
    snap_date: &str,
    now_ist: &DateTime<FixedOffset>,
) -> i64 {
    click_first(
        page,
        &[
            "button[aria-label=\"Reviews\"]",
            "button[aria-label*=\"Reviews\"]",
            "div[role=\"tab\"]:has-text(\"Reviews\")",
        ],
        3000,
    )
    .await;
    click_first(
        page,
        &[
            "button[aria-label=\"Sort reviews\"]",
            "button[aria-label*=\"Sort\"]",
            "button:has-text(\"Sort\")",
        ],
        1000,
    )
    .await;
    click_first(page, &["li:has-text(\"Newest\")", "div[role=\"menuitemradio\":has-text(\"Newest\")"], 1500).await;

    for _ in 0..2 {
        let _ = page.keyboard().press("End", None).await;
        sleep(Duration::from_millis(1200)).await;
    }

    let date_re = match Regex::new(
        r"(?:\d+\s+(?:hour|minute|second|day|week|month|year)s?\s+ago|a\s+(?:day|week|month|year)\s+ago|yesterday|just\s+now|(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\s+\d{1,2},?\s+\d{4})",
    ) {
        Ok(r) => r,
        Err(_) => return 0,
    };
    let mut seen: HashSet<String> = HashSet::new();
    let mut count = 0i64;
    let mut no_new = 0i64;
    let mut stop = false;

    for _ in 0..22 {
        let mut cards = page.locator("div[data-review-id]").all().await.unwrap_or_default();
        cards.extend(page.locator("div.jftiEf").all().await.unwrap_or_default());
        let mut fresh = 0i64;
        for card in &cards {
            let txt = card.inner_text().await.unwrap_or_default();
            let id = card.get_attribute("data-review-id").await.ok().flatten().unwrap_or_default();
            let key = format!("{}|{}", id, &txt[..txt.len().min(120)]);
            if !seen.insert(key) {
                continue;
            }
            fresh += 1;
            let mut label = "";
            for line in txt.lines() {
                let l = line.trim();
                if date_re.is_match(l) && !l.chars().all(|c| c.is_ascii_digit() || c == '.' || c == '★' || c.is_whitespace()) {
                    label = l;
                    break;
                }
            }
            if let Some(resolved) = resolve_date(label, now_ist) {
                if resolved == snap_date {
                    count += 1;
                } else if resolved.as_str() < snap_date {
                    stop = true;
                    break;
                }
            }
        }
        no_new = if fresh > 0 { 0 } else { no_new + 1 };
        if stop || no_new >= 7 {
            break;
        }
        let _ = page.keyboard().press("End", None).await;
        sleep(Duration::from_millis(1200)).await;
    }
    count
}

async fn scrape_branch(
    page: &playwright_rs::Page,
    branch: &Branch,
    snap_date: &str,
    old_stars: f64,
    now_ist: &DateTime<FixedOffset>,
) -> ScrapeResult {
    let mut out = ScrapeResult { method: "scroll".into(), stars: Some(old_stars), ..Default::default() };
    let count_re = Regex::new(r"([\d,]+)\s*reviews").unwrap();
    let stars_re = Regex::new(r"(\d\.\d)\s*[★|]").unwrap();
    let url = format!(
        "https://www.google.com/maps/place/?q=place_id:{}&hl=en&gl=US",
        branch.place_id
    );

    for attempt in 1..=3 {
        out.error = None;
        if attempt > 1 {
            sleep(Duration::from_secs(attempt as u64 * 2)).await;
        }
        if page.goto(&url, None).await.is_err() {
            out.error = Some("navigation failed".into());
            continue;
        }
        sleep(Duration::from_secs(9)).await;
        click_first(page, &["#L2AGLb", "button:has-text(\"Accept all\")", "button:has-text(\"I agree\")"], 2000).await;
        if page.locator("#L2AGLb").count().await.unwrap_or(0) > 0 {
            let _ = page.goto(&url, None).await;
            sleep(Duration::from_secs(8)).await;
        }

        let body = page.locator("body").inner_text().await.unwrap_or_default();
        out.live = first_i64(&count_re, &body, 5);
        if let Some(s) = first_f64(&stars_re, &body) {
            out.stars = Some(s);
        }
        if out.live.is_none() {
            click_first(page, &["div[role=\"tab\"]:has-text(\"Reviews\")", "button[aria-label*=\"Reviews\"]"], 3000).await;
            let body2 = page.locator("body").inner_text().await.unwrap_or_default();
            out.live = first_i64(&count_re, &body2, 5);
            if out.live.is_some() {
                out.method = "scroll-header".into();
            }
        }
        if out.live.is_none() {
            // Last resort: embedded JSON in the page HTML.
            let html = page.content().await.unwrap_or_default();
            let re = Regex::new(r#""userRatingCount"[:\s,]*(\d+)"#).unwrap();
            out.live = first_i64(&re, &html, 0);
        }
        if out.live.is_none() {
            out.error = Some("all methods failed (limited view or bot check)".into());
            continue;
        }
        out.daily = count_reviews_for_date(page, snap_date, now_ist).await;
        break;
    }
    out
}

fn num(v: Option<&Value>) -> i64 {
    v.and_then(Value::as_i64).unwrap_or(0)
}

async fn scrape_date(
    page: &playwright_rs::Page,
    data: &mut Value,
    snap_date: &str,
    now_ist: &DateTime<FixedOffset>,
) -> Result<()> {
    let all = stored_dates(data);
    let before: Vec<&String> = all.iter().filter(|d| d.as_str() < snap_date).collect();
    let baseline = before.last().map(|d| d.to_string());
    let obj = data
        .get_mut("daily")
        .and_then(Value::as_object_mut)
        .ok_or_else(|| anyhow!("daily is not an object"))?;
    if !obj.contains_key(snap_date) {
        obj.insert(snap_date.to_string(), json!({}));
    }
    let baseline_snap = baseline
        .as_ref()
        .and_then(|b| data["daily"][b].as_object())
        .cloned()
        .unwrap_or_default();

    let month_before: Vec<String> = all
        .iter()
        .filter(|d| d.starts_with(&snap_date[..7]) && d.as_str() < snap_date)
        .cloned()
        .collect();
    let mut success = 0i32;
    let mut failed: Vec<String> = Vec::new();

    for b in BRANCHES {
        let bid = b.id.to_string();
        let old = data["branches"][&bid]["star_rating"].as_f64().unwrap_or(0.0);
        print!(" [{:02}/{}] {:<25}", b.id, BRANCHES.len(), b.name);
        use std::io::Write;
        let _ = std::io::stdout().flush();
        let r = scrape_branch(page, b, snap_date, old, now_ist).await;
        if let Some(e) = &r.error {
            failed.push(b.name.to_string());
            println!(" -> FAILED: {e}");
            continue;
        }
        let live = r.live.unwrap_or(0);
        let prev = baseline_snap
            .get(&bid)
            .and_then(|v| v.get("total_snap"))
            .and_then(Value::as_i64)
            .unwrap_or_else(|| num(data["branches"][&bid].get("overall")));
        let mut daily = r.daily;
        let mut method = r.method.clone();
        if daily <= 0 && live > prev && prev > 0 {
            daily = live - prev;
            method = "delta".into();
        }
        daily = daily.max(0);
        let monthly: i64 = month_before
            .iter()
            .map(|d| num(data["daily"][d][&bid].get("daily_count")))
            .sum::<i64>()
            + daily;
        let stars = r.stars.unwrap_or(0.0);
        data["daily"][snap_date][&bid] = json!({
            "total_snap": live,
            "daily_count": daily,
            "monthly": monthly,
            "star_rating": stars,
            "method": method,
        });
        data["branches"][&bid] = json!({
            "id": b.id,
            "name": b.name,
            "agm": b.agm,
            "overall": live,
            "star_rating": stars,
            "monthly": monthly,
        });
        println!(" -> {live} total +{daily} new {stars}* ({method})");
        success += 1;
        sleep(Duration::from_millis(1000)).await;
    }

    let ran_at = Utc::now().to_rfc3339();
    let logs = data
        .get_mut("logs")
        .and_then(Value::as_array_mut)
        .ok_or_else(|| anyhow!("logs is not an array"))?;
    logs.insert(0, json!({
        "ran_at": ran_at,
        "snap_date": snap_date,
        "baseline_date": baseline,
        "success": success,
        "failed": failed.len(),
        "failed_names": failed,
    }));
    logs.truncate(50);
    data["last_updated"] = json!(ran_at);
    println!("Done: {success}/{} for {snap_date}", BRANCHES.len());
    Ok(())
}

#[tokio::main]
async fn main() -> Result<()> {
    let args = parse_args()?;
    let now_ist = Utc::now().with_timezone(&FixedOffset::east_opt(IST_SECONDS).unwrap());
    let path = data_file(&args.repo);
    let mut data = load_data(&path)?;
    let dates = planned_dates(&data, &now_ist, &args)?;

    println!("=== Sathya Review Scraper (Rust) ===");
    println!("data     : {}", path.display());
    println!("IST now  : {}", now_ist.format("%Y-%m-%d %H:%M"));
    println!("to scrape: {dates:?}");
    if args.dry_run || dates.is_empty() {
        return Ok(());
    }

    let playwright = Playwright::launch().await?;
    let browser = playwright.chromium().launch().await?;
    let page = browser.new_page().await?;
    let _ = page.goto("https://www.google.com/maps?hl=en&gl=US", None).await;
    sleep(Duration::from_secs(2)).await;
    click_first(&page, &["#L2AGLb", "button:has-text(\"Accept all\")"], 1000).await;

    for snap_date in &dates {
        println!("\n--- {snap_date} ---");
        scrape_date(&page, &mut data, snap_date, &now_ist).await?;
        save_data(&path, &data)?;
    }
    browser.close().await?;
    Ok(())
}
