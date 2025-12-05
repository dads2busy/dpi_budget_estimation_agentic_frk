# scripts/test_r1_download_and_parse.py
"""
Test script for DoD R-1 document parsing and loading functionality.

Tests:
1. Check for existing R-1 files
2. Parse Excel files
3. Parse PDF files (if available)
4. End-to-end load with caching
5. Multi-year caching

Note: This test suite does NOT download files. R-1 files must be manually
      downloaded and placed in data/raw/ before running tests.

Run with:
    uv run python scripts/test_r1_download_and_parse.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

import pandas as pd

from config import logger, settings

# Import from tools package - all these are properly exported
from tools import (
    load_budget_accounts,
    parse_official_r1_excel,
    parse_r1_pdf,
    validate_budget_accounts,
)


def test_check_for_files() -> tuple[bool, list[tuple[int, str, Path]]]:
    """Test 1: Check for existing R-1 data files."""
    print("=" * 80)
    print("TEST 1: Check for R-1 Data Files")
    print("=" * 80)
    print(f"Checking directory: {settings.raw_data_dir}")

    data_path = Path(settings.raw_data_dir)
    found_files = []

    # Check for common fiscal years
    test_years = [2023, 2024, 2025]

    for fy in test_years:
        excel_file = data_path / f"dod_r1_fy{fy}.xlsx"
        pdf_file = data_path / f"dod_r1_fy{fy}.pdf"

        if excel_file.exists():
            size_mb = excel_file.stat().st_size / (1024 * 1024)
            print(f"✓ Found FY{fy} Excel: {excel_file.name} ({size_mb:.2f} MB)")
            found_files.append((fy, "excel", excel_file))
        elif pdf_file.exists():
            size_mb = pdf_file.stat().st_size / (1024 * 1024)
            print(f"✓ Found FY{fy} PDF: {pdf_file.name} ({size_mb:.2f} MB)")
            found_files.append((fy, "pdf", pdf_file))
        else:
            print(f"  No file found for FY{fy}")

    if not found_files:
        print("\n✗ No R-1 files found!")
        print("\nTo run these tests, manually download R-1 files:")
        print("  1. Visit: https://comptroller.defense.gov/Budget-Materials/")
        print("  2. Navigate to a fiscal year (e.g., Budget2024)")
        print("  3. Download the R-1 exhibit (Excel or PDF)")
        print(f"  4. Save as: {data_path}/dod_r1_fy<year>.xlsx")
        print("\nExample filenames:")
        print("  - dod_r1_fy2024.xlsx")
        print("  - dod_r1_fy2023.pdf")
        return False, []

    print(f"\n✓ Found {len(found_files)} R-1 file(s)")
    return True, found_files


def test_parse_excel(filepath: Path, fiscal_year: int) -> tuple[bool, list | None]:
    """Test 2: Parse Excel file."""
    print("=" * 80)
    print("TEST 2: Parse Excel File")
    print("=" * 80)
    print(f"Parsing: {filepath}")

    try:
        accounts = parse_official_r1_excel(str(filepath), fiscal_year)
        print(f"✓ SUCCESS: Parsed {len(accounts)} accounts")

        if accounts:
            # Show sample account
            print("\nSample account:")
            sample = accounts[0]
            for key, value in sample.items():
                print(f"  {key}: {value}")

            # Show statistics
            df = pd.DataFrame(accounts)
            print(f"\nStatistics:")
            print(f"  Total accounts: {len(accounts)}")
            print(f"  Total funding: {df['budget_authority'].sum():.1f}B")
            print(f"  Organizations: {df['agency_code'].nunique()}")
            print(f"  Budget Activities: {df['budget_activity_code'].nunique()}")

            # Show organization breakdown
            print(f"\nTop 5 organizations by funding:")
            org_totals = (
                df.groupby("agency_code")["budget_authority"].sum().sort_values(ascending=False)
            )
            for org, total in org_totals.head(5).items():
                print(f"  {org}: {total:.1f}B")

            # Check for BA 6.x classified programs
            ba6_accounts = df[df["budget_activity_code"].str.startswith("6", na=False)]
            if len(ba6_accounts) > 0:
                print(f"\nClassified programs (BA 6.x): {len(ba6_accounts)} accounts")
                print(f"  Classified funding: {ba6_accounts['budget_authority'].sum():.1f}B")

        return True, accounts

    except Exception as e:
        print(f"✗ FAILED: {e}")
        import traceback

        traceback.print_exc()
        return False, None


def test_parse_pdf(filepath: Path, fiscal_year: int) -> tuple[bool, list | None]:
    """Test 3: Parse PDF file."""
    print("=" * 80)
    print("TEST 3: Parse PDF File")
    print("=" * 80)
    print(f"Parsing: {filepath}")
    print("\nNote: PDF parsing may require additional dependencies (Docling, pdfplumber)")
    print("      and may take several minutes on first parse.")

    try:
        accounts = parse_r1_pdf(str(filepath), fiscal_year)
        print(f"✓ SUCCESS: Parsed {len(accounts)} accounts")

        if accounts:
            # Show sample account
            print("\nSample account:")
            sample = accounts[0]
            for key, value in sample.items():
                print(f"  {key}: {value}")

            # Show statistics
            df = pd.DataFrame(accounts)
            print(f"\nStatistics:")
            print(f"  Total accounts: {len(accounts)}")
            print(f"  Total funding: {df['budget_authority'].sum():.1f}B")
            print(f"  Organizations: {df['agency_code'].nunique()}")

            # Check for BA 6.x classified programs
            ba6_accounts = df[df["budget_activity_code"].str.startswith("6", na=False)]
            if len(ba6_accounts) > 0:
                print(f"\nClassified programs (BA 6.x): {len(ba6_accounts)} accounts")
                print(f"  Classified funding: {ba6_accounts['budget_authority'].sum():.1f}B")

        return True, accounts

    except NotImplementedError as e:
        print(f"⚠ PDF parsing not implemented")
        print(f"  Error: {e}")
        print("\nTo enable PDF parsing:")
        print("  uv pip install docling")
        return False, None

    except Exception as e:
        print(f"✗ FAILED: {e}")
        import traceback

        traceback.print_exc()
        return False, None


def test_load_budget_accounts(fiscal_year: int) -> tuple[bool, list | None]:
    """Test 4: End-to-end load (parse + cache)."""
    print("=" * 80)
    print("TEST 4: End-to-End Load (Parse + Cache)")
    print("=" * 80)
    print(f"Loading FY{fiscal_year} budget accounts...")
    print("This will use disk cache if available, or parse if not cached.")

    try:
        accounts = load_budget_accounts(fiscal_year=fiscal_year, data_dir=str(settings.raw_data_dir))

        print(f"✓ SUCCESS: Loaded {len(accounts)} accounts")

        if accounts:
            # Validate data
            validation = validate_budget_accounts(accounts)

            print(f"\nValidation Results:")
            print(f"  Total accounts: {validation['total_accounts']}")
            print(f"  Valid accounts: {validation['valid_accounts']}")
            print(f"  Total RDT&E Funding: {validation.get('total_funding_billions', 0):.1f}B")
            print(f"  Organizations: {validation.get('organizations', 0)}")
            print(f"  Fiscal years: {validation.get('fiscal_years', [])}")

            if validation.get("classified_programs"):
                print(f"\nClassified programs (BA 6.x):")
                print(f"  Count: {validation['classified_programs']}")
                print(f"  Funding: {validation.get('classified_funding_billions', 0):.1f}B")

            if validation["issues"]:
                print(f"\nIssues found: {len(validation['issues'])}")
                for issue in validation["issues"][:5]:
                    print(f"  - {issue}")

        return True, accounts

    except FileNotFoundError as e:
        print(f"✗ File not found: {e}")
        return False, None

    except Exception as e:
        print(f"✗ FAILED: {e}")
        import traceback

        traceback.print_exc()
        return False, None


def test_multiple_years(available_years: list[int]) -> dict:
    """Test 5: Load multiple fiscal years with caching."""
    print("=" * 80)
    print("TEST 5: Multiple Fiscal Years + Caching Test")
    print("=" * 80)

    results = {}

    for fy in available_years:
        print(f"\nFY{fy}...")
        try:
            # This will use cache if available
            accounts = load_budget_accounts(fy, str(settings.raw_data_dir))
            results[fy] = {
                "success": True,
                "count": len(accounts),
                "total_funding": sum(acc["budget_authority"] for acc in accounts),
            }
            print(f"  ✓ {len(accounts)} accounts, ${results[fy]['total_funding']:.1f}B")
        except Exception as e:
            results[fy] = {"success": False, "error": str(e)}
            print(f"  ✗ Failed: {e}")

    # Summary
    print("\n" + "-" * 80)
    print("Summary:")
    successful = sum(1 for r in results.values() if r["success"])
    print(f"  Successful: {successful}/{len(available_years)} years")

    if successful > 0:
        total_accounts = sum(r["count"] for r in results.values() if r["success"])
        total_funding = sum(r["total_funding"] for r in results.values() if r["success"])
        print(f"  Total Accounts: {total_accounts}")
        print(f"  Total Funding: ${total_funding:.1f}B")

    return results


def main() -> None:
    """Run all tests."""
    print("=" * 80)
    print("R-1 DOCUMENT PARSING & LOADING TEST SUITE")
    print("=" * 80)
    print(f"Project: {settings.project_name}")
    print(f"Data Directory: {settings.raw_data_dir}")
    print(f"Log Level: {settings.log_level}")
    print()

    # Test 1: Check for files
    has_files, found_files = test_check_for_files()
    if not has_files:
        print("\n" + "=" * 80)
        print("TEST SUITE ABORTED - No R-1 files found")
        print("=" * 80)
        return

    print()

    # Test 2 & 3: Parse each found file
    for fiscal_year, filetype, filepath in found_files:
        if filetype == "excel":
            test_parse_excel(filepath, fiscal_year)
        elif filetype == "pdf":
            test_parse_pdf(filepath, fiscal_year)
        print()

    # Test 4: End-to-end with caching (use first available year)
    if found_files:
        first_year = found_files[0][0]
        test_load_budget_accounts(first_year)
        print()

    # Test 5: Multiple years (tests cache reuse)
    available_years = [fy for fy, _, _ in found_files]
    if len(available_years) > 1:
        test_multiple_years(available_years)
        print()

    print("=" * 80)
    print("TEST SUITE COMPLETE")
    print("=" * 80)
    print("\nNext steps:")
    print("  1. Review test results above")
    print("  2. Check cached parsed files: *_parsed.json in", settings.raw_data_dir)
    print("  3. If all tests pass, run full workflow:")
    print("     uv run python scripts/run_workflow.py")
    print("\nNote: Cached parsed data will be reused on subsequent runs")
    print("      for faster loading (disk cache survives restarts)")


if __name__ == "__main__":
    main()
