//! Install the Chromium build that matches this crate's bundled Playwright driver.
//! Run once on a new machine / CI runner:
//!   cargo run --release --example install-browsers

#[tokio::main]
async fn main() -> Result<(), Box<dyn std::error::Error>> {
    // --with-deps also installs the OS libraries Chromium needs on Linux.
    playwright_rs::install_browsers_with_deps(Some(&["chromium"])).await?;
    Ok(())
}
