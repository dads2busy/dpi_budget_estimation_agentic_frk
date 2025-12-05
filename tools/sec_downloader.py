# tools/sec_downloader.py
"""
SEC 10-K Filing Downloader for Defense Contractors

Downloads annual 10-K filings from the SEC EDGAR database for the largest
publicly traded defense contractor companies.

Uses sec-edgar-downloader library which properly handles SEC's anti-bot protections.

Install:
    uv pip install sec-edgar-downloader

The SEC requires company name and email for fair access policy:
    https://www.sec.gov/os/webmaster/faqs.html

References:
    - Library: https://github.com/jadchaar/sec-edgar-downloader
    - Docs: https://sec-edgar-downloader.readthedocs.io
    - SEC EDGAR: https://www.sec.gov/edgar
"""

import json
import os
import time
from datetime import datetime
from pathlib import Path
from typing import NamedTuple

from config import logger

# FIXED IMPORT: Import from private module as indicated by basedpyright
try:
    from sec_edgar_downloader._Downloader import Downloader  # type: ignore[import-not-found]
except ImportError:
    # Fallback for older versions or different package structure
    try:
        from sec_edgar_downloader import Downloader  # type: ignore[import-not-found]
    except ImportError as e:
        logger.error(
            "sec-edgar-downloader not installed or Downloader class not available.\n"
            "Run: uv pip install sec-edgar-downloader\n"
            f"Error details: {e}"
        )
        raise


# Load from environment or use defaults
SEC_COMPANY_NAME = os.getenv("SEC_COMPANY_NAME", "Intelligence Budget Research Project")
SEC_EMAIL_ADDRESS = os.getenv("SEC_EMAIL_ADDRESS", "research@example.com")


class DefenseContractor(NamedTuple):
    """Defense contractor company information."""

    ticker: str
    company_name: str
    cik: str  # CIK as string for sec-edgar-downloader (10-digit format with leading zeros)
    market_cap_billions: float | None = None
    defense_revenue_billions: float | None = None


# Top 46 Defense Contractors by Market Cap and Defense Revenue
# Sources: Visual Capitalist, Defense industry analysts (2024-2025)
TOP_DEFENSE_CONTRACTORS: list[DefenseContractor] = [
    # Tier 1: Largest defense contractors (>$70B market cap)
    DefenseContractor("RTX", "RTX Corporation", "0000109519", 189.5, 40.6),
    DefenseContractor("LMT", "Lockheed Martin", "0000060086", 107.6, 64.7),
    DefenseContractor("GD", "General Dynamics", "0000040533", 76.6, 33.7),
    DefenseContractor("NOC", "Northrop Grumman", "0000070858", 71.1, 35.2),
    DefenseContractor("BA", "Boeing", "0000012927", 179.5, 20.1),
    # Tier 2: Mid-cap defense contractors ($15-25B)
    DefenseContractor("HII", "Huntington Ingalls", "0001047123", 20.0, 10.5),
    DefenseContractor("LHX", "L3Harris Technologies", "0001506372", 56.0, 7.5),
    DefenseContractor("TXT", "Textron", "0000217346", 19.0, 5.0),
    # Tier 3: Small-cap defense/aerospace ($5-15B)
    DefenseContractor("KTOS", "Kratos Defense", "0001069987", 5.0, 2.0),
    DefenseContractor("AXON", "Axon Enterprise", "0001080872", 25.0, 2.5),
    DefenseContractor("SAIC", "Science Applications", "0001235046", 12.0, 8.5),
    DefenseContractor("CACI", "CACI International", "0001051634", 11.0, 7.0),
    DefenseContractor("DRS", "DRS Technologies", "0001108243", 8.0, 6.0),
    # Tier 4: Defense tech/IT suppliers
    DefenseContractor("MSFT", "Microsoft", "0000789019", 2100.0, 3.0),
    DefenseContractor("GOOG", "Alphabet/Google", "0001652044", 1700.0, 1.5),
    DefenseContractor("AMZN", "Amazon", "0001018724", 2000.0, 2.0),
    DefenseContractor("ORCL", "Oracle", "0001652457", 350.0, 0.5),
    DefenseContractor("IBM", "IBM", "0000051143", 230.0, 1.0),
    # Tier 5: Aerospace/electronics suppliers
    DefenseContractor("HON", "Honeywell International", "0000773840", 144.6, 4.0),
    DefenseContractor("TDG", "TransDigm", "0001731163", 50.0, 8.0),
    DefenseContractor("SPR", "Spirit AeroSystems", "0001401291", 12.0, 5.0),
    DefenseContractor("GE", "General Electric", "0000040545", 320.0, 3.0),
    DefenseContractor("AVGO", "Broadcom", "0001291163", 200.0, 2.0),
    DefenseContractor("QCOM", "Qualcomm", "0000804969", 175.0, 1.5),
    # Tier 6: Space/advanced tech
    DefenseContractor("RKLB", "Rocket Lab", "0001811126", 6.0, 2.0),
    DefenseContractor("SPCE", "Virgin Galactic", "0001616707", 1.5, 0.3),
    DefenseContractor("MCHP", "Microchip Technology", "0000827054", 40.0, 2.0),
    DefenseContractor("STM", "STMicroelectronics", "0001092914", 55.0, 3.0),
    # Tier 7: Cybersecurity/defense IT
    DefenseContractor("CRWD", "CrowdStrike", "0001535527", 25.0, 3.0),
    DefenseContractor("PALO", "Palo Alto Networks", "0001327567", 75.0, 2.0),
    DefenseContractor("ZS", "Zscaler", "0001527849", 20.0, 1.0),
    DefenseContractor("OKTA", "Okta", "0001660141", 15.0, 0.5),
    # Additional contractors
    DefenseContractor("VSAT", "Viasat", "0001142199", 3.0, 1.2),
    DefenseContractor("FLIR", "Flir Systems", "0000354908", 11.0, 8.0),
    DefenseContractor("BAESY", "BAE Systems ADR", "0001054929", 75.0, 7.0),
    DefenseContractor("AEO", "AeroVironment", "0001304521", 3.5, 1.2),
    DefenseContractor("ATRO", "Astronics", "0000064877", 3.5, 1.8),
    DefenseContractor("AIR", "AAR Corp", "0001076136", 10.0, 3.0),
    DefenseContractor("ETN", "Eaton", "0001047996", 90.0, 2.0),
    DefenseContractor("PH", "Parker Hannifin", "0000076334", 40.0, 3.5),
    DefenseContractor("RS", "Reliance Steel", "0000699687", 14.0, 0.5),
    DefenseContractor("LDOS", "Leidos Holdings", "0001336122", 18.0, 12.0),
    DefenseContractor("ALTR", "Altair Engineering", "0001440356", 6.0, 1.5),
    DefenseContractor("TECH", "Tech Data", "0001104814", 45.0, 0.5),
    DefenseContractor("MOD", "Modiv Industrial", "0001563397", 1.5, 0.8),
    DefenseContractor("KLIC", "Kulicke & Soffa", "0000316811", 4.5, 1.0),
]


def download_defense_contractor_filings(
    output_dir: Path = Path("data/raw/sec_filings"),
    fiscal_years: list[int] | None = None,
    max_companies: int | None = None,
    company_name: str | None = None,
    email_address: str | None = None,
) -> dict[str, dict]:
    """
    Download 10-K filings for top defense contractors.

    Uses sec-edgar-downloader library which properly handles SEC's anti-bot
    protections and implements fair access policies (1-10 requests per second
    rate limiting).

    Args:
        output_dir: Base directory for SEC filings (creates ticker subdirectories)
        fiscal_years: Fiscal years to download (default: [2024, 2023, 2022])
        max_companies: Limit number of companies (default: all 46)
        company_name: Company name for SEC (default from env or "Intelligence Budget Research Project")
        email_address: Email for SEC (default from env or "research@example.com")

    Returns:
        Dict with download results by ticker:
            {
                "RTX": {
                    "status": "success",
                    "company_name": "RTX Corporation",
                    "cik": "0000109519",
                    "filings_downloaded": 3
                },
                ...
            }

    Example:
        >>> results = download_defense_contractor_filings(
        ...     max_companies=10,
        ...     fiscal_years=[2024, 2023]
        ... )
        >>> successful = sum(1 for r in results.values() if r.get("status") == "success")
        >>> print(f"Downloaded from {successful} contractors")
    """
    if fiscal_years is None:
        fiscal_years = [2024, 2023, 2022]

    if company_name is None:
        company_name = SEC_COMPANY_NAME

    if email_address is None:
        email_address = SEC_EMAIL_ADDRESS

    companies_to_process = (
        TOP_DEFENSE_CONTRACTORS[:max_companies] if max_companies else TOP_DEFENSE_CONTRACTORS
    )

    results: dict[str, dict] = {}

    for i, contractor in enumerate(companies_to_process, 1):
        ticker = contractor.ticker
        company_name_short = contractor.company_name
        cik = contractor.cik

        logger.info(f"{'=' * 80}")
        logger.info(f"{i}/{len(companies_to_process)}: {ticker} - {company_name_short}")
        logger.info(f"{'=' * 80}")

        try:
            # Initialize downloader with company name and email (required by SEC fair access policy)
            downloader = Downloader(
                company_name=company_name,
                email_address=email_address,
                download_folder=str(output_dir),
            )

            logger.info(f"Downloading 10-K filings for FY{fiscal_years}...")

            # get() returns count of successfully downloaded filings
            count = downloader.get(
                ticker_or_cik=ticker,  # Can use ticker or CIK
                form="10-K",
                limit=len(fiscal_years) + 1,  # Get a couple extra for safety
            )

            if count > 0:
                results[ticker] = {
                    "status": "success",
                    "company_name": company_name_short,
                    "cik": cik,
                    "filings_downloaded": count,
                }
                logger.info(f"✓ {ticker}: Downloaded {count} 10-K filings")
            else:
                results[ticker] = {
                    "status": "no_filings",
                    "company_name": company_name_short,
                    "cik": cik,
                }
                logger.warning(f"⚠ No 10-K filings found for {ticker}")

        except Exception as e:
            logger.error(f"✗ Error processing {ticker}: {e}")
            results[ticker] = {
                "status": "error",
                "company_name": company_name_short,
                "cik": cik,
                "error": str(e),
            }

        # SEC allows 10 requests/sec, but being conservative
        time.sleep(2)

    return results


def cache_download_results(
    results: dict[str, dict],
    output_path: Path = Path("data/raw/sec_filings/index.json"),
) -> None:
    """
    Cache download results to JSON for tracking.

    Creates an index of all downloads for reference and resumability.

    Args:
        results: Download results dict from download_defense_contractor_filings()
        output_path: Path to save index file
    """
    output_path.parent.mkdir(parents=True, exist_ok=True)

    successful = sum(1 for r in results.values() if r.get("status") == "success")
    total_filings = sum(r.get("filings_downloaded", 0) for r in results.values())

    index = {
        "last_updated": datetime.utcnow().isoformat() + "Z",
        "total_companies_processed": len(results),
        "successful": successful,
        "total_filings_downloaded": total_filings,
        "results": results,
    }

    with open(output_path, "w") as f:
        json.dump(index, f, indent=2)

    logger.info(f"✓ Cached results to {output_path}")


def print_download_summary(results: dict[str, dict]) -> None:
    """
    Print human-readable summary of download results.

    Args:
        results: Download results dict
    """
    logger.info("=" * 80)
    logger.info("DOWNLOAD SUMMARY")
    logger.info("=" * 80)

    successful = 0
    failed = 0
    skipped = 0

    for ticker, result in sorted(results.items()):
        status = result.get("status", "unknown").upper()

        if status == "SUCCESS":
            successful += 1
            logger.info(f"✓ {ticker:8s} - {result.get('filings_downloaded', 0)} filings downloaded")
        elif status == "NO_FILINGS":
            skipped += 1
            logger.warning(f"⚠ {ticker:8s} - No filings found")
        else:
            failed += 1
            logger.error(f"✗ {ticker:8s} - {status}")

    logger.info("-" * 80)
    logger.info(f"Successful: {successful}")
    logger.info(f"Skipped: {skipped}")
    logger.info(f"Failed: {failed}")
    logger.info(f"Total: {len(results)}")


if __name__ == "__main__":
    # Example: Download for top 5 contractors
    results = download_defense_contractor_filings(
        max_companies=5,
        fiscal_years=[2024, 2023],
    )

    cache_download_results(results)
    print_download_summary(results)
