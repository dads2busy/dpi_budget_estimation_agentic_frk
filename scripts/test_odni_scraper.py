# scripts/test_odni_scraper.py
"""
Test script for ODNI budget data scraper.

Run with:
    python -m pytest scripts/test_odni_scraper.py -v

Or directly:
    python scripts/test_odni_scraper.py
"""

import json
import sys
from datetime import datetime
from pathlib import Path

# Add parent directory to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent))

from config import logger
from tools.odni_scraper import (
    ODNIBudgetDict,  # ADD: Import the new type
    cache_odni_data,
    get_nip_mip_totals,
    get_nip_mip_totals_with_cache,
    get_odni_data_summary,  # ADD: Import new function
    load_cached_odni_data,
    scrape_odni_budget_table,
)


def test_scrape_odni_budget_table() -> None:
    """Test scraping the ODNI budget table from the live website."""
    logger.info("=" * 80)
    logger.info("TEST 1: Scrape ODNI Budget Table")
    logger.info("=" * 80)

    data = scrape_odni_budget_table()

    assert isinstance(data, list), "Expected list of records"
    assert len(data) > 0, "Expected at least one fiscal year"

    logger.info(f"✓ Successfully scraped {len(data)} fiscal years")

    if data:
        first_record = data[0]
        logger.info(f"Sample record: FY{first_record.get('fiscal_year')}")
        for key, value in first_record.items():
            logger.info(f"  {key}: {value}")

        # Check required fields
        required_fields = {
            "fiscal_year",
            "nip_requested",
            "nip_appropriated",
            "mip_requested",
            "mip_appropriated",
            "total_appropriated",
        }
        assert required_fields.issubset(first_record.keys()), (
            f"Missing fields: {required_fields - first_record.keys()}"
        )

        # Verify fiscal_year is int (not float | None)
        assert isinstance(first_record["fiscal_year"], int), "fiscal_year should be int"

        logger.info("✓ All records have required fields")


def test_get_nip_mip_totals() -> None:
    """Test retrieving NIP/MIP totals for specific fiscal years."""
    logger.info("=" * 80)
    logger.info("TEST 2: Get NIP/MIP Totals for Specific Years")
    logger.info("=" * 80)

    test_years = [2024, 2023, 2022, 2021, 2020]

    for fiscal_year in test_years:
        result = get_nip_mip_totals(fiscal_year, use_appropriated=True)

        if result:
            logger.info(f"FY{fiscal_year}: NIP={result['nip']}B, MIP={result['mip']}B")

            assert isinstance(result, dict), "Expected dict result"
            assert "nip" in result, "Missing 'nip' key"
            assert "mip" in result, "Missing 'mip' key"
            assert isinstance(result["nip"], float), "NIP should be float"
            assert isinstance(result["mip"], float), "MIP should be float"
            assert result["nip"] > 0, "NIP should be positive"
            assert result["mip"] > 0, "MIP should be positive"
        else:
            logger.warning(f"FY{fiscal_year}: No data available")

    logger.info("✓ Successfully retrieved NIP/MIP totals")


def test_cache_odni_data() -> None:
    """Test caching ODNI data to disk."""
    logger.info("=" * 80)
    logger.info("TEST 3: Cache ODNI Data to Disk")
    logger.info("=" * 80)

    cache_path = Path("data/raw/odni_budget_cache_test.json")
    cache_path.parent.mkdir(parents=True, exist_ok=True)

    try:
        # Create custom cache path for testing
        data = scrape_odni_budget_table()

        if data:
            cache = {
                "last_updated": datetime.utcnow().isoformat() + "Z",
                "source_url": "https://www.dni.gov/index.php/what-we-do/ic-budget",
                "data": data,
            }

            with open(cache_path, "w") as f:
                json.dump(cache, f, indent=2)

            logger.info(f"✓ Created test cache with {len(data)} records")

            # Verify file
            assert cache_path.exists(), f"Cache file not created: {cache_path}"

            filesize_mb = cache_path.stat().st_size / (1024 * 1024)
            logger.info(f"  Cache file size: {filesize_mb:.2f} MB")

            # Verify content
            with open(cache_path) as f:
                loaded_cache = json.load(f)

            assert "last_updated" in loaded_cache, "Missing 'last_updated'"
            assert len(loaded_cache["data"]) == len(data), "Data count mismatch"

            logger.info(f"✓ Cache file verified: {len(loaded_cache['data'])} records intact")

    finally:
        # Clean up test cache
        if cache_path.exists():
            cache_path.unlink()
            logger.info(f"✓ Cleaned up test cache: {cache_path}")


def test_load_cached_odni_data() -> None:
    """Test loading cached ODNI data."""
    logger.info("=" * 80)
    logger.info("TEST 4: Load Cached ODNI Data")
    logger.info("=" * 80)

    cache_path = Path("data/raw/odni_budget_cache_test.json")
    cache_path.parent.mkdir(parents=True, exist_ok=True)

    try:
        # First cache the data
        data = scrape_odni_budget_table()

        if data:
            cache = {
                "last_updated": datetime.utcnow().isoformat() + "Z",
                "source_url": "https://www.dni.gov/index.php/what-we-do/ic-budget",
                "data": data,
            }

            with open(cache_path, "w") as f:
                json.dump(cache, f, indent=2)

            logger.info(f"Created test cache with {len(data)} records")

            # Load from cache
            loaded_data = load_cached_odni_data(cache_path)

            assert isinstance(loaded_data, list), "Expected list"
            assert len(loaded_data) == len(data), "Data count mismatch"

            logger.info(f"✓ Successfully loaded {len(loaded_data)} records from cache")

    finally:
        if cache_path.exists():
            cache_path.unlink()


def test_get_nip_mip_totals_with_cache() -> None:
    """Test the integrated caching function."""
    logger.info("=" * 80)
    logger.info("TEST 5: Integrated Cache + Scraping")
    logger.info("=" * 80)

    cache_path = Path("data/raw/odni_budget_cache_test.json")
    cache_path.parent.mkdir(parents=True, exist_ok=True)

    try:
        # First call: scrape & cache
        logger.info("First call: scrape & cache...")
        result1 = get_nip_mip_totals_with_cache(2024, cache_path=cache_path)

        if result1:
            logger.info(f"  Result 1: NIP={result1['nip']}B, MIP={result1['mip']}B")

            # Verify cache was created
            assert cache_path.exists(), "Cache file should be created"
            logger.info(f"✓ Cache file created: {cache_path}")

            # Second call: use cache
            logger.info("Second call: from cache...")
            result2 = get_nip_mip_totals_with_cache(2024, cache_path=cache_path)

            if result2:
                logger.info(
                    f"  Result 2 (from cache): NIP={result2['nip']}B, MIP={result2['mip']}B"
                )
                assert result1 == result2, "Results should match"
                logger.info("✓ Results are consistent")
        else:
            logger.warning("No data available for FY2024")

    finally:
        if cache_path.exists():
            cache_path.unlink()
            logger.info(f"✓ Cleaned up test cache")


def test_all_fiscal_years() -> None:
    """Test that we can retrieve data for multiple fiscal years."""
    logger.info("=" * 80)
    logger.info("TEST 6: All Fiscal Years Data Summary")
    logger.info("=" * 80)

    data = scrape_odni_budget_table()

    if data:
        logger.info(f"Total fiscal years: {len(data)}")
        logger.info("")
        logger.info("Year Summary:")
        logger.info(
            f"{'FY':<6} {'NIP Req':<12} {'NIP Appr':<12} {'MIP Req':<12} {'MIP Appr':<12} {'Total':<12}"
        )
        logger.info("-" * 70)

        for record in sorted(data, key=lambda r: r["fiscal_year"]):
            fy = record["fiscal_year"]
            nip_req = record.get("nip_requested") or 0
            nip_appr = record.get("nip_appropriated") or 0
            mip_req = record.get("mip_requested") or 0
            mip_appr = record.get("mip_appropriated") or 0
            total = record.get("total_appropriated") or 0

            logger.info(
                f"{fy:<6} {nip_req:>10.1f}B {nip_appr:>10.1f}B "
                f"{mip_req:>10.1f}B {mip_appr:>10.1f}B {total:>10.1f}B"
            )

        logger.info("✓ All fiscal years retrieved successfully")


def test_get_odni_data_summary() -> None:
    """Test the data summary function."""
    logger.info("=" * 80)
    logger.info("TEST 7: ODNI Data Summary")
    logger.info("=" * 80)

    summary = get_odni_data_summary()

    if summary.get("available"):
        logger.info("✓ ODNI data available")
        logger.info(f"  Records: {summary['record_count']}")
        logger.info(f"  Years: FY{summary['min_year']}-{summary['max_year']}")
        logger.info(f"  Total years: {summary['total_years']}")
        logger.info(
            f"  NIP range: ${summary['nip_range']['min']:.1f}B - ${summary['nip_range']['max']:.1f}B"
        )
        logger.info(
            f"  MIP range: ${summary['mip_range']['min']:.1f}B - ${summary['mip_range']['max']:.1f}B"
        )
        logger.info(
            f"  Latest: FY{summary['latest_year']} - NIP=${summary['latest_nip']}B, MIP=${summary['latest_mip']}B"
        )

        # Assertions
        assert summary["record_count"] > 0, "Should have records"
        assert summary["max_year"] >= summary["min_year"], "Year range should be valid"
        assert summary["nip_range"]["max"] >= summary["nip_range"]["min"], (
            "NIP range should be valid"
        )
        assert summary["mip_range"]["max"] >= summary["mip_range"]["min"], (
            "MIP range should be valid"
        )

        logger.info("✓ Summary data validated")
    else:
        logger.error("✗ ODNI data not available")


def main() -> None:
    """Run all tests."""
    logger.info("=" * 80)
    logger.info("ODNI Budget Data Scraper - Test Suite")
    logger.info("=" * 80)

    tests = [
        ("Scrape ODNI Table", test_scrape_odni_budget_table),
        ("Get NIP/MIP Totals", test_get_nip_mip_totals),
        ("Cache Data", test_cache_odni_data),
        ("Load Cache", test_load_cached_odni_data),
        ("Integrated Cache", test_get_nip_mip_totals_with_cache),
        ("All Fiscal Years", test_all_fiscal_years),
        ("Data Summary", test_get_odni_data_summary),  # NEW TEST
    ]

    passed = 0
    failed = 0

    for test_name, test_func in tests:
        try:
            test_func()
            passed += 1
        except AssertionError as e:
            failed += 1
            logger.error(f"✗ TEST FAILED: {test_name}")
            logger.error(f"  Error: {e}")
        except Exception as e:
            failed += 1
            logger.error(f"✗ TEST ERROR: {test_name}")
            logger.error(f"  Exception: {type(e).__name__}: {e}")

    # Summary
    logger.info("=" * 80)
    logger.info("TEST SUMMARY")
    logger.info("=" * 80)
    logger.info(f"Passed: {passed}")
    logger.info(f"Failed: {failed}")
    logger.info(f"Total:  {passed + failed}")

    if failed == 0:
        logger.info("✓ All tests passed!")
    else:
        logger.error(f"✗ {failed} tests failed")
        sys.exit(1)


if __name__ == "__main__":
    main()
