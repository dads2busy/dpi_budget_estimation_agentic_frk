# scripts/test_sec_endpoint.py (NEW APPROACH - Direct EDGAR Archives)
"""
Debug script - access SEC EDGAR filing archives directly.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

import requests

from config import logger


def test_direct_edgar_archive():
    """Access SEC EDGAR archives directly without browse-edgar."""
    logger.info("Testing direct SEC EDGAR archive access...")

    headers = {
        "User-Agent": "Intelligence Budget Research Project (data science) contact: user@example.com"
    }

    # RTX CIK: 109519
    cik = 109519

    # Direct EDGAR archive URL format:
    # https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK={cik}&type=10-K&owner=exclude&count=40

    # Try multiple URLs
    urls = [
        # With company parameter
        f"https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&company=&CIK=0000{cik}&type=10-K&dateb=&owner=exclude&count=100&search_text=",
        # Without extra params
        f"https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK={cik}&type=10-K&owner=include&count=40",
        # With explicit format
        f"https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK={cik:010d}&type=10-K&owner=exclude&count=100",
    ]

    for url in urls:
        logger.info(f"\nTrying: {url}")

        try:
            response = requests.get(url, headers=headers, timeout=10)
            logger.info(f"Status: {response.status_code}")
            logger.info(f"Content length: {len(response.text)} bytes")

            # Check for content
            if "10-K" in response.text:
                logger.info("✓ Found '10-K' in response!")

                # Save for inspection
                output_file = Path("data/raw/sec_filing_search.html")
                output_file.parent.mkdir(parents=True, exist_ok=True)
                with open(output_file, "w") as f:
                    f.write(response.text)
                logger.info(f"Saved to: {output_file}")

                return True
            elif "no matches" in response.text.lower() or len(response.text) < 5000:
                logger.warning("Empty or no matches response")
            else:
                logger.info("Content received, checking structure...")

        except Exception as e:
            logger.error(f"Error: {e}")

    return False


def test_sec_edgar_data_api():
    """Try the SEC Edgar data API directly."""
    logger.info("\n" + "=" * 80)
    logger.info("Testing SEC Edgar Data API (alternative)...")
    logger.info("=" * 80)

    headers = {"User-Agent": "Intelligence Budget Research Project (data science)"}

    cik = 109519

    # Try the company facts API instead
    url = f"https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK={cik}&type=10-K&owner=exclude&count=100"

    logger.info(f"Trying: {url}")

    try:
        response = requests.get(url, headers=headers, timeout=15)
        logger.info(f"Status: {response.status_code}")

        # Check what we actually got
        if response.status_code == 200:
            if len(response.text) > 10000:
                logger.info(f"✓ Got substantial response ({len(response.text)} bytes)")

                # Look for specific patterns
                if "RTX" in response.text or "Raytheon" in response.text:
                    logger.info("✓ Found company name in response")

                # Save for inspection
                output_file = Path("data/raw/sec_filing_response.html")
                output_file.parent.mkdir(parents=True, exist_ok=True)
                with open(output_file, "w") as f:
                    f.write(response.text)
                logger.info(f"Saved to: {output_file}")

                # Show sample
                logger.info("\nFirst 2000 chars:")
                logger.info(response.text[:2000])

                return True
            else:
                logger.warning(f"Response too short ({len(response.text)} bytes)")
        else:
            logger.error(f"HTTP {response.status_code}")

    except Exception as e:
        logger.error(f"Error: {e}", exc_info=True)

    return False


if __name__ == "__main__":
    test_direct_edgar_archive()
    test_sec_edgar_data_api()
