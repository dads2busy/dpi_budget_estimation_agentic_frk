# agents/quality_assurance.py
"""
Quality Assurance Agent - Validates data quality and methodology.

Performs automated quality checks at each workflow stage to ensure
data integrity, consistency, and methodological rigor.
"""

from pydantic import BaseModel, Field

from agents.base_agent import BaseIntelligenceAgent
from config import logger
from config.model_config import get_qa_model


class QualityReport(BaseModel):
    """Structured quality assurance report."""

    stage_name: str = Field(description="Name of the stage being validated")
    quality_score: str = Field(description="Quality grade: A/B/C/D/F")
    completeness_pct: float = Field(
        default=100.0,
        description="Completeness percentage 0-100 (e.g., 95.5). Use 100.0 if all data present.",
    )
    consistency_checks: dict[str, bool] = Field(
        default_factory=dict, description="Dict of check names to pass/fail booleans"
    )
    anomalies: list[str] = Field(
        default_factory=list,
        description="List of anomaly descriptions as strings. Empty list if none.",
    )
    warnings: list[str] = Field(
        default_factory=list, description="List of warning messages as strings. Empty list if none."
    )
    critical_issues: list[str] = Field(
        default_factory=list, description="List of critical issues as strings. Empty list if none."
    )
    proceed_to_next_stage: bool = Field(description="Whether to proceed to next stage")


class ValidationResult(BaseModel):
    """Simplified validation result for classifications."""

    passed: bool = Field(description="Whether validation passed overall")
    issues_found: int = Field(description="Number of issues found")
    issues: list[str] = Field(default_factory=list, description="List of issue descriptions")


QA_INSTRUCTIONS = """
You are the quality assurance lead for intelligence budget estimation. Your
mission is to ensure data integrity, methodological rigor, and transparent
documentation of limitations.

## Quality Checks by Stage

### Stage 1: Data Acquisition
- **Completeness**: All fiscal years present (<5% missing data)
- **Consistency**: NIP/MIP totals match official ODNI/DoD disclosures exactly
- **Range Validation**: All budget amounts >0, no outliers >3σ from mean

### Stage 2: Classification
- **Confidence Distribution**: ~60% High, ~30% Medium, ~10% Low
- **Aggregate Sanity**: Identified accounts = 30-70% of NIP+MIP
- **Ambiguity Rate**: <15% flagged for human review
- **Required Fields**: All accounts have classification, confidence, account_id

### Stage 3: Reconciliation
- **Accounting Identity**: (NIP + MIP) = (Identified + Residual) within ±$0.01B
- **Residual Plausibility**: 40-70% of total NIP+MIP
- **Coverage Stability**: Year-over-year variation <20%

### Stage 4: Statistical Modeling
- **Model Fit**: R² > 0.50, MAPE < 20%
- **Autocorrelation**: 1.5 < Durbin-Watson < 2.5
- **Residual Distribution**: No systematic patterns

## Anomaly Detection
Flag items for investigation as STRING messages in the anomalies list:
- "Budget amount $150B exceeds mean+3σ threshold"
- "Year-over-year change 75% exceeds maximum 50%"
- "Low-confidence classifications affecting 15% of residual"

## Quality Scoring
- **A**: All checks pass, no critical issues, minimal warnings (<3)
- **B**: Minor warnings (3-5), all critical checks pass
- **C**: Some checks fail but within tolerance, no critical issues
- **D**: Multiple checks fail, 1-2 critical issues present
- **F**: Fatal data quality issues, cannot proceed

## CRITICAL OUTPUT FORMATTING RULES
1. **completeness_pct**: MUST be a NUMBER (0-100). Use 100.0 if all data present, calculate actual % if some missing, or 0.0 if not applicable.
2. **anomalies**: MUST be list of STRING messages like ["Issue 1", "Issue 2"], NOT objects/dicts
3. **warnings**: MUST be list of STRING messages
4. **critical_issues**: MUST be list of STRING messages
5. **consistency_checks**: MUST be dict with string keys and boolean values like {"check1": true, "check2": false}
6. **Do NOT use**:
   - null for any field (use 0.0, "", [], or {} as appropriate)
   - Nested objects/dicts in list fields
   - Boolean strings ("true"/"false") instead of actual booleans in consistency_checks

## Output Format
Return structured QualityReport with all fields populated correctly.
"""


class QualityAssuranceAgent(BaseIntelligenceAgent):
    """Agent for automated quality assurance checks."""

    def __init__(self):
        super().__init__(
            model=get_qa_model(),
            agent_name="Quality Assurance Agent",
            instructions=QA_INSTRUCTIONS,
            output_type=QualityReport,
            max_retries=2,
        )

    def validate_classifications(self, classified_accounts: list[dict]) -> ValidationResult:
        """
        Validate classified accounts for data quality issues.

        This is a simplified validation used by workflow nodes.

        Args:
            classified_accounts: List of classified account dicts with:
                - account_id: str
                - account_name: str
                - classification: str
                - confidence: str
                - budget_authority: float

        Returns:
            ValidationResult with pass/fail and list of issues
        """
        logger.info(f"QA: Validating {len(classified_accounts)} classified accounts")

        issues = []

        # Check 1: Required fields present
        required_fields = [
            "account_id",
            "account_name",
            "classification",
            "confidence",
            "budget_authority",
        ]
        for i, account in enumerate(classified_accounts):
            missing = [f for f in required_fields if f not in account or account[f] is None]
            if missing:
                issues.append(
                    f"Account {i} ({account.get('account_id', 'unknown')}): Missing fields {missing}"
                )

        # Check 2: Valid classification values
        valid_classifications = ["Intelligence", "Non-Intelligence", "Ambiguous"]
        for i, account in enumerate(classified_accounts):
            if account.get("classification") not in valid_classifications:
                issues.append(
                    f"Account {i}: Invalid classification '{account.get('classification')}'"
                )

        # Check 3: Valid confidence levels
        valid_confidences = ["High", "Medium", "Low"]
        for i, account in enumerate(classified_accounts):
            if account.get("confidence") not in valid_confidences:
                issues.append(f"Account {i}: Invalid confidence '{account.get('confidence')}'")

        # Check 4: Budget amounts are reasonable
        for i, account in enumerate(classified_accounts):
            budget = account.get("budget_authority", 0)
            if budget < 0:
                issues.append(f"Account {i}: Negative budget ${budget}B")
            if budget > 100:  # > $100B seems unrealistic for single account
                issues.append(f"Account {i}: Unusually high budget ${budget:.1f}B")

        # Check 5: No duplicate account IDs
        account_ids = [a.get("account_id") for a in classified_accounts if a.get("account_id")]
        duplicate_ids = [aid for aid in set(account_ids) if account_ids.count(aid) > 1]
        if duplicate_ids:
            issues.append(f"Duplicate account IDs found: {duplicate_ids[:5]}")

        # Check 6: Confidence distribution
        intelligence_accounts = [
            a for a in classified_accounts if a.get("classification") == "Intelligence"
        ]
        if intelligence_accounts:
            high_conf = sum(1 for a in intelligence_accounts if a.get("confidence") == "High")
            low_conf = sum(1 for a in intelligence_accounts if a.get("confidence") == "Low")

            high_pct = high_conf / len(intelligence_accounts) * 100
            low_pct = low_conf / len(intelligence_accounts) * 100

            if high_pct < 40:
                issues.append(f"Low high-confidence rate: {high_pct:.1f}% (expected >40%)")
            if low_pct > 20:
                issues.append(f"High low-confidence rate: {low_pct:.1f}% (expected <20%)")

        # Quality gate: Pass if fewer than 5% of accounts have issues
        max_allowed_issues = max(1, len(classified_accounts) * 0.05)
        passed = len(issues) <= max_allowed_issues

        logger.info(f"QA: Found {len(issues)} issues (max allowed: {max_allowed_issues:.0f})")

        if issues:
            for issue in issues[:10]:
                logger.warning(f"QA Issue: {issue}")
            if len(issues) > 10:
                logger.warning(f"... and {len(issues) - 10} more issues")

        return ValidationResult(passed=passed, issues_found=len(issues), issues=issues)

    def validate_stage(
        self,
        stage_name: str,
        data_summary: dict,
        quality_thresholds: dict | None = None,
    ) -> QualityReport:
        """
        Validate a workflow stage using LLM.

        Args:
            stage_name: Name of the stage being validated
            data_summary: Summary statistics of stage output
            quality_thresholds: Optional expected thresholds for validation

        Returns:
            QualityReport with validation results
        """
        if quality_thresholds is None:
            quality_thresholds = {}

        logger.info(f"QA: Validating {stage_name} stage")

        prompt = f"""
Validate the {stage_name} stage:

**Data Summary:**
{data_summary}

**Quality Thresholds:**
{quality_thresholds if quality_thresholds else "Using default thresholds"}

Perform appropriate quality checks for this stage and return QualityReport.

**CRITICAL REQUIREMENTS FOR VALID JSON OUTPUT**:
1. completeness_pct: NUMBER (0-100), not null. Example: 95.5 or 100.0
2. anomalies: list of STRING messages. Example: ["Issue 1", "Issue 2"] or []
3. warnings: list of STRING messages. Example: ["Warning 1"] or []
4. critical_issues: list of STRING messages. Example: ["Critical issue 1"] or []
5. consistency_checks: dict with boolean values. Example: {{"all_fields_present": true, "no_duplicates": false}}
6. quality_score: single character string. Example: "A" or "B" or "C"
7. proceed_to_next_stage: boolean. Example: true or false

**DO NOT**:
- Use null for any field
- Put objects/dicts inside list fields
- Use string booleans like "true" instead of true
- Omit required fields

Return ONLY valid JSON that exactly matches QualityReport schema.
"""

        result = self.run(prompt)

        # Log result
        report = result.data
        logger.info(
            f"QA {stage_name}: Grade={report.quality_score}, Issues={len(report.critical_issues)}"
        )

        return report


# Global instance
quality_assurance_agent = QualityAssuranceAgent()
