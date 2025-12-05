# tools/__init__.py
"""
Data acquisition and processing tools for budget documents.

Public API:
  - load_budget_accounts(fiscal_year, datadir) -> Main entry point with caching
  - validate_budget_accounts(accounts) -> Data quality checks
  - scrape_odni_budget_table() -> Download ODNI NIP/MIP data
  - get_nip_mip_totals(fiscal_year) -> Get NIP/MIP totals with live scraping
  - cache_odni_data() -> Pre-cache ODNI data for offline use

Note: DoD R-1 files must be manually downloaded and placed in data/raw.
      Download from: https://comptroller.defense.gov/Budget-Materials/
"""

import json
from pathlib import Path

from config import logger

from .dod_downloader import R1DownloadResult, download_all_r1_files, download_r1_file

# Sub-module imports
from .helpers import (
    infer_agency_from_pe,
    standardize_organization_name,
    validate_budget_accounts,
)
from .odni_scraper import (
    cache_odni_data,
    get_nip_mip_totals,
    get_nip_mip_totals_with_cache,
    load_cached_odni_data,
    scrape_odni_budget_table,
)
from .parsers.excel_parser import parse_official_r1_excel
from .parsers.pdf_parser import parse_r1_pdf

# In-memory cache (fast, lost on exit)
MEMORY_CACHE: dict[str, list[dict]] = {}


def load_budget_accounts(
    fiscal_year: int,
    data_dir: str = "data/raw",  # ← FIXED: Changed from datadir to data_dir
    use_memory_cache: bool = True,
    use_disk_cache: bool = True,
    force_reparse: bool = False,
    auto_download: bool = True,
) -> list[dict]:
    """
    Load budget accounts for a fiscal year with two-tier caching.

    Caching strategy:
      1. Memory cache (fastest - lost after program exit)
      2. Disk cache (persistent JSON - survives restarts)
      3. Re-parse only if both caches miss

    Args:
        fiscal_year: Fiscal year to load (e.g., 2025)
        data_dir: Directory containing data files  # ← FIXED
        use_memory_cache: Enable in-memory cache (default True)
        use_disk_cache: Enable disk cache (default True)
        force_reparse: Force re-parsing even if cached (default False)
        auto_download: If True, attempt to download R-1 file if not found

    Returns:
        List of budget account dictionaries

    Raises:
        FileNotFoundError: If no R-1 file found for the fiscal year

    Note:
        R-1 files must be manually downloaded and placed in data/raw as:
        - dod_r1_fy{fiscal_year}.xlsx (preferred)
        - dod_r1_fy{fiscal_year}.pdf (fallback)

    Example:
        >>> # First call parses Excel/PDF (slow, ~5 min)
        >>> accounts = load_budget_accounts(2024)
        >>> # Second call uses memory cache (instant)
        >>> accounts = load_budget_accounts(2024)
        >>> # After restart, uses disk cache (fast, ~1 sec)
        >>> accounts = load_budget_accounts(2024)
    """
    cache_key = f"{fiscal_year}_{data_dir}"  # ← FIXED
    data_path = Path(data_dir)  # ← FIXED

    # Force reparse if requested
    if force_reparse:
        logger.info(f"Force reparse requested for FY{fiscal_year}")
        use_memory_cache = False
        use_disk_cache = False

    # Tier 1: Check memory cache
    if use_memory_cache and cache_key in MEMORY_CACHE:
        logger.info(f"✓ Using memory cache for FY{fiscal_year}")
        return MEMORY_CACHE[cache_key]

    # Tier 2: Check disk cache
    disk_cache_file = data_path / f"dod_r1_fy{fiscal_year}_parsed.json"

    if use_disk_cache and disk_cache_file.exists():
        logger.info(f"✓ Using disk cache: {disk_cache_file}")
        try:
            with open(disk_cache_file) as f:
                accounts = json.load(f)

            # Store in memory cache for next access
            if use_memory_cache:
                MEMORY_CACHE[cache_key] = accounts

            logger.info(f"Loaded {len(accounts)} accounts from disk cache")
            return accounts

        except Exception as e:
            logger.warning(f"Failed to load disk cache: {e}. Re-parsing...")

    # Tier 3: Parse raw data files
    logger.info(f"No cache found, parsing FY{fiscal_year}...")

    # Look for raw data files
    excel_file = data_path / f"dod_r1_fy{fiscal_year}.xlsx"
    pdf_file = data_path / f"dod_r1_fy{fiscal_year}.pdf"

    # Check if files exist, download if needed
    if not excel_file.exists() and not pdf_file.exists():
        if auto_download:
            logger.info(f"R-1 file not found for FY{fiscal_year}. Attempting download...")

            result = download_r1_file(fiscal_year, data_path)

            if result.success and result.file_path is not None:
                # Update the appropriate file path based on what was downloaded
                if result.file_type == "excel":
                    excel_file = result.file_path
                else:
                    pdf_file = result.file_path
            else:
                raise FileNotFoundError(
                    f"No R-1 data file found for FY{fiscal_year} and auto-download failed.\n"
                    f"Please download manually from:\n"
                    f"  https://comptroller.defense.gov/Budget-Materials/Budget{fiscal_year}/\n"
                    f"Save as: {data_path}/dod_r1_fy{fiscal_year}.xlsx"
                )
        else:
            raise FileNotFoundError(
                f"No R-1 data file found for FY{fiscal_year}.\n"
                f"Expected files in {data_path}:\n"
                f"  - dod_r1_fy{fiscal_year}.xlsx (preferred)\n"
                f"  - dod_r1_fy{fiscal_year}.pdf (fallback)\n"
                f"\nDownload manually from:\n"
                f"  https://comptroller.defense.gov/Budget-Materials/Budget{fiscal_year}/\n"
                f"Place the downloaded file in {data_path} with the expected filename."
            )

    # Parse the file based on what's available
    # At this point, we know at least one file exists
    if excel_file.exists():
        logger.info(f"Parsing Excel file: {excel_file}")
        accounts = parse_official_r1_excel(str(excel_file), fiscal_year)
    elif pdf_file.exists():
        logger.info(f"Parsing PDF file: {pdf_file}")
        accounts = parse_r1_pdf(str(pdf_file), fiscal_year)
    else:
        # Should never reach here, but handle defensively
        raise FileNotFoundError(f"No R-1 file found after download attempt for FY{fiscal_year}")

    # Save to both caches
    if use_memory_cache:
        MEMORY_CACHE[cache_key] = accounts
        logger.debug(f"Stored {len(accounts)} accounts in memory cache")

    if use_disk_cache:
        try:
            data_path.mkdir(parents=True, exist_ok=True)
            with open(disk_cache_file, "w") as f:
                json.dump(accounts, f, indent=2)
            logger.debug(f"Saved {len(accounts)} accounts to disk cache")
        except Exception as e:
            logger.warning(f"Failed to save disk cache: {e}")

    return accounts


def clear_cache(fiscal_year: int | None = None, data_dir: str = "data/raw") -> None:  # ← FIXED
    """
    Clear cached data.

    Args:
        fiscal_year: Clear cache for specific year, or None for all years
        data_dir: Directory containing cached files  # ← FIXED
    """
    global MEMORY_CACHE

    if fiscal_year:
        # Clear specific year
        cache_key = f"{fiscal_year}_{data_dir}"  # ← FIXED
        if cache_key in MEMORY_CACHE:
            del MEMORY_CACHE[cache_key]
            logger.info(f"Cleared memory cache for FY{fiscal_year}")

        # Clear disk cache
        data_path = Path(data_dir)  # ← FIXED
        disk_cache = data_path / f"dod_r1_fy{fiscal_year}_parsed.json"
        if disk_cache.exists():
            disk_cache.unlink()
            logger.info(f"Deleted disk cache: {disk_cache}")
    else:
        # Clear all caches
        MEMORY_CACHE.clear()
        logger.info("Cleared all memory caches")

        # Clear all disk caches
        data_path = Path(data_dir)  # ← FIXED
        for cache_file in data_path.glob("dod_r1_fy*_parsed.json"):
            cache_file.unlink()
            logger.info(f"Deleted disk cache: {cache_file}")


# Public API exports
__all__ = [
    # Main entry points
    "load_budget_accounts",
    "clear_cache",
    "validate_budget_accounts",
    # Parser functions
    "parse_official_r1_excel",
    "parse_r1_pdf",
    # Helper functions
    "standardize_organization_name",
    "infer_agency_from_pe",
    # ODNI scraper functions
    "scrape_odni_budget_table",
    "get_nip_mip_totals",
    "get_nip_mip_totals_with_cache",
    "cache_odni_data",
    "load_cached_odni_data",
    "download_r1_file",
    "download_all_r1_files",
    "R1DownloadResult",
]
