# scripts/test_sec_downloader.py
"""
Test script for SEC 10-K downloader for defense contractors.

Run with: uv run scripts/test_sec_downloader.py
Or:      uv run pytest scripts/test_sec_downloader.py -v -s
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from config import logger
from tools.sec_downloader import (
    TOP_DEFENSE_CONTRACTORS,
    cache_download_results,
    download_defense_contractor_filings,
    print_download_summary,
)


def test_contractor_list() -> None:
    """Test that we have a list of contractors."""
    logger.info("=" * 80)
    logger.info("TEST 1: Defense Contractor List")
    logger.info("=" * 80)

    assert len(TOP_DEFENSE_CONTRACTORS) > 0, "No contractors in list"
    logger.info(f"✓ {len(TOP_DEFENSE_CONTRACTORS)} contractors in database")

    logger.info("\nTop 10 Contractors:")
    for i, contractor in enumerate(TOP_DEFENSE_CONTRACTORS[:10], 1):
        logger.info(
            f"{i:2d}. {contractor.ticker:6s} - {contractor.company_name:30s} "
            f"(Market Cap: ${contractor.market_cap_billions}B)"
        )


def test_download_sample() -> None:
    """Test downloading sample 10-K filings."""
    logger.info("\n" + "=" * 80)
    logger.info("TEST 2: Download Sample 10-K Filings")
    logger.info("=" * 80)

    logger.info("Downloading 10-K filings for top 3 contractors...")
    logger.info("(This may take 1-2 minutes - SEC limits 10 requests/second)")

    results = download_defense_contractor_filings(
        output_dir=Path("data/raw/sec_filings"),
        fiscal_years=[2024, 2023],
        max_companies=3,
        company_name="Intelligence Budget Research",
        email_address="research@example.com",
    )

    # Cache results
    cache_download_results(results)

    # Print summary
    print_download_summary(results)

    # Verify results
    successful = sum(1 for r in results.values() if r.get("status") == "success")
    total_filings = sum(r.get("filings_downloaded", 0) for r in results.values())

    logger.info(f"\n✓ Downloaded {total_filings} total filings from {successful} contractors")


def test_download_full() -> None:
    """Download for all 46 contractors (full run - slow)."""
    logger.info("\n" + "=" * 80)
    logger.info("TEST 3: Full Download (All 46 Contractors)")
    logger.info("=" * 80)

    logger.info("WARNING: This will take 15-30 minutes to complete!")
    logger.info("(SEC fair access policy: ~2 second delay between companies)")

    results = download_defense_contractor_filings(
        output_dir=Path("data/raw/sec_filings"),
        fiscal_years=[2024, 2023, 2022],
        max_companies=None,  # All contractors
        company_name="Intelligence Budget Research",
        email_address="research@example.com",
    )

    # Cache results
    cache_download_results(results)

    # Print summary
    print_download_summary(results)


def main() -> None:
    """Run all tests."""
    logger.info("\n" + "=" * 80)
    logger.info("SEC 10-K Downloader - Test Suite")
    logger.info("=" * 80)

    import sys

    # Allow command line argument to select which test to run
    test_choice = sys.argv[1] if len(sys.argv) > 1 else "quick"

    if test_choice == "quick":
        tests = [
            ("Contractor List", test_contractor_list),
            ("Download Sample (3 companies)", test_download_sample),
        ]
    elif test_choice == "full":
        tests = [
            ("Contractor List", test_contractor_list),
            ("Full Download (All 46)", test_download_full),
        ]
    else:
        logger.error(f"Unknown test choice: {test_choice}")
        logger.info("Usage: uv run scripts/test_sec_downloader.py [quick|full]")
        return

    passed = 0
    failed = 0

    for test_name, test_func in tests:
        try:
            test_func()
            passed += 1
        except AssertionError as e:
            failed += 1
            logger.error(f"\n✗ TEST FAILED: {test_name}")
            logger.error(f"  Assertion: {e}")
        except Exception as e:
            failed += 1
            logger.error(f"\n✗ TEST ERROR: {test_name}")
            logger.error(f"  Exception: {type(e).__name__}: {e}")

    # Summary
    logger.info("\n" + "=" * 80)
    logger.info("TEST SUMMARY")
    logger.info("=" * 80)
    logger.info(f"Passed: {passed}")
    logger.info(f"Failed: {failed}")
    logger.info(f"Total:  {passed + failed}")

    if failed > 0:
        sys.exit(1)


if __name__ == "__main__":
    main()
