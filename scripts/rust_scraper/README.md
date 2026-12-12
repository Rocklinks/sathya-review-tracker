# Rust alternate scraper

This is an **alternate implementation** of `scripts/scraper.py`, written in Rust
with [`playwright-rs`](https://crates.io/crates/playwright-rs). It solves the
same problem — GitHub delays scheduled runs by hours, and the old scraper
computed "yesterday" at actual run time, so whole days were skipped.

## How it fixes it

1. Uses a **fixed IST reference time** for every relative review date
   ("2 days ago", "5 hours ago", …) instead of interpreting them against the
   requested date. Delayed runs therefore still attribute reviews correctly.
2. **Backfills gaps**: on every run it finds the last stored date in
   `docs/data/reviews.json` and processes every missing date through
   yesterday IST (capped at 7 by default).
3. Skips work entirely when the data is already up to date.

The same logic was also added to the Python scraper, so the two implementations
produce the same `daily` / `branches` / `logs` structure and can be used
interchangeably.

## Run locally

```bash
cd scripts/rust_scraper
cargo run --release --example install-browsers   # once per machine
cargo run --release -- --repo ../..              # auto backfill
cargo run --release -- --repo ../.. --date 2026-12-11
cargo run --release -- --repo ../.. --dry-run    # show plan, no browser
```

Useful flags: `--no-backfill`, `--max-backfill-days N`.

## Use it in GitHub Actions

`alternate-workflow.yml` in this folder is a ready-to-use workflow. Copy it to
`.github/workflows/rust-scraper.yml` to get a Rust-driven alternate job. It is
`workflow_dispatch` + scheduled, and shares the `scraper-push` concurrency
group with the Python job so the two never push at the same time.

> Note: modifying files under `.github/workflows/` requires a GitHub token with
> the `workflow` scope (`gh auth refresh -h github.com -s workflow`). Without
> it, add the YAML manually in the GitHub web UI.

## Files

- `src/main.rs` — scraper (branch list, date resolution, scrolling, JSON write)
- `examples/install-browsers.rs` — installs the matching Chromium build
- `alternate-workflow.yml` — optional GitHub Actions job
