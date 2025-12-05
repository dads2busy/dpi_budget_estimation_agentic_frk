# tools/helpers.py
"""
Utility functions for data processing and validation.
"""

from config import logger


def standardize_organization_name(orgcode: str) -> str:
    """
    Standardize organization codes to full names.

    Args:
        orgcode: Raw organization code from R-1

    Returns:
        Standardized organization name
    """
    org_mapping = {
        "A": "Army",
        "Army": "Army",
        "N": "Navy",
        "Navy": "Navy",
        "Naval": "Navy",
        "AF": "Air Force",
        "Air Force": "Air Force",
        "USAF": "Air Force",
        "SF": "Space Force",
        "Space Force": "Space Force",
        "USSF": "Space Force",
        "SM": "Marines",
        "Marines": "Marines",
        "USMC": "Marines",
        "Marine Corps": "Marines",
        "DW": "Defense-Wide",
        "Defense-Wide": "Defense-Wide",
        "Defensewide": "Defense-Wide",
        "OTE": "Operational Test & Evaluation",
        "OSD": "Office of Secretary of Defense",
    }

    standardized = org_mapping.get(orgcode.strip().upper(), orgcode.strip())
    logger.debug(f"Standardized organization: {orgcode} → {standardized}")
    return standardized


def infer_agency_from_pe(pe_number: str) -> str:
    """
    Infer agency from Program Element (PE) number.

    PE number format: NNNNNNNS (7 digits + 1 letter suffix)
    - Suffix indicates service: A=Army, N=Navy, F=Air Force, D=Defense-Wide, etc.
    - First 4 digits indicate Budget Activity category

    Args:
        pe_number: Program Element number (e.g., "0602184A", "0601102N")

    Returns:
        Agency name or "Unknown" if cannot be inferred
    """
    if not pe_number or len(pe_number) < 8:
        return "Unknown"

    # Extract suffix (last character)
    suffix = pe_number[-1].upper()

    # Suffix-to-agency mapping (DoD standard)
    suffix_map = {
        "A": "Army",
        "N": "Navy",
        "F": "Air Force",
        "D": "Defense-Wide",
        "M": "Marine Corps",
        "S": "SOCOM",
        "C": "Coast Guard",
        "E": "Space Force",
        "T": "TRANSCOM",
        "W": "Defense-Wide (Special)",
    }

    agency = suffix_map.get(suffix, "Unknown")

    logger.debug(f"Inferred agency from PE {pe_number}: {agency}")
    return agency


def extract_budget_activity_from_pe(pe_number: str) -> str:
    """
    Extract Budget Activity code from Program Element number.

    PE number format: BBAACCCX
    - BB = Budget Activity category (06 = RDT&E)
    - AA = Budget Activity subcategory (01-07)
    - CCC = Program counter
    - X = Service suffix

    Examples:
        "0602184A" -> "6.2" (Applied Research)
        "0603328C" -> "6.3" (Advanced Technology Development)
        "0604256N" -> "6.4" (Advanced Component Development)

    Args:
        pe_number: Program Element number

    Returns:
        Budget Activity code (e.g., "6.2") or empty string if invalid
    """
    if not pe_number or len(pe_number) < 4:
        return ""

    # Extract first 4 characters
    prefix = pe_number[:4]

    # Check if it's RDT&E (starts with "06")
    if prefix.startswith("06"):
        try:
            # Extract BA subcategory (3rd and 4th digits)
            ba_major = "6"
            ba_minor = prefix[2:4]

            # Remove leading zeros from minor
            ba_minor_int = int(ba_minor)

            ba_code = f"{ba_major}.{ba_minor_int}"
            logger.debug(f"Extracted BA code from PE {pe_number}: {ba_code}")
            return ba_code
        except ValueError:
            return ""

    return ""


def validate_budget_accounts(
    accounts: list[dict],
) -> dict[str, bool | int | float | list[str] | list[int]]:
    """
    Validate budget account data quality.

    Checks:
    - No duplicate PE numbers
    - All required fields present
    - Budget amounts are positive
    - Fiscal years are valid

    Args:
        accounts: List of budget account dictionaries

    Returns:
        Dict with validation results and flags including:
        - is_valid: bool (overall validation status)
        - total_accounts: int (total number of accounts)
        - valid_accounts: int (number of valid accounts)
        - error_count: int (number of validation errors)
        - warning_count: int (number of warnings)
        - duplicate_pe_count: int
        - missing_field_count: int
        - negative_budget_count: int
        - invalid_fiscal_year_count: int
        - errors: list[str] (critical issues)
        - warnings: list[str] (non-critical issues)
        - total_funding_billions: float (sum of all budget authority)
        - organizations: int (count of unique agencies)
        - fiscal_years: list[int] (unique fiscal years)
        - classified_programs: int (count of BA 6.x accounts)
        - classified_funding_billions: float (sum of BA 6.x funding)
    """
    if not accounts:
        logger.warning("No accounts to validate")
        return {
            "is_valid": False,
            "total_accounts": 0,
            "valid_accounts": 0,
            "error_count": 0,
            "warning_count": 1,
            "duplicate_pe_count": 0,
            "missing_field_count": 0,
            "negative_budget_count": 0,
            "invalid_fiscal_year_count": 0,
            "errors": [],
            "warnings": ["No accounts provided for validation"],
            "total_funding_billions": 0.0,
            "organizations": 0,
            "fiscal_years": [],
            "classified_programs": 0,
            "classified_funding_billions": 0.0,
        }

    # Required fields that every account must have
    required_fields = [
        "account_id",
        "account_name",
        "budget_authority",
        "fiscal_year",
        "agency_code",
    ]

    # Tracking variables
    errors: list[str] = []
    warnings: list[str] = []
    seen_pe_numbers: set[str] = set()
    duplicate_pe_count = 0
    missing_field_count = 0
    negative_budget_count = 0
    invalid_fiscal_year_count = 0
    valid_account_count = 0

    # Aggregate statistics
    total_funding = 0.0
    agencies = set()
    fiscal_years = set()
    classified_count = 0
    classified_funding = 0.0

    # Validate each account
    for i, account in enumerate(accounts):
        account_valid = True

        # Check for duplicates
        pe_number = account.get("account_id", "")
        if pe_number:
            if pe_number in seen_pe_numbers:
                duplicate_pe_count += 1
                errors.append(f"Row {i}: Duplicate PE number '{pe_number}'")
                account_valid = False
            seen_pe_numbers.add(pe_number)

        # Check required fields
        for field in required_fields:
            if field not in account or account[field] is None:
                missing_field_count += 1
                errors.append(f"Row {i}: Missing required field '{field}' (PE: {pe_number})")
                account_valid = False

        # Check budget amounts
        budget = account.get("budget_authority", 0)
        if isinstance(budget, (int, float)) and budget < 0:
            negative_budget_count += 1
            errors.append(f"Row {i}: Negative budget amount {budget} (PE: {pe_number})")
            account_valid = False

        # Check fiscal year validity (reasonable range: 2000-2030)
        fy = account.get("fiscal_year")
        if fy is not None and isinstance(fy, int):
            if fy < 2000 or fy > 2030:
                invalid_fiscal_year_count += 1
                errors.append(f"Row {i}: Invalid fiscal year {fy} (PE: {pe_number})")
                account_valid = False

        # Check for missing agency codes (warning, not error)
        agency = account.get("agency_code", "")
        if agency == "Unknown" or not agency:
            warnings.append(f"Row {i}: Unknown agency for PE {pe_number}")

        # Check for missing budget activity codes (warning, not error)
        ba_code = account.get("budget_activity_code", "")
        if not ba_code:
            warnings.append(f"Row {i}: Missing budget activity code for PE {pe_number}")

        # Aggregate statistics for valid accounts
        if account_valid:
            valid_account_count += 1

            # Add to funding total
            if isinstance(budget, (int, float)):
                total_funding += budget

            # Track agencies
            if agency and agency != "Unknown":
                agencies.add(agency)

            # Track fiscal years
            if fy:
                fiscal_years.add(fy)

            # Check if classified (BA 6.x)
            if ba_code and str(ba_code).startswith("6"):
                classified_count += 1
                if isinstance(budget, (int, float)):
                    classified_funding += budget

    # Overall validation status
    total_accounts = len(accounts)
    error_count = len(errors)
    warning_count = len(warnings)
    is_valid = error_count == 0 and valid_account_count > 0

    # Log summary
    if error_count > 0:
        logger.error(f"✗ Validation failed: {error_count} errors, {warning_count} warnings")
    else:
        logger.info(f"✓ Validation passed: {valid_account_count}/{total_accounts} valid accounts")

    return {
        "is_valid": is_valid,
        "total_accounts": total_accounts,
        "valid_accounts": valid_account_count,
        "error_count": error_count,
        "warning_count": warning_count,
        "duplicate_pe_count": duplicate_pe_count,
        "missing_field_count": missing_field_count,
        "negative_budget_count": negative_budget_count,
        "invalid_fiscal_year_count": invalid_fiscal_year_count,
        "errors": errors,
        "warnings": warnings,
        "total_funding_billions": total_funding,
        "organizations": len(agencies),
        "fiscal_years": sorted(fiscal_years),
        "classified_programs": classified_count,
        "classified_funding_billions": classified_funding,
    }


def extract_nip_mip_totals(fiscal_year: int) -> dict[str, float] | None:
    """
    Get NIP and MIP totals from ODNI data (live scraping with cache).

    Args:
        fiscal_year: Fiscal year (e.g., 2024)

    Returns:
        Dict with 'nip' and 'mip' totals in billions, or None if not available
    """
    from tools.odni_scraper import get_nip_mip_totals_with_cache

    try:
        return get_nip_mip_totals_with_cache(fiscal_year, use_appropriated=True)
    except Exception as e:
        logger.error(f"Failed to get NIP/MIP totals for FY{fiscal_year}: {e}")
        return None
