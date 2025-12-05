# agents/statistical_modeling.py
"""
Statistical Modeling Agent - Interprets regression results using LLM.

The actual regression math is in tools/analysis_tools.py.
This agent focuses on LLM-based interpretation only.
"""

from pydantic import BaseModel, Field

from agents.base_agent import BaseIntelligenceAgent
from config import logger
from config.model_config import get_statistical_model
from tools.analysis_tools import (
    RegressionModel,
    calculate_diagnostics,
    fit_ols_regression,
    forecast_residual,
)


class ModelingSummary(BaseModel):
    """Plain-English summary of model results."""

    description: str = Field(description="Plain-English summary of model results and caveats")


class RegressionResult(BaseModel):
    """Complete regression modeling result."""

    model: RegressionModel = Field(description="Statistical model details")
    interpretation: str = Field(description="Plain-English interpretation")
    estimates: dict[int, dict[str, float]] = Field(description="Final estimates by fiscal year")


STAT_MODELING_INSTRUCTIONS = """
Summarize OLS regression results for technical stakeholders.

Your summary should:
1. Explain the model's purpose (predicting black budget residuals over time)
2. Highlight key diagnostics (R², MAPE, Durbin-Watson)
3. Assess model fit and reliability
4. Interpret the trend (increasing/decreasing residuals)
5. Note limitations and caveats (sample size, linearity assumptions)
6. Keep it concise (3-5 sentences)

Be precise and accessible to policy analysts and researchers.
"""


class StatisticalModelingAgent(BaseIntelligenceAgent):
    """Agent for interpreting statistical model results."""

    def __init__(self):
        super().__init__(
            model=get_statistical_model(),
            agent_name="Statistical Modeling Agent",
            instructions=STAT_MODELING_INSTRUCTIONS,
            output_type=ModelingSummary,
            max_retries=2,
        )

    def fit_regression_model(self, reconciliation_results: list[dict]) -> RegressionResult:
        """
        Fit OLS regression and generate interpretation.

        Args:
            reconciliation_results: List of reconciliation dicts with:
                - fiscal_year: int
                - residual_black_budget: float
                - coverage_ratio: float

        Returns:
            RegressionResult with model, interpretation, and estimates

        Raises:
            ValueError: If reconciliation_results is empty or malformed
        """
        if not reconciliation_results:
            raise ValueError("reconciliation_results cannot be empty")

        logger.info("Statistical modeling: Fitting regression and generating interpretation")

        # Extract data
        fiscal_years = [r["fiscal_year"] for r in reconciliation_results]
        residuals = [r["residual_black_budget"] for r in reconciliation_results]

        logger.info(f"Fiscal years: {fiscal_years}")
        logger.info(f"Residuals: {[f'${r:.1f}B' for r in residuals]}")

        # Use deterministic regression tool (no LLM)
        model = fit_ols_regression(fiscal_years, residuals)

        # Generate LLM interpretation
        diagnostics = calculate_diagnostics(model)
        diagnostics["fiscal_years"] = fiscal_years
        diagnostics["residual_range"] = f"${min(residuals):.1f}B - ${max(residuals):.1f}B"

        interpretation = self.summarize(diagnostics).description

        # Create estimates dict
        estimates = {}
        for i, fy in enumerate(fiscal_years):
            estimates[int(fy)] = {
                "residual_estimate": float(residuals[i]),
                "model_fitted_value": float(model.fitted_values[i]),
                "model_error": float(model.residuals[i]),
                "coverage_ratio": float(reconciliation_results[i].get("coverage_ratio", 0)),
            }

        logger.info("Statistical modeling complete")

        return RegressionResult(
            model=model,
            interpretation=interpretation,
            estimates=estimates,
        )

    def summarize(self, diagnostics: dict) -> ModelingSummary:
        """
        Generate plain-English summary using LLM.

        Args:
            diagnostics: Dict with model diagnostics

        Returns:
            ModelingSummary with description
        """
        prompt = f"""
Summarize these OLS regression diagnostics for stakeholders:

Diagnostics:
- R²: {diagnostics["r_squared"]:.3f}
- MAPE: {diagnostics["mape"]:.1f}%
- Durbin-Watson: {diagnostics["durbin_watson"]:.2f}
- Sample size: {diagnostics["n_observations"]} observations
- Fiscal years: {diagnostics.get("fiscal_years", [])}
- Residual range: {diagnostics.get("residual_range", "N/A")}
- Trend: {diagnostics.get("trend", "unknown")}
- Coefficients: {diagnostics["coefficients"]}

Provide a concise, technical summary (3-5 sentences) that:
1. Explains what the model shows
2. Assesses model quality
3. Notes key limitations

Return as ModelingSummary.
"""
        result = self.run(prompt)
        return result.data


# Global instance
statistical_modeling_agent = StatisticalModelingAgent()
