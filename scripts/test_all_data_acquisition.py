# scripts/test_all_tools.py
"""
Unified Test Suite for All Data Acquisition Tools

Runs comprehensive tests for all data download and scraping tools:
1. ODNI Budget Data Scraper (NIP/MIP totals from dni.gov)
2. DoD R-1 Document Downloads & Parsing (RDTE budget line items)
3. SEC 10-K Defense Contractor Filings (optional - slow)

Run with:
    uv run python scripts/test_all_tools.py

Run with SEC tests (slow):
    uv run python scripts/test_all_tools.py --include-sec

Or with pytest:
    uv run pytest scripts/test_all_tools.py -v -s
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from config import logger


def print_banner(text: str, char: str = "=") -> None:
    """Print a formatted banner."""
    logger.info(char * 80)
    logger.info(text)
    logger.info(char * 80)


def run_test_module(module_name: str, description: str) -> tuple[bool, str]:
    """
    Run a test module and return results.

    Args:
        module_name: Name of the test module to run (without .py)
        description: Human-readable description

    Returns:
        Tuple of (success: bool, status_message: str)
    """
    print_banner(f"RUNNING: {description}")

    try:
        # Dynamically import the test module
        module = __import__(f"scripts.{module_name}", fromlist=["main"])

        if not hasattr(module, "main"):
            error_msg = f"No main() function in {module_name}"
            logger.error(f"✗ {error_msg}")
            return (False, f"ERROR: {error_msg}")

        # Run the test module's main function
        try:
            module.main()
            logger.info(f"✓ {description} completed successfully")
            return (True, "PASS")

        except SystemExit as e:
            # Test module called sys.exit()
            if e.code == 0 or e.code is None:
                logger.info(f"✓ {description} completed successfully")
                return (True, "PASS")
            else:
                logger.error(f"✗ {description} failed with exit code {e.code}")
                return (False, f"FAIL (exit code {e.code})")

    except ImportError as e:
        error_msg = f"Could not import {module_name}: {e}"
        logger.error(f"✗ {error_msg}")
        return (False, f"ERROR: Import failed")

    except Exception as e:
        error_msg = f"{description} crashed: {type(e).__name__}: {e}"
        logger.error(f"✗ {error_msg}")
        return (False, f"ERROR: {type(e).__name__}")


def main() -> None:
    """Run all data acquisition tool tests."""

    # Check for command line arguments
    include_sec = "--include-sec" in sys.argv or "--full" in sys.argv

    # Print header
    print_banner("COMPREHENSIVE DATA ACQUISITION TEST SUITE", "=")
    logger.info("")
    logger.info("This test suite validates all data download and scraping tools:")
    logger.info("")
    logger.info("  1. ODNI Budget Data Scraper")
    logger.info("     - Scrapes publicly disclosed NIP/MIP totals from dni.gov")
    logger.info("     - Tests caching and offline access")
    logger.info("     - Fast (~30 seconds)")
    logger.info("")
    logger.info("  2. DoD R-1 Document Downloads & Parsing")
    logger.info("     - Downloads R-1 RDTE budget exhibits from comptroller.defense.gov")
    logger.info("     - Tests Excel and PDF parsing")
    logger.info("     - Tests LLM-based data extraction")
    logger.info("     - Medium speed (~2-5 minutes)")
    logger.info("")

    if include_sec:
        logger.info("  3. SEC 10-K Defense Contractor Filings")
        logger.info("     - Downloads 10-K filings from SEC EDGAR")
        logger.info("     - Tests for top 3 defense contractors")
        logger.info("     - Slow (~2-3 minutes with rate limiting)")
    else:
        logger.info("  3. SEC 10-K Defense Contractor Filings [SKIPPED]")
        logger.info("     - Use --include-sec flag to enable")

    logger.info("")
    print_banner("", "=")
    logger.info("")

    # Define test modules to run
    test_modules = [
        ("test_odni_scraper", "ODNI Budget Data Scraper"),
        ("test_r1_download_and_parse", "DoD R-1 Document Downloads & Parsing"),
    ]

    # Optionally add SEC tests
    if include_sec:
        test_modules.append(("test_sec_downloader", "SEC 10-K Defense Contractor Filings"))

    # Run all tests
    results = []
    passed_count = 0
    failed_count = 0

    for i, (module_name, description) in enumerate(test_modules, 1):
        logger.info(f"[{i}/{len(test_modules)}] Starting: {description}")
        logger.info("")

        success, status = run_test_module(module_name, description)
        results.append((description, status, success))

        if success:
            passed_count += 1
        else:
            failed_count += 1

        logger.info("")

    # Print summary
    print_banner("FINAL TEST SUMMARY", "=")
    logger.info("")

    # Test results table
    logger.info("Test Results:")
    logger.info("-" * 80)

    for description, status, success in results:
        status_symbol = "✓" if success else "✗"
        status_color = status if success else f"**{status}**"

        # Truncate long descriptions for alignment
        desc_short = description[:50]
        logger.info(f"{status_symbol} {desc_short:<52} {status:>10}")

    logger.info("-" * 80)
    logger.info("")

    # Summary statistics
    total_tests = len(test_modules)
    logger.info(f"Total Test Suites: {total_tests}")
    logger.info(f"Passed:            {passed_count}")
    logger.info(f"Failed:            {failed_count}")
    logger.info(f"Success Rate:      {(passed_count / total_tests * 100):.1f}%")
    logger.info("")

    # Final verdict
    if failed_count == 0:
        print_banner("🎉 ALL DATA ACQUISITION TOOLS TESTED SUCCESSFULLY! 🎉", "=")
        logger.info("")
        logger.info("✓ All download and scraping tools are working correctly")
        logger.info("")
        logger.info("Next Steps:")
        logger.info("  1. Review downloaded files in data/raw/")
        logger.info("  2. Check cached data for quick offline access:")
        logger.info("     - data/raw/odni_budget_cache.json (ODNI data)")
        logger.info("     - data/raw/dod_r1_fy*_parsed.json (R-1 parsed data)")
        logger.info("  3. Run the full intelligence budget estimation workflow:")
        logger.info("     uv run python scripts/run_workflow.py")
        logger.info("")
        print_banner("", "=")
        sys.exit(0)
    else:
        print_banner(f"⚠️  {failed_count} TEST SUITE(S) FAILED", "=")
        logger.info("")
        logger.error(f"✗ {failed_count} out of {total_tests} test suite(s) failed")
        logger.info("")
        logger.info("Troubleshooting Steps:")
        logger.info("  1. Check network connectivity:")
        logger.info("     - Can you access dni.gov, comptroller.defense.gov, sec.gov?")
        logger.info("  2. Verify data sources are accessible:")
        logger.info("     - ODNI: https://www.dni.gov/index.php/what-we-do/ic-budget")
        logger.info("     - DoD: https://comptroller.defense.gov/Budget-Materials/")
        logger.info("  3. Check Ollama is running (for LLM-based PDF parsing):")
        logger.info("     ollama serve")
        logger.info("  4. Verify models are downloaded:")
        logger.info("     ollama pull qwen2.5-coder:32b")
        logger.info("  5. Review detailed logs in logs/ directory")
        logger.info("  6. Try running failed tests individually:")

        for description, status, success in results:
            if not success:
                module_name = [m for m, d in test_modules if d == description][0]
                logger.info(f"     uv run python scripts/{module_name}.py")

        logger.info("")
        print_banner("", "=")
        sys.exit(1)


if __name__ == "__main__":
    main()
