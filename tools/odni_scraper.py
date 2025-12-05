# tools/odni_scraper.py
"""
ODNI Budget Data Scraper

Scrapes and caches publicly disclosed National Intelligence Program (NIP) and
Military Intelligence Program (MIP) budget totals from the ODNI website.

Source: https://www.dni.gov/index.php/what-we-do/ic-budget

Data includes:
- NIP Requested and Appropriated amounts
- MIP Requested and Appropriated amounts
- Total Appropriated amounts
- Historical data from FY1998 to present

Usage:
    # Get current year totals
    totals = get_nip_mip_totals(2024)
    print(f"NIP: ${totals['nip']}B, MIP: ${totals['mip']}B")

    # Cache for offline use
    cache_odni_data()

    # Use cached data
    totals = get_nip_mip_totals_with_cache(2024)
"""

import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any, Literal, TypedDict

import requests
from bs4 import BeautifulSoup
from pydantic import BaseModel, Field, ValidationError

from config import logger


class ODNIBudgetDict(TypedDict):
    """Type for scraped budget record dict."""

    fiscal_year: int
    nip_requested: float | None
    nip_appropriated: float | None
    mip_requested: float | None
    mip_appropriated: float | None
    total_appropriated: float | None


class ODNIBudgetRecord(BaseModel):
    """Single fiscal year budget record from ODNI."""

    fiscal_year: int = Field(ge=1998, le=2050, description="Fiscal year")
    nip_requested: float | None = Field(None, ge=0, description="NIP requested amount (billions)")
    nip_appropriated: float | None = Field(
        None, ge=0, description="NIP appropriated amount (billions)"
    )
    mip_requested: float | None = Field(None, ge=0, description="MIP requested amount (billions)")
    mip_appropriated: float | None = Field(
        None, ge=0, description="MIP appropriated amount (billions)"
    )
    total_appropriated: float | None = Field(
        None, ge=0, description="Total IC budget appropriated (billions)"
    )


class ODNIBudgetCache(BaseModel):
    """Cached ODNI budget data with metadata."""

    last_updated: str = Field(description="ISO 8601 timestamp of last update")
    source_url: str = Field(description="Source URL")
    record_count: int = Field(ge=0, description="Number of fiscal year records")
    data: list[ODNIBudgetRecord] = Field(description="Budget records")


def scrape_odni_budget_table() -> list[ODNIBudgetDict]:
    """
    Scrape the official ODNI IC Budget table from dni.gov.

    Returns:
        List of dicts with fiscal_year, nip_requested, nip_appropriated,
        mip_requested, mip_appropriated, total_appropriated

    Raises:
        requests.RequestException: If HTTP request fails
        ValueError: If table parsing fails

    Example:
        >>> data = scrape_odni_budget_table()
        >>> print(f"Retrieved {len(data)} fiscal years")
        >>> latest = data[-1]
        >>> print(f"FY{latest['fiscal_year']}: NIP={latest['nip_appropriated']}B")
    """
    url = "https://www.dni.gov/index.php/what-we-do/ic-budget"

    try:
        logger.info(f"Scraping ODNI budget table from {url}")
        response = requests.get(url, timeout=30)
        response.raise_for_status()

        soup = BeautifulSoup(response.text, "html.parser")

        # Find the budget table
        table = soup.find("table")
        if not table:
            raise ValueError("Could not find budget table on ODNI page")

        rows = table.find_all("tr")
        data: list[ODNIBudgetDict] = []

        def parse_amount(text: str | None) -> float | None:
            """Parse budget amount from text."""
            if not text:
                return None
            # Remove $, commas, and 'B'/'billion'
            cleaned = re.sub(r"[$,B]|billion", "", text.strip(), flags=re.IGNORECASE)
            try:
                return float(cleaned)
            except ValueError:
                return None

        # Parse table rows (skip header)
        for row in rows[1:]:
            cells = row.find_all("td")
            if len(cells) < 2:
                continue

            try:
                # Extract fiscal year from first cell
                fy_text = cells[0].get_text(strip=True)
                fy_match = re.search(r"(\d{4})", fy_text)
                if not fy_match:
                    continue

                fiscal_year = int(fy_match.group(1))

                # Extract budget columns (order: FY, NIP Req, NIP Approp, MIP Req, MIP Approp, Total Approp)
                record: ODNIBudgetDict = {
                    "fiscal_year": fiscal_year,
                    "nip_requested": parse_amount(cells[1].get_text(strip=True))
                    if len(cells) > 1
                    else None,
                    "nip_appropriated": parse_amount(cells[2].get_text(strip=True))
                    if len(cells) > 2
                    else None,
                    "mip_requested": parse_amount(cells[3].get_text(strip=True))
                    if len(cells) > 3
                    else None,
                    "mip_appropriated": parse_amount(cells[4].get_text(strip=True))
                    if len(cells) > 4
                    else None,
                    "total_appropriated": parse_amount(cells[5].get_text(strip=True))
                    if len(cells) > 5
                    else None,
                }

                data.append(record)
                logger.debug(
                    f"Parsed FY{fiscal_year}: "
                    f"NIP={record['nip_appropriated']}B, "
                    f"MIP={record['mip_appropriated']}B"
                )

            except Exception as e:
                logger.warning(f"Failed to parse row: {e}")
                continue

        if not data:
            raise ValueError("No valid budget data found in table")

        logger.info(f"✓ Successfully scraped {len(data)} fiscal years of budget data")
        return data

    except requests.RequestException as e:
        logger.error(f"Failed to fetch ODNI budget page: {e}")
        raise
    except Exception as e:
        logger.error(f"Failed to scrape ODNI budget table: {e}")
        raise


def get_nip_mip_totals(
    fiscal_year: int,
    use_appropriated: bool = True,
) -> dict[str, float] | None:
    """
    Get NIP and MIP totals for a specific fiscal year.

    Args:
        fiscal_year: Fiscal year (e.g., 2024)
        use_appropriated: If True, use appropriated amounts; if False, use requested

    Returns:
        Dict with 'nip' and 'mip' totals in billions, or None if not available

    Example:
        >>> totals = get_nip_mip_totals(2024)
        >>> if totals:
        ...     print(f"NIP: ${totals['nip']}B, MIP: ${totals['mip']}B")
    """
    data = scrape_odni_budget_table()

    for record in data:
        if record["fiscal_year"] == fiscal_year:
            if use_appropriated:
                nip = record.get("nip_appropriated")
                mip = record.get("mip_appropriated")
            else:
                nip = record.get("nip_requested")
                mip = record.get("mip_requested")

            if nip is not None and mip is not None:
                logger.info(
                    f"FY{fiscal_year} totals: NIP={nip}B, MIP={mip}B "
                    f"({'appropriated' if use_appropriated else 'requested'})"
                )
                return {"nip": nip, "mip": mip}

    logger.warning(f"No NIP/MIP data found for FY{fiscal_year}")
    return None


def cache_odni_data(
    output_path: Path = Path("data/raw/odni_budget_cache.json"),
) -> None:
    """
    Download and cache ODNI budget data to local JSON file.

    This avoids repeated scraping and provides offline access.

    Args:
        output_path: Path to save cached data

    Raises:
        ValueError: If no data to cache
        IOError: If file write fails

    Example:
        >>> cache_odni_data()
        >>> print("ODNI data cached for offline use")
    """
    data = scrape_odni_budget_table()

    if not data:
        raise ValueError("No data to cache")

    output_path.parent.mkdir(parents=True, exist_ok=True)

    # Validate data with Pydantic
    try:
        validated_records = [ODNIBudgetRecord(**record) for record in data]
    except ValidationError as e:
        logger.error(f"Data validation failed: {e}")
        raise ValueError(f"Invalid budget data: {e}")

    # Create cache with metadata
    cache = ODNIBudgetCache(
        last_updated=datetime.utcnow().isoformat() + "Z",
        source_url="https://www.dni.gov/index.php/what-we-do/ic-budget",
        record_count=len(validated_records),
        data=validated_records,
    )

    with open(output_path, "w") as f:
        json.dump(cache.model_dump(), f, indent=2)

    logger.info(f"✓ Cached {len(data)} records to {output_path}")
    logger.info(f"  File size: {output_path.stat().st_size / 1024:.1f} KB")


def load_cached_odni_data(
    cache_path: Path = Path("data/raw/odni_budget_cache.json"),
) -> list[ODNIBudgetDict]:
    """
    Load cached ODNI budget data.

    Args:
        cache_path: Path to cached JSON file

    Returns:
        List of budget records, or empty list if cache doesn't exist

    Example:
        >>> data = load_cached_odni_data()
        >>> if data:
        ...     print(f"Loaded {len(data)} cached records")
    """
    if not cache_path.exists():
        logger.warning(f"Cache file not found: {cache_path}")
        return []

    try:
        with open(cache_path) as f:
            cache_data = json.load(f)

        # Validate cache structure
        try:
            cache = ODNIBudgetCache(**cache_data)
            logger.info(
                f"✓ Loaded {cache.record_count} records from cache (updated: {cache.last_updated})"
            )
            return [record.model_dump() for record in cache.data]
        except ValidationError as e:
            logger.warning(f"Cache validation failed: {e}. Returning raw data.")
            # Fallback to raw data if validation fails
            return cache_data.get("data", [])

    except Exception as e:
        logger.error(f"Failed to load cache: {e}")
        return []


def get_nip_mip_totals_with_cache(
    fiscal_year: int,
    use_appropriated: bool = True,
    cache_path: Path = Path("data/raw/odni_budget_cache.json"),
    max_cache_age_days: int = 30,
) -> dict[str, float] | None:
    """
    Get NIP/MIP totals with automatic caching.

    First tries cache, then scrapes if needed or cache is stale.

    Args:
        fiscal_year: Fiscal year
        use_appropriated: Use appropriated (True) or requested (False) amounts
        cache_path: Path to cache file
        max_cache_age_days: Maximum cache age in days before refreshing

    Returns:
        Dict with 'nip' and 'mip' totals in billions

    Example:
        >>> # First call scrapes and caches
        >>> totals = get_nip_mip_totals_with_cache(2024)
        >>> # Subsequent calls use cache (fast)
        >>> totals = get_nip_mip_totals_with_cache(2024)
    """
    # Check if cache exists and is fresh
    use_cache = False
    if cache_path.exists():
        cache_age_days = (datetime.now() - datetime.fromtimestamp(cache_path.stat().st_mtime)).days
        if cache_age_days <= max_cache_age_days:
            use_cache = True
        else:
            logger.info(f"Cache is {cache_age_days} days old, refreshing...")

    # Try cache first
    if use_cache:
        cached_data = load_cached_odni_data(cache_path)
        for record in cached_data:
            if record["fiscal_year"] == fiscal_year:
                if use_appropriated:
                    nip = record.get("nip_appropriated")
                    mip = record.get("mip_appropriated")
                else:
                    nip = record.get("nip_requested")
                    mip = record.get("mip_requested")

                if nip is not None and mip is not None:
                    logger.info(f"Using cached data for FY{fiscal_year}: NIP={nip}B, MIP={mip}B")
                    return {"nip": nip, "mip": mip}

    # Cache miss or stale - scrape and update cache
    logger.info(f"Cache miss for FY{fiscal_year}, scraping ODNI website...")
    result = get_nip_mip_totals(fiscal_year, use_appropriated)

    # Update cache
    try:
        cache_odni_data(cache_path)
    except Exception as e:
        logger.warning(f"Failed to update cache: {e}")

    return result


def get_odni_data_summary() -> dict[str, Any]:
    """
    Get summary statistics of available ODNI data.

    Returns:
        Dict with summary statistics

    Example:
        >>> summary = get_odni_data_summary()
        >>> print(f"Data available: FY{summary['min_year']}-{summary['max_year']}")
    """
    data = scrape_odni_budget_table()

    if not data:
        return {"available": False}

    def extract_floats(records: list[ODNIBudgetDict], key: str) -> list[float]:
        """Extract non-None float values from records."""
        result: list[float] = []
        for record in records:
            value = record.get(key)  # type: ignore
            if value is not None and isinstance(value, (int, float)):
                result.append(float(value))
        return result

    fiscal_years = [r["fiscal_year"] for r in data]
    nip_values = extract_floats(data, "nip_appropriated")
    mip_values = extract_floats(data, "mip_appropriated")

    # Calculate ranges with fallbacks
    nip_range = (
        {"min": min(nip_values), "max": max(nip_values)} if nip_values else {"min": 0.0, "max": 0.0}
    )
    mip_range = (
        {"min": min(mip_values), "max": max(mip_values)} if mip_values else {"min": 0.0, "max": 0.0}
    )

    return {
        "available": True,
        "record_count": len(data),
        "min_year": min(fiscal_years),
        "max_year": max(fiscal_years),
        "total_years": len(fiscal_years),
        "nip_range": nip_range,
        "mip_range": mip_range,
        "latest_year": max(fiscal_years),
        "latest_nip": data[-1].get("nip_appropriated"),
        "latest_mip": data[-1].get("mip_appropriated"),
    }


# Export public API
__all__ = [
    "scrape_odni_budget_table",
    "get_nip_mip_totals",
    "get_nip_mip_totals_with_cache",
    "cache_odni_data",
    "load_cached_odni_data",
    "get_odni_data_summary",
    "ODNIBudgetRecord",
    "ODNIBudgetCache",
]


if __name__ == "__main__":
    # Quick test
    print("Testing ODNI budget scraper...")
    data = scrape_odni_budget_table()
    print(f"✓ Retrieved {len(data)} fiscal years")
    print(f"Sample FY2024: {[d for d in data if d['fiscal_year'] == 2024]}")
