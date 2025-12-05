# tools/parsers/excel_parser.py

"""
Excel parser for DoD R-1 exhibits.
"""

from pathlib import Path

import pandas as pd

from config import logger

from ..helpers import infer_agency_from_pe, standardize_organization_name


def parse_official_r1_excel(filepath: str, fiscal_year: int) -> list[dict]:
    """
    Parse official DoD Comptroller R-1 Excel file.

    The DoD R-1 Excel files typically have:
    - Row 0: Summary header (skip)
    - Row 1: Column headers
    - Row 2+: Data rows

    Args:
        filepath: Path to R-1 Excel file
        fiscal_year: Fiscal year

    Returns:
        List of budget account dictionaries
    """
    logger.info(f"Parsing Excel file: {filepath}")

    try:
        # Strategy 1: Try with header at row 1 (skip row 0)
        df = pd.read_excel(filepath, sheet_name=0, header=1)

        logger.info(f"Excel file loaded: {len(df)} rows, {len(df.columns)} columns")
        logger.debug(f"Columns: {list(df.columns[:10])}")

        accounts = _parse_with_headers(df, fiscal_year, filepath)

        if accounts:
            logger.info(f"Parsed {len(accounts)} accounts from Excel")
            return accounts

        # Strategy 2: If that didn't work, try default header (row 0)
        logger.info("Trying alternative header row...")
        df = pd.read_excel(filepath, sheet_name=0, header=0)

        accounts = _parse_with_headers(df, fiscal_year, filepath)

        if accounts:
            logger.info(f"Parsed {len(accounts)} accounts from Excel (alternative header)")
            return accounts

        logger.warning(f"Could not parse Excel file - no matching format found")
        logger.warning(f"Available columns: {list(df.columns)}")

        return []

    except Exception as e:
        logger.error(f"Failed to parse Excel file: {e}")
        import traceback

        traceback.print_exc()
        return []


def _parse_with_headers(df: pd.DataFrame, fiscal_year: int, filepath: str) -> list[dict]:
    """
    Parse DataFrame with detected headers.

    Common column names in DoD R-1 files:
    - PE / BLI or Program Element or PE/BLI
    - Program Element / Budget Line Item (BLI) Title
    - Organization or Service
    - Budget Activity or BA
    - FY YYYY Total or FY YYYY Request or FY YYYY Base
    """
    accounts = []

    # Find column names (case-insensitive, handle multi-line headers)
    col_map = {}

    for col in df.columns:
        # Convert column name to string and normalize
        col_str = str(col).lower().replace("\n", " ").replace("  ", " ").strip()

        # PE Number column
        if "pe / bli" in col_str or "pe/bli" in col_str or col_str == "pe":
            col_map["pe"] = col
            logger.debug(f"Found PE column: {col}")

        # Program Title column
        elif "program element" in col_str and "title" in col_str:
            col_map["title"] = col
            logger.debug(f"Found title column: {col}")
        elif "bli title" in col_str or ("budget line item" in col_str and "title" in col_str):
            col_map["title"] = col
            logger.debug(f"Found title column: {col}")

        # Organization column
        elif col_str in ["organization", "service", "agency", "component"]:
            col_map["org"] = col
            logger.debug(f"Found organization column: {col}")

        # Budget Activity column
        elif col_str in ["budget activity", "budget\nactivity", "ba"]:
            col_map["ba"] = col
            logger.debug(f"Found BA column: {col}")

        # Budget Activity Title
        elif "budget activity title" in col_str:
            col_map["ba_title"] = col
            logger.debug(f"Found BA title column: {col}")

        # Budget amount column for this fiscal year
        # Look for "FY 2019 Total" or "FY 2022 Request" or "FY 2019 Base" or "FY2019"
        elif f"fy {fiscal_year}" in col_str or f"fy{fiscal_year}" in col_str:
            # Priority order: Total > Request > Base > Actual > any match
            if "total" in col_str:
                col_map["amount"] = col
                logger.debug(f"Found amount column (Total): {col}")
            elif "request" in col_str and "amount" not in col_map:
                col_map["amount"] = col
                logger.debug(f"Found amount column (Request): {col}")
            elif "base" in col_str and "amount" not in col_map:
                col_map["amount"] = col
                logger.debug(f"Found amount column (Base): {col}")
            elif "actual" in col_str and "amount" not in col_map:
                col_map["amount"] = col
                logger.debug(f"Found amount column (Actual): {col}")
            elif "amount" not in col_map:
                # Catch any FY column as fallback
                col_map["amount"] = col
                logger.debug(f"Found amount column (generic FY match): {col}")

    # Check if we have minimum required columns
    if "pe" not in col_map:
        logger.debug("PE column not found")
        return []

    if "amount" not in col_map:
        logger.warning(f"Could not find budget column for FY{fiscal_year}")
        logger.info(f"Searched columns: {list(df.columns)}")
        return []

    logger.info(f"Using columns: PE={col_map['pe']}, Amount={col_map['amount']}")

    # Extract accounts
    for idx, row in df.iterrows():
        try:
            # Get PE number (type-safe)
            pe_number_raw = row.get(col_map["pe"])
            if pe_number_raw is None or pd.isna(pe_number_raw):
                continue

            pe_number = str(pe_number_raw).strip()

            # Skip if no PE number or invalid
            if not pe_number or pe_number == "nan":
                continue

            # Skip header rows or summary rows
            if any(x in pe_number.lower() for x in ["pe ", "program element", "total", "subtotal"]):
                continue

            # Validate PE number format (typically 8 chars: 7 digits + 1 letter)
            if len(pe_number) != 8:
                continue

            if not (pe_number[:7].isdigit() and pe_number[7].isalpha()):
                continue

            # Get budget amount (type-safe)
            budget_amount_raw = row.get(col_map["amount"])

            # Convert to float and handle NaN/None
            if budget_amount_raw is None or pd.isna(budget_amount_raw):
                budget_amount = 0.0
            else:
                try:
                    budget_amount = float(budget_amount_raw)
                except (ValueError, TypeError):
                    budget_amount = 0.0

            # Skip if no budget (but log it for debugging)
            if budget_amount == 0:
                logger.debug(f"Skipping {pe_number} - zero budget")
                continue

            # Get other fields (type-safe)
            title_raw = row.get(col_map.get("title"), "Unknown")
            if title_raw is None or pd.isna(title_raw):
                title = "Unknown"
            else:
                title = str(title_raw).strip()
                if title == "nan":
                    title = "Unknown"

            org_raw = row.get(col_map.get("org"), "Unknown")
            if org_raw is None or pd.isna(org_raw):
                org = "Unknown"
            else:
                org = str(org_raw).strip()
                if org == "nan":
                    org = "Unknown"
            org = standardize_organization_name(org)

            ba_code_raw = row.get(col_map.get("ba"), "")
            if ba_code_raw is None or pd.isna(ba_code_raw):
                ba_code = ""
            else:
                ba_code = str(ba_code_raw).strip()
                if ba_code == "nan":
                    ba_code = ""

            ba_title_raw = row.get(col_map.get("ba_title"), "")
            if ba_title_raw is None or pd.isna(ba_title_raw):
                ba_title = ""
            else:
                ba_title = str(ba_title_raw).strip()
                if ba_title == "nan":
                    ba_title = ""

            # Infer agency from PE if org not found
            if org == "Unknown":
                org = infer_agency_from_pe(pe_number)

            # Build program description
            if ba_code and ba_title:
                prog_desc = f"BA {ba_code}: {ba_title}"
            elif ba_code:
                prog_desc = f"BA {ba_code}"
            else:
                prog_desc = ""

            # Convert budget amount from thousands to billions
            # DoD R-1 files show amounts in thousands of dollars
            budget_billions = budget_amount / 1_000_000.0

            account = {
                "account_id": pe_number,
                "account_name": title,
                "agency_code": org,
                "program_description": prog_desc,
                "budget_activity_code": ba_code,
                "budget_authority": budget_billions,
                "fiscal_year": fiscal_year,
                "source_document": Path(filepath).name,
            }

            accounts.append(account)

        except Exception as e:
            logger.debug(f"Failed to parse row {idx}: {e}")
            continue

    return accounts
