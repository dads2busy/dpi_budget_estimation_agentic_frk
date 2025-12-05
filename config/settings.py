# config/settings.py
"""
Configuration settings for Intelligence Budget Estimation system.

Uses Pydantic Settings for environment variable support and validation.
Configuration can be overridden via .env file.
"""

from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """
    Application settings with environment variable support.

    Settings can be configured via:
    1. Environment variables (highest priority)
    2. .env file in project root
    3. Default values (lowest priority)

    Example .env file:
        OLLAMA_BASE_URL=http://localhost:11434/v1
        CLASSIFICATION_MODEL=qwen2.5:72b
        LOG_LEVEL=DEBUG
    """

    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", case_sensitive=False, extra="ignore"
    )

    # ========================================================================
    # Project Metadata
    # ========================================================================

    project_name: str = "Intelligence Budget Estimation"
    version: str = "0.1.0"
    description: str = "Multi-agent workflow for estimating U.S. intelligence black budget programs"

    # ========================================================================
    # Ollama Configuration
    # ========================================================================

    ollama_base_url: str = "http://localhost:11434"
    ollama_api_key: str | None = None  # Optional, usually not needed for local Ollama
    ollama_timeout: int = 300  # 5 minutes

    # ========================================================================
    # Model Selection (Ollama model names)
    # ========================================================================

    # Classification: Large model for complex semantic reasoning
    classification_model: str = "qwen2.5:72b"

    # Data Acquisition: Code-optimized model for structured data extraction
    data_acquisition_model: str = "qwen2.5-coder:32b"

    # Quality Assurance: Fast, efficient model for validation checks
    qa_model: str = "glm4:9b"

    # Reconciliation: Large model for complex accounting logic
    reconciliation_model: str = "qwen2.5:72b"

    # Statistical: Large model for translating technical stats to plain English
    statistical_model: str = "qwen2.5:72b"

    # ========================================================================
    # Data Source URLs
    # ========================================================================

    # ODNI (Office of the Director of National Intelligence)
    odni_base_url: str = "https://www.dni.gov"
    odni_budget_page: str = "https://www.dni.gov/index.php/what-we-do/ic-budget"

    # DoD Comptroller (Budget materials)
    # CORRECTED: Use war.gov subdomain
    dod_comptroller_url: str = "https://comptroller.war.gov"
    dod_budget_materials_base: str = "https://comptroller.war.gov/Budget-Materials"

    # OMB (Office of Management and Budget)
    omb_historical_url: str = "https://www.whitehouse.gov/omb/historical-tables"

    # SEC (Securities and Exchange Commission) - for 10-K filings
    sec_edgar_url: str = "https://www.sec.gov/cgi-bin/browse-edgar"

    # ========================================================================
    # Download Settings
    # ========================================================================

    download_timeout_seconds: int = 60
    max_download_retries: int = 3
    download_chunk_size: int = 8192  # bytes
    user_agent: str = "Mozilla/5.0 (Intelligence Budget Estimation Bot)"

    # ========================================================================
    # Workflow Configuration
    # ========================================================================

    fiscal_years: list[int] = [2019, 2020, 2021, 2022, 2023, 2024, 2025]

    # Agent retry settings
    max_retries: int = 3
    retry_delay_seconds: float = 1.0

    # Timeout for agent operations
    timeout_seconds: int = 300  # 5 minutes per agent call

    # Checkpoint database
    checkpoint_db_path: Path = Path("checkpoints/workflow.db")

    # ========================================================================
    # Quality Thresholds
    # ========================================================================

    # Data Acquisition
    min_data_completeness: float = 0.95  # 95% of expected data must be present
    min_accounts_per_year: int = 100  # Minimum accounts per fiscal year
    max_missing_rate: float = 0.05  # Maximum 5% missing data

    # Classification
    min_classification_confidence: float = 0.70  # 70% must be High or Medium confidence
    max_ambiguous_rate: float = 0.15  # Maximum 15% flagged for human review

    # Reconciliation
    min_coverage_ratio: float = 0.30  # Identified accounts should be 30-70% of total
    max_coverage_ratio: float = 0.70
    min_residual_plausibility: float = 0.40  # Residual should be 40-70% of total
    max_residual_plausibility: float = 0.70
    accounting_tolerance: float = 0.01  # ±$0.01B for accounting identity

    # Statistical Modeling
    min_r_squared: float = 0.50  # Minimum R² for regression model
    max_mape: float = 20.0  # Maximum MAPE (%) for predictions
    min_durbin_watson: float = 1.5  # Durbin-Watson range for autocorrelation
    max_durbin_watson: float = 2.5
    min_sample_size: int = 3  # Minimum fiscal years for regression

    # ========================================================================
    # File Paths
    # ========================================================================

    # Base directories
    base_dir: Path = Path(__file__).parent.parent
    data_dir: Path = base_dir / "data"

    # Data subdirectories
    raw_data_dir: Path = data_dir / "raw"
    processed_data_dir: Path = data_dir / "processed"
    outputs_dir: Path = data_dir / "outputs"

    # Logs
    logs_dir: Path = base_dir / "logs"
    log_file: Path = logs_dir / "workflow.log"

    # Checkpoints
    checkpoints_dir: Path = base_dir / "checkpoints"

    # ========================================================================
    # Logging Configuration
    # ========================================================================

    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    log_format: str = "<green>{time:YYYY-MM-DD HH:mm:ss}</green> | <level>{level: <8}</level> | <cyan>{name}</cyan>:<cyan>{function}</cyan>:<cyan>{line}</cyan> - <level>{message}</level>"
    log_rotation: str = "100 MB"  # Rotate log file at 100MB
    log_retention: str = "30 days"  # Keep logs for 30 days
    log_compression: str = "zip"  # Compress rotated logs

    # ========================================================================
    # LangSmith Integration (optional)
    # ========================================================================

    langchain_tracing_v2: bool = False
    langchain_api_key: str | None = None
    langchain_project: str = "intelligence-budget-estimation"
    langchain_endpoint: str = "https://api.smith.langchain.com"

    # ========================================================================
    # Classification Tier Weights
    # ========================================================================

    # Tier 1: IC Agency Attribution
    tier1_agencies: list[str] = [
        "CIA",
        "NSA",
        "NGA",
        "NRO",
        "DIA",
        "ODNI",
        "INSCOM",
        "MCIA",
        "ONI",
        "25th Air Force",
        "16th Air Force",
    ]
    tier1_confidence: Literal["High", "Medium", "Low"] = "High"

    # Tier 2: Budget Activity Codes
    tier2_classified_ba_codes: list[str] = ["6.1", "6.2", "6.3", "6.4", "6.5", "6.6", "6.7"]
    tier2_confidence: Literal["High", "Medium", "Low"] = "Medium"

    # Tier 3: Semantic Keywords
    tier3_keywords: list[str] = [
        "intelligence",
        "reconnaissance",
        "surveillance",
        "SIGINT",
        "GEOINT",
        "HUMINT",
        "MASINT",
        "OSINT",
        "classified",
        "special operations",
        "cyber operations",
        "cryptologic",
        "imagery",
        "counterintelligence",
    ]
    tier3_confidence: Literal["High", "Medium", "Low"] = "Medium"

    # Tier 4: LLM Reasoning
    tier4_confidence: Literal["High", "Medium", "Low"] = "Low"

    # ========================================================================
    # Reconciliation Settings
    # ========================================================================

    # Deduplication rules
    deduplication_enabled: bool = True
    check_nip_mip_overlap: bool = True
    check_reimbursable_agreements: bool = True
    check_transfer_accounts: bool = True

    # Reprogramming adjustments
    include_reprogramming: bool = True  # Include DD-1415 fund transfers
    reprogramming_threshold: float = 1.0  # Only include transfers > $1B

    # ========================================================================
    # Statistical Modeling Settings
    # ========================================================================

    # Regression predictors
    use_defense_budget: bool = True
    use_threat_index: bool = True
    use_gdp: bool = False  # Optional predictor
    use_inflation_adjusted: bool = False  # Optional adjustment

    # Confidence intervals
    ci_lower_pct: float = 0.85  # 85% of point estimate
    ci_upper_pct: float = 1.15  # 115% of point estimate

    # ========================================================================
    # Human-in-the-Loop Settings
    # ========================================================================

    enable_human_review: bool = True
    auto_approve_high_confidence: bool = True
    require_review_for_low_confidence: bool = True
    ambiguous_threshold: float = 0.60  # Flag if confidence < 60%

    # ========================================================================
    # Export Settings
    # ========================================================================

    export_json: bool = True
    export_csv: bool = True
    export_excel: bool = False
    export_pdf: bool = False

    include_metadata: bool = True
    include_quality_gates: bool = True
    include_classification_details: bool = True

    # ========================================================================
    # Performance Settings
    # ========================================================================

    parallel_classification: bool = False  # Future: parallel account classification
    batch_size: int = 100  # Accounts to process in one batch
    cache_classifications: bool = True  # Cache classification results
    cache_ttl_days: int = 30  # Cache time-to-live

    # ========================================================================
    # Validation & Initialization
    # ========================================================================

    def __init__(self, **data):
        """Initialize settings and create required directories."""
        super().__init__(**data)
        self._create_directories()

    def _create_directories(self) -> None:
        """Create required directories if they don't exist."""
        directories = [
            self.raw_data_dir,
            self.processed_data_dir,
            self.outputs_dir,
            self.logs_dir,
            self.checkpoints_dir,
        ]

        for directory in directories:
            directory.mkdir(parents=True, exist_ok=True)

    # ========================================================================
    # Helper Methods
    # ========================================================================

    def get_r1_url(self, fiscal_year: int, file_type: str = "xlsx") -> str:
        """
        Generate DoD R-1 download URL for a fiscal year.

        Args:
            fiscal_year: Fiscal year (e.g., 2025)
            file_type: File type ('xlsx', 'xls', or 'pdf')

        Returns:
            Full URL to R-1 document
        """
        return (
            f"{self.dod_comptroller_url}/Portals/45/Documents/defbudget/"
            f"FY{fiscal_year}/FY{fiscal_year}_r1.{file_type}"
        )

    def get_odni_url(self, fiscal_year: int, disclosure_type: str = "appropriated") -> str:
        """
        Generate ODNI budget disclosure URL.

        Args:
            fiscal_year: Fiscal year (e.g., 2025)
            disclosure_type: 'appropriated' or 'request'

        Returns:
            URL to ODNI disclosure page
        """
        # ODNI URLs vary by year, return base URL
        return f"{self.odni_base_url}/index.php/newsroom/press-releases"

    def is_classified_ba_code(self, ba_code: str) -> bool:
        """Check if Budget Activity code indicates classified program."""
        return ba_code in self.tier2_classified_ba_codes or ba_code.startswith("6.")

    def is_ic_agency(self, agency_code: str) -> bool:
        """Check if agency is part of Intelligence Community."""
        return any(ic in agency_code.upper() for ic in self.tier1_agencies)

    def validate_fiscal_year(self, fiscal_year: int) -> bool:
        """Validate that fiscal year is in expected range."""
        return fiscal_year in self.fiscal_years

    # ========================================================================
    # Display Methods
    # ========================================================================

    def display_summary(self) -> str:
        """Generate human-readable summary of current settings."""
        return f"""
Intelligence Budget Estimation System - Configuration Summary
═══════════════════════════════════════════════════════════════

Project: {self.project_name} v{self.version}
Fiscal Years: {min(self.fiscal_years)}-{max(self.fiscal_years)} ({len(self.fiscal_years)} years)

Models:
  Classification:     {self.classification_model}
  Data Acquisition:   {self.data_acquisition_model}
  Quality Assurance:  {self.qa_model}
  Reconciliation:     {self.reconciliation_model}
  Statistical:        {self.statistical_model}

Ollama:
  Base URL:           {self.ollama_base_url}
  Timeout:            {self.ollama_timeout}s

Data Sources:
  ODNI:               {self.odni_base_url}
  DoD Comptroller:    {self.dod_comptroller_url}
  OMB:                {self.omb_historical_url}

Quality Thresholds:
  Data Completeness:  {self.min_data_completeness * 100:.0f}%
  Classification:     {self.min_classification_confidence * 100:.0f}% High+Medium
  Reconciliation:     {self.min_coverage_ratio * 100:.0f}-{self.max_coverage_ratio * 100:.0f}% coverage
  Model R²:           ≥{self.min_r_squared:.2f}
  Model MAPE:         ≤{self.max_mape:.0f}%

Directories:
  Raw Data:           {self.raw_data_dir}
  Outputs:            {self.outputs_dir}
  Logs:               {self.logs_dir}
  Checkpoints:        {self.checkpoints_dir}

Logging:
  Level:              {self.log_level}
  File:               {self.log_file}
  Rotation:           {self.log_rotation}

═══════════════════════════════════════════════════════════════
"""


# ============================================================================
# Global Settings Instance
# ============================================================================

# Create a single global instance
settings = Settings()

# Display summary on import (only in non-production)
if settings.log_level == "DEBUG":
    print(settings.display_summary())
