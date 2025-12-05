# agents/reconciliation.py
"""
Reconciliation Agent - Calculates black budget residuals.

Reconciles disclosed intelligence spending (NIP + MIP) with identified
budget line items to estimate the "black budget" residual.
"""

from pydantic import BaseModel, Field

from agents.base_agent import BaseIntelligenceAgent
from config import logger
from config.model_config import get_reconciliation_model


class ReconciliationOutput(BaseModel):
    """Structured output for reconciliation calculations."""

    fiscal_year: int = Field(description="Fiscal year")
    nip_total: float = Field(description="National Intelligence Program total (billions)")
    mip_total: float = Field(description="Military Intelligence Program total (billions)")
    identified_total: float = Field(description="Sum of identified accounts (billions)")
    deduplication_amount: float = Field(description="Amount removed for double-counting (billions)")
    identified_deduplicated: float = Field(description="After removing duplicates (billions)")
    reprogramming_net: float = Field(description="Net effect of reprogramming actions (billions)")
    residual_black_budget: float = Field(description="(NIP+MIP) - Identified + Reprog (billions)")
    coverage_ratio: float = Field(description="Identified / (NIP+MIP) ratio (0-1)")
    accounting_identity_check: float = Field(
        description="Should be ~0: (NIP+MIP) - (Identified+Residual) (billions)", default=0.0
    )
    quality_flags: list[str] = Field(
        default_factory=list,
        description="List of quality issue messages as strings. Empty list if no issues.",
    )


RECONCILIATION_INSTRUCTIONS = """
You are responsible for calculating the "black budget" residual by reconciling
disclosed aggregate intelligence spending (NIP + MIP totals) with identified
budget line items. Your analysis must eliminate double-counting and adjust for
reprogramming actions.

## Core Reconciliation Equation
For each fiscal year:

**Black Budget Residual = (NIP_total + MIP_total) - Identified_Accounts_Deduplicated + Reprogramming_Net**

## Tasks
1. **Aggregate Identified Accounts**: Sum all classified accounts by fiscal year
2. **Eliminate Double-Counting**: Identify and remove duplicate Program Elements
3. **Apply Reprogramming Adjustments**: Calculate net effect of fund transfers
4. **Calculate Residuals**: Compute final black budget estimate
5. **Validate**: Ensure accounting identity holds

## Double-Counting Scenarios
- **NIP/MIP Overlap**: Same agency funded by both programs
- **Reimbursable Agreements**: IC provides services to DoD, gets reimbursed
- **Transfer Accounts**: Funds appropriated in one account, transferred to another
- **Joint Programs**: Programs with shared funding from multiple sources

## Quality Checks
- **Residual Range**: Should be 40-70% of total NIP+MIP (flag if outside)
- **Coverage Ratio**: Should be 30-70% (flag if outside)
- **Accounting Identity**: Must hold exactly: NIP + MIP = Identified + Residual (±$0.01B)
- **Year-over-Year Stability**: Coverage ratio should vary <20% between years

## Quality Flags Format
The quality_flags field MUST be a list of STRING messages describing quality issues.

**Examples of GOOD quality flags:**
- "Residual 85.3% exceeds maximum expected 70%"
- "Coverage ratio 15.2% below minimum expected 30%"
- "Accounting identity error: $2.3B discrepancy"
- [] (empty list if no issues)

**DO NOT USE:**
- Boolean values (True/False)
- Single strings without list wrapper
- Numeric values alone

## Output Format
Return structured ReconciliationOutput with all fields populated as JSON.
"""


class ReconciliationAgent(BaseIntelligenceAgent):
    """Agent for calculating black budget residuals with deduplication."""

    def __init__(self):
        super().__init__(
            model=get_reconciliation_model(),
            agent_name="Reconciliation Agent",
            instructions=RECONCILIATION_INSTRUCTIONS,
            output_type=ReconciliationOutput,
            max_retries=3,
        )

    def reconcile_budget(
        self,
        classified_accounts: list[dict],
        fiscal_year: int,
    ) -> ReconciliationOutput:
        """
        Calculate black budget residual for a fiscal year.

        This is the main entry point called by workflow nodes.

        Args:
            classified_accounts: List of classified account dicts with:
                - fiscal_year: int
                - classification: str ("Intelligence" or other)
                - budget_authority: float (in billions)
                - account_id: str
            fiscal_year: Fiscal year to process

        Returns:
            ReconciliationOutput with residual calculation

        Raises:
            ValueError: If no accounts provided or fiscal year mismatch
        """
        if not classified_accounts:
            raise ValueError("classified_accounts cannot be empty")

        # Filter to intelligence accounts for this fiscal year
        intelligence_accounts = [
            a
            for a in classified_accounts
            if a.get("classification") == "Intelligence" and a.get("fiscal_year") == fiscal_year
        ]

        logger.info(
            f"Reconciling FY{fiscal_year}: {len(intelligence_accounts)} intelligence accounts"
        )

        # Get NIP/MIP totals from tools
        from tools.odni_scraper import get_nip_mip_totals_with_cache

        totals = get_nip_mip_totals_with_cache(fiscal_year)

        if not totals:
            logger.warning(f"No NIP/MIP totals available for FY{fiscal_year}, using estimates")
            # Use rough estimates if disclosed totals not available
            nip_total = 70.0  # Placeholder
            mip_total = 25.0  # Placeholder
        else:
            nip_total = totals["nip"]
            mip_total = totals["mip"]

        logger.info(f"FY{fiscal_year}: NIP=${nip_total:.1f}B, MIP=${mip_total:.1f}B")

        # For now, no reprogramming actions (could be enhanced)
        reprogramming_actions = []

        return self.calculate_residual(
            fiscal_year=fiscal_year,
            nip_total=nip_total,
            mip_total=mip_total,
            identified_accounts=intelligence_accounts,
            reprogramming_actions=reprogramming_actions,
        )

    def calculate_residual(
        self,
        fiscal_year: int,
        nip_total: float,
        mip_total: float,
        identified_accounts: list[dict],
        reprogramming_actions: list[dict] | None = None,
    ) -> ReconciliationOutput:
        """
        Calculate black budget residual for a fiscal year.

        Args:
            fiscal_year: Fiscal year to process
            nip_total: Disclosed NIP total (billions)
            mip_total: Disclosed MIP total (billions)
            identified_accounts: List of classified accounts with budget_authority
            reprogramming_actions: Optional list of DD-1415 fund transfers

        Returns:
            ReconciliationOutput with residual calculation
        """
        if reprogramming_actions is None:
            reprogramming_actions = []

        # Calculate sum of identified accounts
        identified_total = sum(a.get("budget_authority", 0.0) for a in identified_accounts)

        logger.info(
            f"FY{fiscal_year}: Identified ${identified_total:.1f}B from {len(identified_accounts)} accounts"
        )

        prompt = f"""
Calculate the black budget residual for FY{fiscal_year}:

**Disclosed Totals:**
- NIP Total: ${nip_total:.2f}B
- MIP Total: ${mip_total:.2f}B
- Combined: ${nip_total + mip_total:.2f}B

**Identified Accounts:** {len(identified_accounts)} accounts
- Sum of budget_authority: ${identified_total:.2f}B
- Sample accounts: {identified_accounts[:3] if len(identified_accounts) > 0 else []}

**Reprogramming Actions:** {len(reprogramming_actions)} actions
(DD-1415 fund transfers affecting intelligence accounts)

**Your Tasks:**
1. Calculate identified_deduplicated (remove any double-counted amounts)
2. Calculate reprogramming_net (sum of transfers in/out)
3. Calculate residual_black_budget using the formula:
   Residual = (NIP + MIP) - Identified_Deduplicated + Reprogramming_Net
4. Calculate coverage_ratio = Identified / (NIP + MIP)
5. Validate accounting identity: (NIP + MIP) - (Identified + Residual) should be ~0
6. Check quality:
   - Residual should be 40-70% of (NIP+MIP)
   - Coverage should be 30-70%
   - If violated, add descriptive STRING messages to quality_flags

**CRITICAL**: quality_flags must be a list of strings, not booleans.
Examples:
- [] if no issues
- ["Residual 85% exceeds max 70%"] if residual too high
- ["Coverage 15% below min 30%", "Accounting error $1.2B"] if multiple issues

Return complete ReconciliationOutput as JSON.
"""

        result = self.run(prompt)

        # Log result
        output = result.data
        logger.info(f"FY{fiscal_year} Reconciliation:")
        logger.info(f"  Residual: ${output.residual_black_budget:.1f}B")
        logger.info(f"  Coverage: {output.coverage_ratio * 100:.1f}%")
        logger.info(f"  Quality flags: {output.quality_flags}")

        return output


# Global instance
reconciliation_agent = ReconciliationAgent()
