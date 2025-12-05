# tools/analysis_tools.py
"""
Statistical analysis tools for regression modeling.

These are deterministic mathematical functions (no LLM calls).
Pure functions for testability and reusability.
"""

import numpy as np
from pydantic import BaseModel, Field

from config import logger


class RegressionModel(BaseModel):
    """OLS regression model results."""

    r_squared: float = Field(description="R-squared value (0-1)")
    mape: float = Field(description="Mean Absolute Percentage Error")
    durbin_watson: float = Field(description="Durbin-Watson statistic")
    coefficients: dict[str, float] = Field(description="Model coefficients")
    fitted_values: list[float] = Field(description="Fitted values")
    residuals: list[float] = Field(description="Model residuals")
    n_observations: int = Field(description="Number of data points")


def fit_ols_regression(fiscal_years: list[int], residuals: list[float]) -> RegressionModel:
    """
    Fit ordinary least squares regression.

    Model: residual = β₀ + β₁ * (year - year_center) + ε

    Args:
        fiscal_years: List of fiscal years
        residuals: List of residual black budget estimates (in billions)

    Returns:
        RegressionModel with fitted parameters and diagnostics

    Raises:
        ValueError: If input lists are empty or different lengths
    """
    if not fiscal_years or not residuals:
        raise ValueError("Input lists cannot be empty")

    if len(fiscal_years) != len(residuals):
        raise ValueError("Fiscal years and residuals must have same length")

    logger.info(f"Fitting OLS regression with {len(fiscal_years)} observations")

    # Convert to numpy arrays
    X = np.array(fiscal_years, dtype=float)
    y = np.array(residuals, dtype=float)

    # Center years for numerical stability
    year_center = X.mean()
    X_centered = X - year_center

    # Design matrix [1, X_centered]
    X_design = np.column_stack([np.ones(len(X_centered)), X_centered])

    # OLS solution: β = (X'X)⁻¹X'y
    beta = np.linalg.lstsq(X_design, y, rcond=None)[0]
    intercept, slope = beta

    # Fitted values and residuals
    y_fitted = X_design @ beta
    resid = y - y_fitted

    # R-squared
    ss_res = np.sum(resid**2)
    ss_tot = np.sum((y - y.mean()) ** 2)
    r_squared = 1 - (ss_res / ss_tot) if ss_tot > 0 else 0.0

    # MAPE (Mean Absolute Percentage Error)
    mape = np.mean(np.abs(resid / y)) * 100 if np.all(y != 0) else 0.0

    # Durbin-Watson statistic
    durbin_watson = np.sum(np.diff(resid) ** 2) / ss_res if ss_res > 0 else 2.0

    logger.info(f"OLS Results: R²={r_squared:.3f}, MAPE={mape:.1f}%, DW={durbin_watson:.2f}")
    logger.info(f"Coefficients: intercept={intercept:.2f}, slope={slope:.3f}")

    return RegressionModel(
        r_squared=float(r_squared),
        mape=float(mape),
        durbin_watson=float(durbin_watson),
        coefficients={
            "intercept": float(intercept),
            "slope": float(slope),
            "year_center": float(year_center),
        },
        fitted_values=y_fitted.tolist(),
        residuals=resid.tolist(),
        n_observations=len(X),
    )


def calculate_diagnostics(model: RegressionModel) -> dict[str, any]:
    """
    Calculate additional diagnostic statistics.

    Args:
        model: Fitted RegressionModel

    Returns:
        Dict with diagnostic statistics for interpretation
    """
    residuals = np.array(model.residuals)

    return {
        "r_squared": model.r_squared,
        "mape": model.mape,
        "durbin_watson": model.durbin_watson,
        "n_observations": model.n_observations,
        "mean_residual": float(np.mean(residuals)),
        "std_residual": float(np.std(residuals)),
        "max_residual": float(np.max(np.abs(residuals))),
        "min_residual": float(np.min(residuals)),
        "max_abs_residual": float(np.max(np.abs(residuals))),
        "coefficients": model.coefficients,
        "trend": "increasing" if model.coefficients["slope"] > 0 else "decreasing",
    }


def forecast_residual(model: RegressionModel, target_year: int) -> float:
    """
    Forecast residual for a target fiscal year.

    Args:
        model: Fitted RegressionModel
        target_year: Fiscal year to forecast

    Returns:
        Forecasted residual black budget (billions)
    """
    intercept = model.coefficients["intercept"]
    slope = model.coefficients["slope"]
    year_center = model.coefficients["year_center"]

    # Apply linear model
    forecast = intercept + slope * (target_year - year_center)

    logger.info(f"Forecast for FY{target_year}: ${forecast:.1f}B")

    return float(forecast)


def calculate_confidence_interval(
    model: RegressionModel, target_year: int, confidence_level: float = 0.95
) -> tuple[float, float]:
    """
    Calculate confidence interval for forecast.

    Args:
        model: Fitted RegressionModel
        target_year: Fiscal year to forecast
        confidence_level: Confidence level (default 0.95 for 95% CI)

    Returns:
        Tuple of (lower_bound, upper_bound)
    """
    from scipy import stats

    # Point forecast
    forecast = forecast_residual(model, target_year)

    # Standard error of residuals
    residuals = np.array(model.residuals)
    se = np.std(residuals, ddof=2)  # ddof=2 for simple linear regression

    # t-value for confidence interval
    df = model.n_observations - 2
    t_value = stats.t.ppf((1 + confidence_level) / 2, df)

    # Confidence interval
    margin = t_value * se
    lower = forecast - margin
    upper = forecast + margin

    return (float(lower), float(upper))
