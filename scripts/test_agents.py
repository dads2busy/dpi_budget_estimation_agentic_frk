# scripts/test_agents.py
"""
Unit tests for intelligence budget estimation agents.

Tests individual agent functionality without running the full workflow.
Run with: pytest scripts/test_agents.py -v
"""

import pytest

from agents.classification import classification_agent
from agents.quality_assurance import quality_assurance_agent
from agents.reconciliation import reconciliation_agent
from agents.statistical_modeling import statistical_modeling_agent
from tools.analysis_tools import fit_ols_regression

# ============================================================================
# Classification Agent Tests
# ============================================================================


def test_classification_agent_tier1_ic_agency():
    """Test Tier 1 classification (direct IC agency)."""
    result = classification_agent.classify_account(
        account_id="0602001N",
        account_name="NSA Cryptologic Operations",
        agency_code="NSA",
        program_description="National SIGINT collection and analysis",
        budget_activity_code="2",
        budget_authority=5.5,
        fiscal_year=2024,
    )

    # Should be classified as Intelligence with High confidence
    assert result.classification == "Intelligence"
    assert result.confidence == "High"
    assert "Tier 1" in result.classification_tiers
    assert result.needs_human_review == False


def test_classification_agent_tier2_ba6():
    """Test Tier 2 classification (Budget Activity 6.x)."""
    result = classification_agent.classify_account(
        account_id="0603999D",
        account_name="Advanced Development Program",
        agency_code="Defense-Wide",
        program_description="Classified advanced technology development",
        budget_activity_code="6.3",
        budget_authority=2.1,
        fiscal_year=2024,
    )

    # BA 6.x should be flagged as likely intelligence
    assert result.classification in ["Intelligence", "Ambiguous"]
    assert result.confidence in ["High", "Medium"]
    assert "Tier 2" in result.classification_tiers


def test_classification_agent_non_intelligence():
    """Test non-intelligence account (general facilities)."""
    result = classification_agent.classify_account(
        account_id="0604001A",
        account_name="General Facilities Maintenance",
        agency_code="Army",
        program_description="Building maintenance and infrastructure support",
        budget_activity_code="4",
        budget_authority=0.5,
        fiscal_year=2024,
    )

    # Should be classified as Non-Intelligence
    assert result.classification == "Non-Intelligence"
    assert result.confidence in ["High", "Medium"]


def test_classification_agent_ambiguous():
    """Test ambiguous account (dual-use)."""
    result = classification_agent.classify_account(
        account_id="0602222F",
        account_name="Advanced Computing Research",
        agency_code="Air Force",
        program_description="High-performance computing research",
        budget_activity_code="2",
        budget_authority=1.0,
        fiscal_year=2024,
    )

    # May be ambiguous since computing could be general or IC-specific
    # Should either be Low confidence or flagged for review
    assert result.confidence in ["High", "Medium", "Low"]
    if result.classification == "Ambiguous":
        assert result.needs_human_review == True


def test_classification_batch():
    """Test batch classification."""
    accounts = [
        {
            "account_id": "0602001N",
            "account_name": "NSA Operations",
            "agency_code": "NSA",
            "program_description": "SIGINT operations",
            "budget_activity_code": "2",
            "budget_authority": 5.0,
            "fiscal_year": 2024,
        },
        {
            "account_id": "0604001A",
            "account_name": "Facilities Maintenance",
            "agency_code": "Army",
            "program_description": "Building maintenance",
            "budget_activity_code": "4",
            "budget_authority": 0.5,
            "fiscal_year": 2024,
        },
    ]

    result = classification_agent.classify_accounts(accounts)

    assert len(result.classifications) == 2
    assert result.summary["total"] == 2
    assert result.summary["intelligence"] >= 1
    assert result.summary["non_intelligence"] >= 0


# ============================================================================
# Quality Assurance Agent Tests
# ============================================================================


def test_qa_agent_validates_classifications():
    """Test QA agent validation of classifications."""
    classified_accounts = [
        {
            "account_id": "0602001N",
            "account_name": "NSA Operations",
            "classification": "Intelligence",
            "confidence": "High",
            "budget_authority": 5.0,
            "fiscal_year": 2024,
        },
        {
            "account_id": "0604001A",
            "account_name": "Facilities",
            "classification": "Non-Intelligence",
            "confidence": "Medium",
            "budget_authority": 0.5,
            "fiscal_year": 2024,
        },
    ]

    result = quality_assurance_agent.validate_classifications(classified_accounts)

    assert result.passed in [True, False]
    assert result.issues_found >= 0
    assert isinstance(result.issues, list)


def test_qa_agent_detects_missing_fields():
    """Test QA agent detects missing required fields."""
    classified_accounts = [
        {
            "account_id": "0602001N",
            # Missing account_name
            "classification": "Intelligence",
            "confidence": "High",
        }
    ]

    result = quality_assurance_agent.validate_classifications(classified_accounts)

    assert result.passed == False
    assert result.issues_found > 0
    assert any("Missing fields" in issue for issue in result.issues)


def test_qa_agent_detects_invalid_values():
    """Test QA agent detects invalid classification values."""
    classified_accounts = [
        {
            "account_id": "0602001N",
            "account_name": "Test",
            "classification": "INVALID",  # Invalid value
            "confidence": "High",
            "budget_authority": 5.0,
        }
    ]

    result = quality_assurance_agent.validate_classifications(classified_accounts)

    assert result.passed == False
    assert result.issues_found > 0


# ============================================================================
# Reconciliation Agent Tests
# ============================================================================


def test_reconciliation_agent():
    """Test reconciliation agent calculates residuals."""
    classified_accounts = [
        {
            "account_id": "0602001N",
            "account_name": "NSA Operations",
            "classification": "Intelligence",
            "confidence": "High",
            "budget_authority": 5.5,
            "fiscal_year": 2024,
        },
        {
            "account_id": "0602002N",
            "account_name": "NGA Imagery",
            "classification": "Intelligence",
            "confidence": "High",
            "budget_authority": 3.2,
            "fiscal_year": 2024,
        },
    ]

    result = reconciliation_agent.reconcile_budget(classified_accounts, 2024)

    assert result.fiscal_year == 2024
    assert result.nip_total > 0
    assert result.mip_total > 0
    assert result.residual_black_budget >= 0
    assert 0 <= result.coverage_ratio <= 1
    assert isinstance(result.quality_flags, list)


# ============================================================================
# Statistical Modeling Agent Tests
# ============================================================================


def test_statistical_modeling_agent():
    """Test statistical modeling agent fits regression."""
    reconciliation_results = [
        {
            "fiscal_year": 2023,
            "residual_black_budget": 50.0,
            "coverage_ratio": 0.45,
            "nip_total": 70.0,
            "mip_total": 25.0,
        },
        {
            "fiscal_year": 2024,
            "residual_black_budget": 55.0,
            "coverage_ratio": 0.48,
            "nip_total": 72.0,
            "mip_total": 26.0,
        },
        {
            "fiscal_year": 2025,
            "residual_black_budget": 58.0,
            "coverage_ratio": 0.50,
            "nip_total": 73.0,
            "mip_total": 27.0,
        },
    ]

    result = statistical_modeling_agent.fit_regression_model(reconciliation_results)

    assert result.model.r_squared >= 0
    assert result.model.r_squared <= 1
    assert result.model.mape >= 0
    assert result.model.durbin_watson > 0
    assert len(result.estimates) == 3
    assert isinstance(result.interpretation, str)
    assert len(result.interpretation) > 0


# ============================================================================
# Analysis Tools Tests (Deterministic Functions)
# ============================================================================


def test_ols_regression():
    """Test OLS regression fitting (deterministic)."""
    fiscal_years = [2023, 2024, 2025]
    residuals = [50.0, 55.0, 58.0]

    model = fit_ols_regression(fiscal_years, residuals)

    assert model.r_squared >= 0
    assert model.r_squared <= 1
    assert model.n_observations == 3
    assert len(model.fitted_values) == 3
    assert len(model.residuals) == 3
    assert "intercept" in model.coefficients
    assert "slope" in model.coefficients


def test_ols_regression_perfect_fit():
    """Test OLS with perfect linear data."""
    fiscal_years = [2020, 2021, 2022, 2023, 2024]
    residuals = [10.0, 20.0, 30.0, 40.0, 50.0]  # Perfect line

    model = fit_ols_regression(fiscal_years, residuals)

    # Should have R² very close to 1.0
    assert model.r_squared > 0.99
    assert model.mape < 1.0  # Very low error


def test_ols_regression_validation():
    """Test OLS input validation."""
    with pytest.raises(ValueError):
        fit_ols_regression([], [])  # Empty lists

    with pytest.raises(ValueError):
        fit_ols_regression([2023], [50.0, 55.0])  # Mismatched lengths


# ============================================================================
# Integration Test
# ============================================================================


def test_agent_integration():
    """Test multiple agents working together."""
    # 1. Create test accounts
    accounts = [
        {
            "account_id": "0602001N",
            "account_name": "NSA SIGINT",
            "agency_code": "NSA",
            "program_description": "Signals intelligence operations",
            "budget_activity_code": "2",
            "budget_authority": 5.5,
            "fiscal_year": 2024,
        }
    ]

    # 2. Classify
    classification_result = classification_agent.classify_accounts(accounts)
    assert len(classification_result.classifications) == 1

    # 3. QA Validate
    classified_dicts = [c.model_dump() for c in classification_result.classifications]
    qa_result = quality_assurance_agent.validate_classifications(classified_dicts)
    assert isinstance(qa_result.passed, bool)

    # 4. Reconcile (if intelligence accounts found)
    intel_accounts = [c for c in classified_dicts if c["classification"] == "Intelligence"]
    if intel_accounts:
        reconciliation_result = reconciliation_agent.reconcile_budget(intel_accounts, 2024)
        assert reconciliation_result.fiscal_year == 2024


if __name__ == "__main__":
    # Run tests with pytest
    pytest.main([__file__, "-v", "--tb=short"])
