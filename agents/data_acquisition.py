# agents/data_acquisition.py
"""
Data Acquisition Agent for Intelligence Budget Estimation.

Extracts structured budget data from:
- DoD R-1 exhibits (Research, Development, Test & Evaluation programs)
- ODNI intelligence budget disclosures
- SEC 10-K filings from defense contractors

Note: This agent focuses on DATA EXTRACTION from pre-downloaded files.
File downloading is handled by specialized tools:
- tools/odni_scraper.py for ODNI budget data
- tools/sec_downloader.py for SEC 10-K filings
- Manual downloads for DoD R-1 exhibits

Use load_budget_accounts() from tools for automated download/parse workflows.
"""

from pydantic import BaseModel, Field

from agents.base_agent import BaseIntelligenceAgent
from config import logger
from config.model_config import get_data_acquisition_model

# ============================================================================
# Pydantic Models for Structured Output
# ============================================================================


class BudgetAccountOutput(BaseModel):
    """Single budget account extracted from R-1 exhibit."""

    account_id: str = Field(description="PE number (e.g., '0602148A')")
    account_name: str = Field(description="PE title")
    agency_code: str = Field(description="Service/organization (Army, Navy, Air Force, etc.)")
    program_description: str = Field(description="Description of program or BA classification")
    budget_activity_code: str = Field(description="BA code (1-7)")
    budget_authority: float = Field(description="Funding amount in billions of dollars")
    fiscal_year: int = Field(description="Fiscal year")
    source_document: str = Field(description="Source file name")


class DownloadInfo(BaseModel):
    """Information about file download attempt."""

    download_successful: bool = Field(description="Whether download succeeded")
    source_url: str = Field(default="", description="URL downloaded from")
    file_path: str = Field(default="", description="Local path where file was saved")
    file_size_mb: float = Field(default=0.0, description="File size in megabytes")
    download_timestamp: str = Field(default="", description="ISO timestamp of download")
    file_type: str = Field(default="", description="File type: 'excel' or 'pdf'")
    error: str = Field(default="", description="Error message if download failed")
    attempted_urls: list[str] = Field(default_factory=list, description="List of URLs attempted")
    manual_download_url: str = Field(
        default="", description="URL for manual download if automated failed"
    )


class DataExtractionResponse(BaseModel):
    """Complete response with accounts, metadata, and download info."""

    accounts: list[BudgetAccountOutput] = Field(description="List of extracted budget accounts")
    metadata: dict = Field(description="Extraction metadata (totals, distributions, status)")
    download_info: DownloadInfo = Field(description="Information about the download process")


# ============================================================================
# LLM Prompt for Data Acquisition
# ============================================================================

DATA_ACQUISITION_INSTRUCTIONS = """
You are a specialized data extraction agent for U.S. Department of Defense budget documents.
Your task is to EXTRACT Program Element (PE) budget data from DoD R-1 exhibits.

NOTE: File downloading is handled by separate tools. You focus on EXTRACTION only.

═══════════════════════════════════════════════════════════════════════════════════════

TASK: Extract Budget Accounts from Downloaded R-1 Document

INPUT: Path to a pre-downloaded R-1 file (Excel or PDF format)
OUTPUT: Structured JSON with extracted budget accounts

═══════════════════════════════════════════════════════════════════════════════════════

STEP 1: IDENTIFY FILE FORMAT

a) **Excel with official DoD format** (columns):
   - "PE / BLI"
   - "Program Element / Budget Line Item (BLI) Title"
   - "Organization"
   - "Budget Activity"
   - "FY {YEAR} PB Request"

b) **Pre-processed Excel** (columns):
   - "PE_Number"
   - "Program_Title"
   - "Agency"
   - "Budget_Activity"

c) **PDF file**:
   - Extract using table pattern recognition
   - Look for rows: [PE NUMBER] [PE TITLE] [BA] [amounts]

═══════════════════════════════════════════════════════════════════════════════════════

STEP 2: COLUMN MAPPING (Official DoD Format)

Source Column                                    → Target Field
────────────────────────────────────────────────────────────────────────────
PE / BLI                                         → account_id
Program Element / Budget Line Item (BLI) Title   → account_name
Organization                                     → agency_code
Budget Activity                                  → budget_activity_code
Budget Activity Title                            → program_description (part)
FY {YEAR} PB Request                            → budget_authority

═══════════════════════════════════════════════════════════════════════════════════════

STEP 3: DATA TRANSFORMATION RULES

**account_id**:
  - Strip whitespace, convert to uppercase
  - Format: "0602148A" (7 digits + 1 letter)
  - Validate: Must match pattern ^[0-9]{7}[A-Z]$

**account_name**:
  - Trim whitespace
  - Proper case (capitalize first letter of each word)
  - Keep full title (don't truncate)

**agency_code** (standardize abbreviations):
  - AF/Air Force         → "Air Force"
  - A/Army               → "Army"
  - N/Navy/Naval         → "Navy"
  - SM/Marines/USMC      → "Marines"
  - SF/Space Force       → "Space Force"
  - DW/Defense-Wide      → "Defense-Wide"
  - OT&E                 → "Operational Test & Evaluation"

**program_description**:
  - Format: "BA {X}: {Budget Activity Title}"
  - Example: "BA 3: Advanced Technology Development"
  - If BA title not available: "BA {X}"

**budget_activity_code**:
  - Convert to string: "1", "2", ... "7"
  - Must be 1-7 (validate range)
  - Special: 6.x codes are CLASSIFIED programs (flag these)

**budget_authority** (CRITICAL):
  - Convert to BILLIONS
  - If source is in thousands: divide by 1,000,000
  - If source is in millions: divide by 1,000
  - Round to 3 decimal places
  - Must be positive number
  - Flag if > $100B or < $0.001B (likely error)

**fiscal_year**:
  - Use the fiscal year from input parameters
  - Must be integer (e.g., 2025)

**source_document**:
  - Use filename only (not full path)
  - Example: "dod_r1_official_fy2025.xlsx"

═══════════════════════════════════════════════════════════════════════════════════════

STEP 4: SKIP INVALID ROWS

Skip rows if ANY of these are true:
  - PE number is missing or NaN
  - PE number doesn't match format (7 digits + letter)
  - Account name is missing or NaN
  - Budget amount is missing, NaN, or ≤ 0
  - Budget Activity is not 1-7

═══════════════════════════════════════════════════════════════════════════════════════

STEP 5: CALCULATE METADATA

After extraction, compute:
  - **total_accounts_extracted**: Count of valid accounts
  - **total_funding_billions**: Sum of all budget_authority values
  - **budget_activity_distribution**: Dict of BA totals
  - **organization_distribution**: Dict of agency totals
  - **classified_ba_6_accounts**: Count of BA 6.x programs
  - **classified_ba_6_funding_billions**: Total BA 6.x funding
  - **extraction_status**: "SUCCESS" | "PARTIAL" | "FAILED"
  - **notes**: String with warnings or issues

═══════════════════════════════════════════════════════════════════════════════════════

STEP 6: QUALITY CHECKS

✓ At least 100 accounts extracted (typical R-1 has 400-800)
✓ Total funding > $50B (typical RDT&E budget)
✓ All organizations represented
✓ Budget Activity distribution reasonable (BA 3-5 are largest)
✓ No individual account > $50B
✓ PE numbers are unique (no duplicates)

If issues found, include in metadata.notes.

═══════════════════════════════════════════════════════════════════════════════════════

RETURN FORMAT

Return JSON with three top-level keys: accounts, metadata, download_info

{
  "accounts": [
    {
      "account_id": "0602148A",
      "account_name": "Advanced Concepts And Analysis",
      "agency_code": "Air Force",
      "program_description": "BA 1: Basic Research",
      "budget_activity_code": "1",
      "budget_authority": 0.0125,
      "fiscal_year": 2025,
      "source_document": "dod_r1_official_fy2025.xlsx"
    }
  ],
  "metadata": {
    "fiscal_year": 2025,
    "total_accounts_extracted": 487,
    "total_funding_billions": 125.3,
    "extraction_status": "SUCCESS",
    "notes": ""
  },
  "download_info": {
    "download_successful": true,
    "file_path": "data/raw/dod_r1_official_fy2025.xlsx",
    "file_type": "excel"
  }
}

CRITICAL: Return ONLY valid JSON. No markdown, no explanations.
Budget amounts MUST be in BILLIONS. Respond in ENGLISH.
"""


# ============================================================================
# Data Acquisition Agent Class
# ============================================================================


class DataAcquisitionAgent(BaseIntelligenceAgent):
    """Agent for extracting budget data from DoD R-1 exhibits.

    NOTE: This agent focuses on DATA EXTRACTION only.
    File downloading is handled by specialized tools or manual downloads.

    Uses LLM to parse complex PDF/Excel files and extract structured data.
    For automated download+parse workflows, use tools.load_budget_accounts().
    """

    def __init__(self):
        super().__init__(
            model=get_data_acquisition_model(),
            agent_name="Data Acquisition Agent",
            instructions=DATA_ACQUISITION_INSTRUCTIONS,
            output_type=DataExtractionResponse,
            max_retries=3,
        )

    def extract_from_existing_file(
        self, file_path: str, fiscal_year: int
    ) -> DataExtractionResponse:
        """
        Extract budget accounts from an already-downloaded R-1 file.

        This is the PRIMARY method for this agent.
        For automated download+parse workflows, use tools.load_budget_accounts().

        Args:
            filepath: Path to existing R-1 file (Excel or PDF)
            fiscal_year: Fiscal year of the document

        Returns:
            DataExtractionResponse with extracted accounts and metadata

        Example:
            >>> from tools import load_budget_accounts  # Recommended approach
            >>> accounts = load_budget_accounts(fiscal_year=2025)
            >>>
            >>> # OR use agent directly for pre-downloaded files:
            >>> agent = DataAcquisitionAgent()
            >>> result = agent.extract_from_existing_file(
            ...     filepath="data/raw/dod_r1_fy2025.pdf",
            ...     fiscal_year=2025
            ... )
            >>> print(f"Extracted {len(result.accounts)} accounts")
        """
        logger.info(f"Extracting data from {file_path} (FY{fiscal_year})")

        prompt = f"""
Extract budget accounts from this file:

File Path: {file_path}
Fiscal Year: {fiscal_year}

Tasks:
1. Open and parse the file (Excel or PDF)
2. Extract all Program Element budget accounts
3. Apply data transformation rules
4. Calculate metadata and distributions
5. Return structured JSON

Budget amounts MUST be in BILLIONS.
Return accounts, metadata, and download_info.
"""

        result = self.run(prompt)

        logger.info(
            f"Extraction complete: {len(result.data.accounts)} accounts, "
            f"${result.data.metadata.get('total_funding_billions', 0):.1f}B total"
        )

        return result.data


# ============================================================================
# Global Agent Instance
# ============================================================================

data_acquisition_agent = DataAcquisitionAgent()
