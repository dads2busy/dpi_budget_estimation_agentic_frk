# tools/dod_downloader.py

"""
Automated downloader for DoD R-1 budget exhibits.

Attempts to download R-1 files from DoD Comptroller website.
Prioritizes Excel files over PDFs for easier parsing.
"""

import re
import time
from pathlib import Path
from typing import Literal

import requests
from bs4 import BeautifulSoup

from config import logger, settings


class R1DownloadResult:
    """Result of R-1 file download attempt."""

    def __init__(
        self,
        fiscal_year: int,
        success: bool,
        file_path: Path | None = None,
        file_type: Literal["excel", "pdf"] | None = None,
        file_size_mb: float = 0.0,
        source_url: str = "",
        error: str = "",
    ):
        self.fiscal_year = fiscal_year
        self.success = success
        self.file_path = file_path
        self.file_type = file_type
        self.file_size_mb = file_size_mb
        self.source_url = source_url
        self.error = error


def download_r1_file(
    fiscal_year: int,
    output_dir: Path | None = None,
    force_redownload: bool = False,
) -> R1DownloadResult:
    """
    Download DoD R-1 file for a specific fiscal year.

    Priority: Excel (.xlsx, .xls) > PDF (.pdf)

    Args:
        fiscal_year: Fiscal year (e.g., 2025)
        output_dir: Where to save file (default: settings.raw_data_dir)
        force_redownload: If True, download even if file exists

    Returns:
        R1DownloadResult with download status and file info

    Example:
        >>> result = download_r1_file(2025)
        >>> if result.success:
        ...     print(f"Downloaded: {result.file_path}")
    """
    if output_dir is None:
        output_dir = settings.raw_data_dir

    output_dir.mkdir(parents=True, exist_ok=True)

    # Check if file already exists
    if not force_redownload:
        existing_file = _check_existing_file(fiscal_year, output_dir)
        if existing_file:
            return existing_file

    logger.info(f"Attempting to download R-1 file for FY{fiscal_year}")

    # Try multiple URL strategies
    strategies = [
        _try_budget_materials_page,
        _try_direct_r1_links,
        _try_archive_page,
    ]

    for strategy in strategies:
        try:
            result = strategy(fiscal_year, output_dir)
            if result.success:
                return result
        except Exception as e:
            logger.debug(f"Strategy {strategy.__name__} failed: {e}")
            continue

    # All strategies failed
    error_msg = (
        f"Could not automatically download R-1 file for FY{fiscal_year}. Please download manually."
    )
    logger.warning(error_msg)
    _print_manual_instructions(fiscal_year, output_dir)

    return R1DownloadResult(
        fiscal_year=fiscal_year,
        success=False,
        error=error_msg,
    )


def _check_existing_file(fiscal_year: int, output_dir: Path) -> R1DownloadResult | None:
    """Check if R-1 file already exists."""
    # Check for Excel (preferred)
    for ext in [".xlsx", ".xls"]:
        excel_path = output_dir / f"dod_r1_fy{fiscal_year}{ext}"
        if excel_path.exists():
            size_mb = excel_path.stat().st_size / (1024 * 1024)
            logger.info(
                f"FY{fiscal_year}: Using existing file {excel_path.name} ({size_mb:.1f} MB)"
            )
            return R1DownloadResult(
                fiscal_year=fiscal_year,
                success=True,
                file_path=excel_path,
                file_type="excel",
                file_size_mb=size_mb,
            )

    # Check for PDF (fallback)
    pdf_path = output_dir / f"dod_r1_fy{fiscal_year}.pdf"
    if pdf_path.exists():
        size_mb = pdf_path.stat().st_size / (1024 * 1024)
        logger.info(f"FY{fiscal_year}: Using existing file {pdf_path.name} ({size_mb:.1f} MB)")
        return R1DownloadResult(
            fiscal_year=fiscal_year,
            success=True,
            file_path=pdf_path,
            file_type="pdf",
            file_size_mb=size_mb,
        )

    return None


def _try_budget_materials_page(fiscal_year: int, output_dir: Path) -> R1DownloadResult:
    """
    Strategy 1: Scrape Budget Materials page for fiscal year.

    URL pattern: https://comptroller.defense.gov/Budget-Materials/Budget{year}/
    """
    base_url = "https://comptroller.defense.gov"
    budget_page_url = f"{base_url}/Budget-Materials/Budget{fiscal_year}/"

    logger.info(f"Strategy 1: Checking {budget_page_url}")

    response = requests.get(budget_page_url, timeout=30)
    response.raise_for_status()

    soup = BeautifulSoup(response.text, "html.parser")

    # Look for R-1 links with various text patterns
    r1_link_patterns = [
        r"R-1.*Line.*Item",
        r"RDT&E.*Programs.*\(R-1\)",
        r"R-1.*Exhibit",
        r"Research.*Development.*Test.*Evaluation.*R-1",
        r"^R-?1$",  # Just "R-1" or "R1"
        r"R-1.*Details",
        r"r1\.xlsx",  # Match filename directly
        r"FY\d{4}_r1",  # Match FY2024_r1 pattern
    ]

    # First pass: Look for Excel files (priority)
    excel_links = _find_matching_links(soup, r1_link_patterns, [".xlsx", ".xls"])
    for link_text, file_url in excel_links:
        result = _download_file(file_url, fiscal_year, output_dir, "excel", base_url, link_text)
        if result.success:
            return result

    # Second pass: Look for PDF files (fallback)
    pdf_links = _find_matching_links(soup, r1_link_patterns, [".pdf"])
    for link_text, file_url in pdf_links:
        result = _download_file(file_url, fiscal_year, output_dir, "pdf", base_url, link_text)
        if result.success:
            return result

    raise Exception(f"No R-1 files found on {budget_page_url}")


def _try_direct_r1_links(fiscal_year: int, output_dir: Path) -> R1DownloadResult:
    """
    Strategy 2: Try common direct download URL patterns.

    Some years have predictable URL patterns.
    """
    # The actual hosting domain is comptroller.war.gov (not defense.gov)
    base_urls = [
        "https://comptroller.war.gov",
        "https://comptroller.defense.gov",
    ]

    # Common URL patterns (based on actual FY2024 structure)
    url_patterns = [
        # FY2024 actual patterns
        "/Portals/45/Documents/defbudget/FY{fy}/r1.xlsx",
        "/Portals/45/Documents/defbudget/FY{fy}/FY{fy}_r1.pdf",
        # Other common patterns
        "/Portals/45/Documents/defbudget/FY{fy}/fy{fy}_r1.xlsx",
        "/Portals/45/Documents/defbudget/fy{fy}/r1.xlsx",
        "/Portals/45/Documents/defbudget/fy{fy}/FY{fy}_r1.pdf",
        "/Budget-Materials/Budget{fy}/FY{fy}_R-1_Line_Items.xlsx",
        "/Budget-Materials/Budget{fy}/FY{fy}_R-1.pdf",
    ]

    logger.info(f"Strategy 2: Trying direct URL patterns")

    # Try all combinations of base URLs and patterns
    for base_url in base_urls:
        for pattern in url_patterns:
            url = base_url + pattern.format(fy=fiscal_year)

            try:
                # Try HEAD request first (faster)
                response = requests.head(url, timeout=10, allow_redirects=True)
                if response.status_code == 200:
                    # File exists! Download it
                    file_type = "excel" if url.endswith((".xlsx", ".xls")) else "pdf"
                    logger.info(f"Found file at: {url}")
                    result = _download_file(
                        url, fiscal_year, output_dir, file_type, base_url, "Direct URL"
                    )
                    if result.success:
                        return result
            except Exception:
                continue

    raise Exception("No direct URL patterns matched")


def _try_archive_page(fiscal_year: int, output_dir: Path) -> R1DownloadResult:
    """
    Strategy 3: Check budget archives page.

    Some older years may be in an archives section.
    """
    base_url = "https://comptroller.defense.gov"
    archive_url = f"{base_url}/Budget-Materials/"

    logger.info(f"Strategy 3: Checking archives at {archive_url}")

    response = requests.get(archive_url, timeout=30)
    response.raise_for_status()

    soup = BeautifulSoup(response.text, "html.parser")

    # Look for links to the specific fiscal year
    fy_pattern = rf"Budget{fiscal_year}|FY.?{fiscal_year}|{fiscal_year}.?Budget"

    for link in soup.find_all("a"):
        # Safely get href attribute
        href_attr = link.get("href")

        # Skip if no href
        if href_attr is None:
            continue

        # Handle both string and list (for multi-valued attributes)
        if isinstance(href_attr, list):
            # Multi-valued attribute (shouldn't happen for href, but be defensive)
            if not href_attr:
                continue
            href = str(href_attr[0])
        else:
            href = str(href_attr)

        # Get link text
        link_text = link.get_text().strip()

        # Check if link text matches fiscal year pattern
        if re.search(fy_pattern, link_text, re.IGNORECASE):
            # Make URL absolute
            year_page_url = href
            if not year_page_url.startswith("http"):
                if year_page_url.startswith("/"):
                    year_page_url = base_url + year_page_url
                else:
                    year_page_url = base_url + "/" + year_page_url

            # Recursively call budget materials strategy on this page
            try:
                logger.info(f"Found archive link for FY{fiscal_year}: {year_page_url}")
                return _try_budget_materials_page(fiscal_year, output_dir)
            except Exception as e:
                logger.debug(f"Failed to download from archive link: {e}")
                continue

    raise Exception(f"FY{fiscal_year} not found in archives")


def _find_matching_links(
    soup: BeautifulSoup,
    text_patterns: list[str],
    file_extensions: list[str],
) -> list[tuple[str, str]]:
    """
    Find links matching text patterns and file extensions.

    Returns:
        List of (link_text, url) tuples
    """
    matches: list[tuple[str, str]] = []

    for link in soup.find_all("a"):
        # Safely get href attribute
        href_attr = link.get("href")

        # Skip if no href
        if href_attr is None:
            continue

        # Handle both string and list (for multi-valued attributes)
        if isinstance(href_attr, list):
            if not href_attr:
                continue
            href = str(href_attr[0])
        else:
            href = str(href_attr)

        # Get link text
        link_text = link.get_text().strip()

        # Check if href has the right extension
        href_lower = href.lower()
        has_ext = any(href_lower.endswith(ext.lower()) for ext in file_extensions)

        # If it has the right extension, check patterns
        if has_ext:
            # Match on either link text OR href path
            matches_text = any(
                re.search(pattern, link_text, re.IGNORECASE) for pattern in text_patterns
            )

            # Also match on href path itself (for cases like "r1.xlsx")
            matches_href = any(re.search(pattern, href, re.IGNORECASE) for pattern in text_patterns)

            if matches_text or matches_href:
                matches.append((link_text, href))

    return matches


def _download_file(
    file_url: str,
    fiscal_year: int,
    output_dir: Path,
    file_type: Literal["excel", "pdf"],
    base_url: str,
    link_text: str,
) -> R1DownloadResult:
    """Download a file from URL."""
    # Ensure file_url is a string
    file_url = str(file_url)

    # Make URL absolute - handle both relative and cross-domain links
    if not file_url.startswith("http"):
        if file_url.startswith("/"):
            # Check if it's a protocol-relative URL (//comptroller.war.gov)
            if file_url.startswith("//"):
                file_url = "https:" + file_url
            else:
                # Relative path - use base_url
                file_url = base_url + file_url
        else:
            file_url = base_url + "/" + file_url

    # Determine output filename
    if file_type == "excel":
        # Prefer .xlsx extension
        ext = ".xlsx" if file_url.endswith(".xlsx") else ".xls"
    else:
        ext = ".pdf"

    output_path = output_dir / f"dod_r1_fy{fiscal_year}{ext}"

    logger.info(f"Found R-1 file: '{link_text}'")
    logger.info(f"Downloading from: {file_url}")
    logger.info(f"Saving to: {output_path}")

    try:
        # Download with streaming for large files
        response = requests.get(
            file_url,
            timeout=settings.download_timeout_seconds,
            stream=True,
            headers={"User-Agent": settings.user_agent},
        )
        response.raise_for_status()

        # Write file in chunks
        with open(output_path, "wb") as f:
            for chunk in response.iter_content(chunk_size=settings.download_chunk_size):
                if chunk:
                    f.write(chunk)

        file_size_mb = output_path.stat().st_size / (1024 * 1024)
        logger.info(f"✓ Downloaded {file_size_mb:.1f} MB ({file_type.upper()} file)")

        return R1DownloadResult(
            fiscal_year=fiscal_year,
            success=True,
            file_path=output_path,
            file_type=file_type,
            file_size_mb=file_size_mb,
            source_url=file_url,
        )

    except Exception as e:
        logger.warning(f"Failed to download from {file_url}: {e}")
        return R1DownloadResult(
            fiscal_year=fiscal_year,
            success=False,
            error=str(e),
        )


def download_all_r1_files(
    fiscal_years: list[int] | None = None,
    output_dir: Path | None = None,
    force_redownload: bool = False,
) -> dict[int, R1DownloadResult]:
    """
    Download R-1 files for multiple fiscal years.

    Args:
        fiscal_years: List of fiscal years (default: settings.fiscal_years)
        output_dir: Where to save files (default: settings.raw_data_dir)
        force_redownload: If True, redownload existing files

    Returns:
        Dict mapping fiscal_year -> R1DownloadResult

    Example:
        >>> results = download_all_r1_files([2023, 2024, 2025])
        >>> successful = [fy for fy, r in results.items() if r.success]
        >>> print(f"Downloaded {len(successful)} files")
    """
    if fiscal_years is None:
        fiscal_years = settings.fiscal_years

    if output_dir is None:
        output_dir = settings.raw_data_dir

    logger.info("=" * 80)
    logger.info(f"DOWNLOADING R-1 FILES FOR {len(fiscal_years)} FISCAL YEARS")
    logger.info("=" * 80)

    results = {}

    for i, fy in enumerate(fiscal_years, 1):
        logger.info(f"\n[{i}/{len(fiscal_years)}] Processing FY{fy}")

        result = download_r1_file(fy, output_dir, force_redownload)
        results[fy] = result

        # Be polite - wait between requests
        if i < len(fiscal_years):
            time.sleep(2)

    # Print summary
    logger.info("\n" + "=" * 80)
    logger.info("DOWNLOAD SUMMARY")
    logger.info("=" * 80)

    successful = [fy for fy, r in results.items() if r.success]
    failed = [fy for fy, r in results.items() if not r.success]

    logger.info(f"✓ Successful: {len(successful)}/{len(fiscal_years)}")
    if successful:
        for fy in successful:
            r = results[fy]
            logger.info(f"  - FY{fy}: {r.file_path.name} ({r.file_size_mb:.1f} MB, {r.file_type})")

    if failed:
        logger.warning(f"\n✗ Failed: {len(failed)}/{len(fiscal_years)}")
        for fy in failed:
            logger.warning(f"  - FY{fy}: {results[fy].error}")
        logger.info("\nFor failed downloads, use manual download:")
        for fy in failed:
            _print_manual_instructions(fy, output_dir)

    logger.info("=" * 80)

    return results


def _print_manual_instructions(fiscal_year: int, output_dir: Path):
    """Print manual download instructions."""
    base_url = "https://comptroller.defense.gov/Budget-Materials"
    print(f"\nManual download for FY{fiscal_year}:")
    print(f"  1. Visit: {base_url}/Budget{fiscal_year}/")
    print(f"  2. Look for 'R-1' or 'RDT&E Programs (R-1)'")
    print(f"  3. Download the Excel file (preferred) or PDF")
    print(f"  4. Save as: {output_dir}/dod_r1_fy{fiscal_year}.xlsx")


if __name__ == "__main__":
    # Test downloading all fiscal years
    results = download_all_r1_files()

    # Exit code for scripts
    import sys

    failed_count = sum(1 for r in results.values() if not r.success)
    sys.exit(failed_count)
