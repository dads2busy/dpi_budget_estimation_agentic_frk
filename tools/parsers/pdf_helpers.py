# tools/parsers/pdf_helpers.py

"""
Helper functions for PDF parsing.
"""

from config import logger

from ..helpers import infer_agency_from_pe


def extract_accounts_from_markdown(markdown: str, fiscal_year: int) -> list[dict]:
    """
    Extract budget accounts from markdown tables.

    Args:
        markdown: Markdown text with tables from Docling
        fiscal_year: Fiscal year

    Returns:
        List of budget account dictionaries (deduplicated by PE number)
    """
    accounts = []

    lines = markdown.split("\n")
    in_table = False
    table_rows = []

    for line in lines:
        if "|" in line and line.strip().startswith("|"):
            in_table = True
            cells = [cell.strip() for cell in line.split("|")[1:-1]]  # Remove empty first/last
            table_rows.append(cells)
        elif in_table and (not line.strip() or "|" not in line):
            # End of table - process it
            in_table = False
            if len(table_rows) >= 2:
                accounts.extend(extract_from_table_rows(table_rows, fiscal_year, source="Docling"))
            table_rows = []

    # Process last table if exists
    if table_rows and len(table_rows) >= 2:
        accounts.extend(extract_from_table_rows(table_rows, fiscal_year, source="Docling"))

    # DEDUPLICATION: Keep only first occurrence of each PE number
    seen_pes = set()
    unique_accounts = []

    for account in accounts:
        pe_number = account.get("account_id")
        if pe_number and pe_number not in seen_pes:
            seen_pes.add(pe_number)
            unique_accounts.append(account)
        else:
            logger.debug(f"Skipping duplicate PE: {pe_number}")

    logger.info(f"Extracted {len(accounts)} total rows, {len(unique_accounts)} unique PEs")

    return unique_accounts


def extract_from_table_rows(rows: list[list[str]], fiscal_year: int, source: str) -> list[dict]:
    """
    Extract multiple accounts from table rows.

    Args:
        rows: List of table rows (each row is a list of cell values)
        fiscal_year: Fiscal year
        source: Source identifier (e.g., 'Docling', 'pdfplumber')

    Returns:
        List of extracted account dictionaries
    """
    accounts = []

    # Skip header rows (first 1-2 rows typically contain column headers)
    data_rows = rows[2:] if len(rows) > 2 else rows[1:]

    for row in data_rows:
        account = extract_account_from_row(row, fiscal_year, source)
        if account:
            accounts.append(account)

    return accounts


def extract_account_from_row(row: list, fiscal_year: int, source: str = "PDF") -> dict | None:
    """
    Extract single budget account from table row.

    Args:
        row: Table row cells (list of strings)
        fiscal_year: Fiscal year for the data
        source: Source identifier (e.g., 'Docling', 'pdfplumber')

    Returns:
        Budget account dict with extracted fields, or None if invalid
    """
    if not row or len(row) < 3:
        return None

    # Convert all cells to strings
    row_str = [str(cell).strip() if cell else "" for cell in row]

    # Step 1: Find PE number (8 chars: 7 digits + 1 letter)
    pe_number = None
    pe_idx = -1

    for i, cell in enumerate(row_str):
        if len(cell) == 8 and cell[:7].isdigit() and cell[7].isalpha():
            pe_number = cell
            pe_idx = i
            break

    if not pe_number:
        return None

    # Step 1.5: Basic validation

    # Skip if row is too short
    if len(row_str) < 8:
        return None

    # Skip if too few populated cells
    populated = sum(1 for cell in row_str if cell)
    if populated < 5:
        return None

    # Count numeric cells
    numeric_cells = 0
    for cell in row_str:
        try:
            cleaned = cell.replace(",", "").replace("$", "").replace(" ", "")
            if cleaned and cleaned != "-":
                float(cleaned)
                numeric_cells += 1
        except (ValueError, TypeError):
            pass

    # Need at least 3 numeric columns
    if numeric_cells < 3:
        return None

    # Skip obvious headers
    pe_lower = pe_number.lower()
    if any(keyword in pe_lower for keyword in ["total", "subtotal", "summary"]):
        return None

    # Step 2: Extract program name
    prog_name = row_str[pe_idx + 1] if pe_idx + 1 < len(row_str) else "Unknown"

    # Skip if program name is a header/total
    prog_lower = prog_name.lower()
    if any(
        x in prog_lower
        for x in ["total", "subtotal", "budget activity", "program element", "line number"]
    ):
        return None

    # Skip very short program names
    if len(prog_name) < 3:
        return None

    # Step 3: Extract Budget Activity code
    ba_code = ""
    if pe_idx >= 2:
        ba_candidate = row_str[pe_idx - 2]
        if ba_candidate and len(ba_candidate) <= 4:
            if ba_candidate in ["1", "2", "3", "4", "5", "6", "7"]:
                ba_code = ba_candidate
            elif "." in ba_candidate:
                try:
                    if 1 <= float(ba_candidate) <= 7:
                        ba_code = ba_candidate
                except:
                    pass

    # Step 4: Find budget amount - collect numeric values after PE
    budget_amount = 0.0
    budget_values = []

    for i in range(pe_idx + 2, len(row_str)):
        cell = row_str[i]
        if not cell:
            continue

        try:
            # Clean the cell: remove commas, dollar signs, spaces
            cleaned = (
                cell.replace(",", "")
                .replace("$", "")
                .replace(" ", "")
                .replace("(", "-")
                .replace(")", "")
            )

            if not cleaned or cleaned == "-":
                continue

            amount = float(cleaned)

            # Reasonable range: $10K to $10B (in thousands)
            if 10 <= amount <= 10_000_000:
                budget_values.append(amount)
        except (ValueError, TypeError):
            continue

    # Use the LAST reasonable value (rightmost column = most recent FY)
    if budget_values:
        budget_amount = budget_values[-1]

    # Skip if no valid budget found
    if budget_amount == 0.0:
        return None

    # Step 5: Convert budget amount from thousands to billions
    budget_billions = budget_amount / 1_000_000.0

    # Final validation: skip unrealistic budgets
    if budget_billions > 10.0:
        return None

    if budget_billions < 0.0001:  # Less than $100K
        return None

    # Step 6: Build account
    agency_code = infer_agency_from_pe(pe_number)
    program_description = f"BA {ba_code}" if ba_code else ""

    return {
        "account_id": pe_number,
        "account_name": prog_name.strip(),
        "agency_code": agency_code,
        "program_description": program_description,
        "budget_activity_code": ba_code,
        "budget_authority": budget_billions,
        "fiscal_year": fiscal_year,
        "source_document": f"PDF ({source})",
    }
