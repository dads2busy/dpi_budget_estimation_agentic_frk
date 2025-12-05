# workflow/state.py (CORRECTED)
"""
Workflow State Schema for Intelligence Budget Estimation.

Defines the LangGraph state structure used throughout the workflow.
Uses TypedDict with Annotated for list accumulation.
"""

from operator import add
from typing import Annotated, Any, NotRequired

from pydantic import BaseModel, Field
from typing_extensions import TypedDict


class BudgetAccount(BaseModel):
    """Individual budget account classification result."""

    account_id: str
    account_name: str
    fiscal_year: int
    agency_code: str
    budget_authority: float  # In billions
    classification: str  # Intelligence, Non-Intelligence, Ambiguous
    confidence: str  # High, Medium, Low
    classification_tiers: list[str]
    justification: str
    needs_human_review: bool = False


class ReconciliationResult(BaseModel):
    """Reconciliation calculation for a fiscal year."""

    fiscal_year: int
    nip_total: float
    mip_total: float
    total_disclosed: float = Field(default=0.0, description="NIP + MIP")
    identified_total: float = Field(default=0.0, description="Sum of identified accounts")
    deduplication_amount: float = Field(
        default=0.0, description="Amount removed for double-counting"
    )
    identified_deduplicated: float = Field(default=0.0, description="After removing duplicates")
    reprogramming_net: float = Field(default=0.0, description="Net effect of reprogramming")
    residual_black_budget: float
    coverage_ratio: float
    accounting_identity_check: float = Field(default=0.0, description="Should be ~0")
    quality_flags: list[str] = Field(default_factory=list)


class RegressionModel(BaseModel):
    """OLS regression model results."""

    r_squared: float = Field(description="R-squared value (0-1)")
    adjusted_r_squared: float = Field(default=0.0, description="Adjusted R-squared")
    mape: float = Field(description="Mean Absolute Percentage Error")
    durbin_watson: float = Field(description="Durbin-Watson statistic")
    coefficients: dict[str, float] = Field(description="Model coefficients")
    std_errors: dict[str, float] = Field(default_factory=dict, description="Standard errors")
    p_values: dict[str, float] = Field(default_factory=dict, description="P-values")
    f_statistic: float = Field(default=0.0, description="F-statistic")
    fitted_values: list[float] = Field(default_factory=list, description="Fitted values")
    residuals: list[float] = Field(default_factory=list, description="Model residuals")
    n_observations: int = Field(default=0, description="Number of observations")


class WorkflowState(TypedDict):
    """LangGraph state schema for Intelligence Budget Estimation workflow."""

    # FIXED: Change data_completeness to dict[str, Any] to support nested dicts
    data_completeness: dict[str, Any]  # ← FIXED: Was dict[str, float], now dict[str, Any]

    # Metadata
    fiscal_years: list[int]
    current_stage: str
    progress_pct: float

    # Data acquisition
    raw_data_files: list[str]
    raw_budget_accounts: list[dict]

    # Classification
    classified_accounts: list[dict]
    classification_confidence_dist: dict[str, int]
    ambiguous_accounts: list[dict]

    # QA
    qa_issues: list[str]

    # Reconciliation
    reconciliation_results: list[dict]

    # Statistical modeling
    regression_model: NotRequired[dict | None]
    model_summary: str
    final_estimates: dict[int, dict]

    # Quality gates
    quality_gates_passed: dict[str, bool]

    # Error tracking
    errors: list[str]
    warnings: list[str]

    # Metadata
    metadata: dict[str, Any]
