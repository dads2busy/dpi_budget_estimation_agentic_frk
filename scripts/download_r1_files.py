# scripts/download_r1_files.py

"""
Download all DoD R-1 files for configured fiscal years.

Usage:
    # Download all years in settings
    uv run python scripts/download_r1_files.py

    # Download specific years
    uv run python scripts/download_r1_files.py --years 2023 2024 2025

    # Force redownload existing files
    uv run python scripts/download_r1_files.py --force
"""

import argparse
import sys
from pathlib import Path

from config import logger, settings
from tools.dod_downloader import download_all_r1_files


def main() -> int:
    """Main entry point for download script."""
    parser = argparse.ArgumentParser(
        description="Download DoD R-1 budget files",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Download all fiscal years from settings
  uv run python scripts/download_r1_files.py

  # Download only FY2023-2025
  uv run python scripts/download_r1_files.py --years 2023 2024 2025

  # Force redownload existing files
  uv run python scripts/download_r1_files.py --force

  # Download to custom directory
  uv run python scripts/download_r1_files.py --output /path/to/dir
        """,
    )

    parser.add_argument(
        "--years",
        type=int,
        nargs="+",
        help="Fiscal years to download (default: from settings.fiscal_years)",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=settings.raw_data_dir,
        help=f"Output directory (default: {settings.raw_data_dir})",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Force redownload even if files exist",
    )
    parser.add_argument(
        "--verbose",
        "-v",
        action="store_true",
        help="Verbose output",
    )

    args = parser.parse_args()

    fiscal_years = args.years if args.years else settings.fiscal_years

    print("=" * 80)
    print("DoD R-1 FILE DOWNLOADER")
    print("=" * 80)
    print(f"Fiscal years: {fiscal_years}")
    print(f"Output directory: {args.output}")
    print(f"Force redownload: {args.force}")
    print("=" * 80)
    print()

    # Run downloads
    results = download_all_r1_files(
        fiscal_years=fiscal_years,
        output_dir=args.output,
        force_redownload=args.force,
    )

    # Check for failures
    failed = [fy for fy, r in results.items() if not r.success]

    if failed:
        logger.error(f"\n{len(failed)} download(s) failed: {failed}")
        logger.error("See instructions above for manual download.")
        return 1

    logger.info("\n✓ All downloads successful!")
    return 0


if __name__ == "__main__":
    sys.exit(main())
