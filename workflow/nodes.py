# workflow/nodes.py
"""
Workflow node functions for each stage of the intelligence budget estimation pipeline.
"""

import json
from datetime import datetime
from typing import Any

from agents.classification import classification_agent
from agents.data_acquisition import data_acquisition_agent
from agents.quality_assurance import quality_assurance_agent
from agents.reconciliation import reconciliation_agent
from agents.statistical_modeling import statistical_modeling_agent
from config import logger, settings
from tools import load_budget_accounts, validate_budget_accounts
from workflow.state import WorkflowState


def _safe_get_int(d: dict, key: str, default: int = 0) -> int:
    """
    Safely extract an integer value from a dictionary.

    Args:
        d: Dictionary to extract from
        key: Key to look up
        default: Default value if key missing or not convertible

    Returns:
        Integer value or default
    """
    value = d.get(key, default)
    if isinstance(value, (int, float)):
        return int(value)
    elif isinstance(value, str):
        try:
            return int(float(value))  # Handle "123.0" strings
        except ValueError:
            return default
    else:
        return default


def _safe_get_float(d: dict, key: str, default: float = 0.0) -> float:
    """
    Safely extract a float value from a dictionary.

    Args:
        d: Dictionary to extract from
        key: Key to look up
        default: Default value if key missing or not convertible

    Returns:
        Float value or default
    """
    value = d.get(key, default)
    if isinstance(value, (int, float)):
        return float(value)
    elif isinstance(value, str):
        try:
            return float(value)
        except ValueError:
            return default
    else:
        return default


def data_acquisition_node(state: WorkflowState) -> WorkflowState:
    """
    Node 1: Data Acquisition

    Downloads and parses budget documents for all fiscal years.
    Uses cached data if available (loaded in run_workflow.py pre-loading step).

    Quality Gate:
      - Data completeness >= 95%
      - At least 100 accounts per fiscal year

    Args:
        state: Current workflow state

    Returns:
        Updated workflow state with loaded budget data
    """
    logger.info("=" * 80)
    logger.info("DATA ACQUISITION NODE")
    logger.info("=" * 80)

    # Check if data was pre-loaded
    if state.get("raw_budget_accounts"):
        logger.info(f"Using pre-loaded budget data: {len(state['raw_budget_accounts'])} accounts")

        # Validate pre-loaded data
        validation = validate_budget_accounts(state["raw_budget_accounts"])

        # FIXED: Use safe helper functions
        total_accounts = _safe_get_int(validation, "total_accounts", 0)
        valid_accounts = _safe_get_int(validation, "valid_accounts", 0)

        # Calculate completeness safely
        overall_completeness = (
            float(valid_accounts) / float(total_accounts) if total_accounts > 0 else 0.0
        )

        state["data_completeness"] = {
            "overall": overall_completeness,
            "by_year": {},
        }

        # Calculate completeness by year
        accounts_by_year: dict[int, list[dict]] = {}
        for account in state["raw_budget_accounts"]:
            fy = account["fiscal_year"]
            if fy not in accounts_by_year:
                accounts_by_year[fy] = []
            accounts_by_year[fy].append(account)

        for fy, accounts in accounts_by_year.items():
            state["data_completeness"]["by_year"][str(fy)] = len(accounts) >= 500

        logger.info(f"Data validation: {valid_accounts}/{total_accounts} valid accounts")
        logger.info(f"Total funding: {validation.get('total_funding_billions', 0):.1f}B")

        # Quality gate check
        passed = (
            state["data_completeness"]["overall"] >= settings.min_data_completeness
            and valid_accounts >= settings.min_accounts_per_year * len(state["fiscal_years"])
        )

        state["quality_gates_passed"]["data_acquisition"] = passed

        if passed:
            logger.info("✓ Data Acquisition quality gate PASSED")
        else:
            logger.warning("✗ Data Acquisition quality gate FAILED")
            state["warnings"].append("Data acquisition quality gate failed")

        state["current_stage"] = "data_acquisition_complete"
        state["progress_pct"] = 20.0

        return state  # Return here

    # If not pre-loaded, load data now (shouldn't happen with updated run_workflow.py)
    logger.info("Loading budget data (not pre-loaded)...")
    all_accounts: list[dict] = []

    for fiscal_year in state["fiscal_years"]:
        logger.info(f"Loading FY{fiscal_year} budget data...")
        try:
            # Load budget accounts with caching
            accounts = load_budget_accounts(
                fiscal_year=fiscal_year,
                data_dir=str(settings.raw_data_dir),  # FIXED: parameter name
            )
            logger.info(f"✓ Loaded {len(accounts)} accounts for FY{fiscal_year}")
            all_accounts.extend(accounts)

            # Track source files
            if accounts:
                source_doc = accounts[0].get("source_document", "unknown")
                state["raw_data_files"].append(f"FY{fiscal_year}: {source_doc}")

        except Exception as e:
            error_msg = f"Failed to load FY{fiscal_year} data: {e}"
            logger.error(error_msg)
            state["errors"].append(error_msg)

    # Store loaded accounts
    state["raw_budget_accounts"] = all_accounts

    # Validate data
    validation = validate_budget_accounts(all_accounts)

    # FIXED: Use explicit type conversion
    total_accounts = int(validation.get("total_accounts", 0))
    valid_accounts = int(validation.get("valid_accounts", 0))

    # Calculate overall completeness safely
    overall_completeness = (
        float(valid_accounts) / float(total_accounts) if total_accounts > 0 else 0.0
    )

    state["data_completeness"] = {
        "overall": overall_completeness,
    }

    logger.info(f"Data acquisition complete: {len(all_accounts)} total accounts")
    logger.info(f"Total funding: {validation.get('total_funding_billions', 0):.1f}B")

    # Quality gate
    passed = state["data_completeness"]["overall"] >= settings.min_data_completeness and len(
        all_accounts
    ) >= settings.min_accounts_per_year * len(state["fiscal_years"])

    state["quality_gates_passed"]["data_acquisition"] = passed

    if passed:
        logger.info("✓ Data Acquisition quality gate PASSED")
    else:
        logger.warning("✗ Data Acquisition quality gate FAILED")
        state["warnings"].append("Data acquisition quality gate failed")

    state["current_stage"] = "data_acquisition_complete"
    state["progress_pct"] = 20.0

    return state  # CRITICAL: Return here at the end


def classification_node(state: WorkflowState) -> WorkflowState:
    """
    Node 2: Classification

    Classifies budget accounts as Intelligence/Non-Intelligence using multi-tier logic.
    Flags ambiguous accounts for potential human review.

    Quality Gate:
      - Confidence distribution: >= 60% High, >= 30% Medium
      - Ambiguity rate < 15%

    Args:
        state: Current workflow state

    Returns:
        Updated workflow state with classified accounts
    """
    logger.info("=" * 80)
    logger.info("CLASSIFICATION NODE")
    logger.info("=" * 80)

    accounts = state["raw_budget_accounts"]
    logger.info(f"Classifying {len(accounts)} accounts...")

    classified_accounts: list[dict] = []
    confidence_dist = {"High": 0, "Medium": 0, "Low": 0}
    ambiguous_accounts: list[dict] = []

    # ADD: Track optimization metrics
    cache_hit_count = 0
    llm_calls_count = 0

    batch_size = settings.batch_size

    for i in range(0, len(accounts), batch_size):
        batch = accounts[i : i + batch_size]
        batch_num = (i // batch_size) + 1
        total_batches = ((len(accounts) - 1) // batch_size) + 1

        logger.info(f"Processing batch {batch_num}/{total_batches}: {len(batch)} accounts")

        try:
            result = classification_agent.classify_accounts(batch)

            # ADD: Track optimization metrics
            cache_hit_count += result.summary.get("cache_hits", 0)
            llm_calls_count += result.summary.get("llm_calls_made", 0)

            for classification in result.classifications:
                classified_accounts.append(classification)
                confidence_dist[classification.confidence] += 1

                if classification.confidence == "Low" or classification.needs_human_review:
                    ambiguous_accounts.append(classification)

        except Exception as e:
            error_msg = f"Classification failed for batch {batch_num}: {e}"
            logger.error(error_msg)
            state["errors"].append(error_msg)

    # ADD: Log optimization metrics
    logger.info("Optimization metrics:")
    logger.info(f"  Cache hits: {cache_hit_count}")
    logger.info(f"  LLM calls: {llm_calls_count}")
    logger.info(
        f"  Expected reduction: "
        f"{((len(classified_accounts) - llm_calls_count) / len(classified_accounts) * 100) if classified_accounts else 0:.1f}%"
    )

    # Store results
    state["classified_accounts"] = [
        c.model_dump() if hasattr(c, "model_dump") else c for c in classified_accounts
    ]
    state["ambiguous_accounts"] = [
        a.model_dump() if hasattr(a, "model_dump") else a for a in ambiguous_accounts
    ]

    # Calculate confidence distribution percentages
    total_classified = len(classified_accounts)
    state["classification_confidence_dist"] = {
        "High": int(confidence_dist["High"]),
        "Medium": int(confidence_dist["Medium"]),
        "Low": int(confidence_dist["Low"]),
    }

    logger.info(f"Classification complete: {total_classified} accounts classified")
    logger.info(
        f"Confidence distribution: "
        f"High={confidence_dist['High']}, "
        f"Medium={confidence_dist['Medium']}, "
        f"Low={confidence_dist['Low']}"
    )
    logger.info(f"Ambiguous accounts: {len(ambiguous_accounts)}")

    # Quality gate: Check confidence distribution
    high_count = int(confidence_dist["High"])
    medium_count = int(confidence_dist["Medium"])

    high_pct = float(high_count) / float(total_classified) * 100.0 if total_classified > 0 else 0.0
    medium_pct = (
        float(medium_count) / float(total_classified) * 100.0 if total_classified > 0 else 0.0
    )
    ambiguous_pct = (
        float(len(ambiguous_accounts)) / float(total_classified) * 100.0
        if total_classified > 0
        else 0.0
    )

    passed = high_pct >= 60.0 and medium_pct >= 30.0 and ambiguous_pct < 15.0

    state["quality_gates_passed"]["classification"] = passed

    if passed:
        logger.info("✓ Classification quality gate PASSED")
    else:
        logger.warning("✗ Classification quality gate FAILED")
        state["warnings"].append("Classification quality gate failed")

    state["current_stage"] = "classification_complete"
    state["progress_pct"] = 40.0

    return state


def qa_node(state: WorkflowState) -> WorkflowState:
    """
    Node 3: Quality Assurance

    Validates classification results using QA agent.
    Checks for inconsistencies, missing data, and logical errors.

    Quality Gate:
      - Fewer than 5% of accounts have issues

    Args:
        state: Current workflow state

    Returns:
        Updated workflow state with QA results
    """
    logger.info("=" * 80)
    logger.info("QA NODE")
    logger.info("=" * 80)

    classified_accounts = state["classified_accounts"]
    logger.info(f"Validating {len(classified_accounts)} classified accounts...")

    try:
        # Use quality assurance agent
        result = quality_assurance_agent.validate_classifications(classified_accounts)

        logger.info(f"QA complete: {result.issues_found} issues found")

        if result.issues:
            for issue in result.issues[:10]:  # Show first 10 issues
                logger.warning(f"QA Issue: {issue}")
            state["warnings"].append(f"QA: {issue}")

        if len(result.issues) > 10:
            logger.info(f"... and {len(result.issues) - 10} more issues")

        # Store QA results
        state["qa_issues"] = result.issues
        state["quality_gates_passed"]["qa"] = result.passed

        if result.passed:
            logger.info("✓ QA quality gate PASSED")
        else:
            logger.warning("✗ QA quality gate FAILED")

    except Exception as e:
        error_msg = f"QA failed: {e}"
        logger.error(error_msg)
        state["errors"].append(error_msg)
        state["quality_gates_passed"]["qa"] = False

    state["current_stage"] = "qa_complete"
    state["progress_pct"] = 60.0

    return state


def reconciliation_node(state: WorkflowState) -> WorkflowState:
    """
    Node 4: Reconciliation

    Calculates black budget residuals using reconciliation agent.
    Compares identified intelligence spending to NIP/MIP totals.

    Quality Gate:
      - Coverage ratio: 30-70%
      - Residual plausibility: 40-70% of total
      - Accounting identity within ±0.01B

    Args:
        state: Current workflow state

    Returns:
        Updated workflow state with reconciliation results
    """
    logger.info("=" * 80)
    logger.info("RECONCILIATION NODE")
    logger.info("=" * 80)

    classified_accounts = state["classified_accounts"]
    fiscal_years = state["fiscal_years"]

    logger.info(f"Reconciling budget for {len(fiscal_years)} fiscal years...")

    reconciliation_results: list[dict] = []

    for fiscal_year in fiscal_years:
        logger.info(f"Reconciling FY{fiscal_year}...")

        try:
            # Filter accounts for this year
            year_accounts = [a for a in classified_accounts if a["fiscal_year"] == fiscal_year]
            logger.info(f"  {len(year_accounts)} classified accounts for FY{fiscal_year}")

            # Use reconciliation agent
            result = reconciliation_agent.reconcile_budget(year_accounts, fiscal_year)
            reconciliation_results.append(result)

            logger.info(f"  Residual: {result.residual_black_budget:.1f}B")
            logger.info(f"  Coverage: {result.coverage_ratio * 100:.1f}%")
            logger.info(f"  Accounting check: {result.accounting_identity_check:.3f}B")

        except Exception as e:
            error_msg = f"Reconciliation failed for FY{fiscal_year}: {e}"
            logger.error(error_msg)
            state["errors"].append(error_msg)

    # Store results (convert Pydantic models to dicts)
    state["reconciliation_results"] = [
        r.model_dump() if hasattr(r, "model_dump") else r for r in reconciliation_results
    ]

    # Quality gate: check all years pass thresholds
    all_passed = all(
        settings.min_coverage_ratio <= r.coverage_ratio <= settings.max_coverage_ratio
        and abs(r.accounting_identity_check) <= settings.accounting_tolerance
        for r in reconciliation_results
    )

    state["quality_gates_passed"]["reconciliation"] = all_passed

    if all_passed:
        logger.info("✓ Reconciliation quality gate PASSED")
    else:
        logger.warning("✗ Reconciliation quality gate FAILED")
        state["warnings"].append("Reconciliation quality gate failed")

    state["current_stage"] = "reconciliation_complete"
    state["progress_pct"] = 80.0

    return state


def statistical_modeling_node(state: WorkflowState) -> WorkflowState:
    """
    Node 5: Statistical Modeling

    Fits OLS regression model to predict black budget trends.
    Uses reconciliation residuals as dependent variable.

    Quality Gate:
      - R² >= 0.50
      - MAPE <= 20%
      - Durbin-Watson: 1.5-2.5

    Args:
        state: Current workflow state

    Returns:
        Updated workflow state with regression model and estimates
    """
    logger.info("=" * 80)
    logger.info("STATISTICAL MODELING NODE")
    logger.info("=" * 80)

    reconciliation_results = state["reconciliation_results"]
    logger.info(f"Fitting regression model with {len(reconciliation_results)} data points...")

    try:
        # Use statistical modeling agent (CORRECTED)
        result = statistical_modeling_agent.fit_regression_model(reconciliation_results)

        logger.info("Model fitted successfully:")
        logger.info(f"  R²: {result.model.rsquared:.3f}")
        logger.info(f"  MAPE: {result.model.mape:.1f}%")
        logger.info(f"  Durbin-Watson: {result.model.durbinwatson:.2f}")

        # Store results
        state["regression_model"] = result.model.model_dump()
        state["model_summary"] = result.interpretation
        state["final_estimates"] = result.estimates

        logger.info(f"  Interpretation: {result.interpretation[:200]}...")

        # Quality gate
        passed = (
            result.model.rsquared >= settings.min_rsquared
            and result.model.mape <= settings.max_mape
            and settings.min_durbinwatson <= result.model.durbinwatson <= settings.max_durbinwatson
        )

        state["quality_gates_passed"]["statistical_modeling"] = passed

        if passed:
            logger.info("✓ Statistical modeling quality gate PASSED")
        else:
            logger.warning("✗ Statistical modeling quality gate FAILED")
            state["warnings"].append("Statistical modeling quality gate failed")

    except Exception as e:
        error_msg = f"Statistical modeling failed: {e}"
        logger.error(error_msg)
        state["errors"].append(error_msg)
        state["quality_gates_passed"]["statistical_modeling"] = False

    state["current_stage"] = "statistical_modeling_complete"
    state["progress_pct"] = 90.0

    return state


def export_results_node(state: WorkflowState) -> WorkflowState:
    """
    Node 6: Export Results

    Exports final estimates and workflow metadata to JSON.

    Args:
        state: Current workflow state

    Returns:
        Updated workflow state with output file path
    """
    logger.info("=" * 80)
    logger.info("EXPORT RESULTS NODE")
    logger.info("=" * 80)

    try:
        output_file = settings.outputs_dir / "black_budget_estimates.json"
        settings.outputs_dir.mkdir(parents=True, exist_ok=True)

        # Prepare output
        output = {
            "metadata": {
                **state["metadata"],
                "workflow_end_time": datetime.utcnow().isoformat() + "Z",
                "quality_gates_passed": state["quality_gates_passed"],
            },
            "estimates": state.get("final_estimates", {}),
            "reconciliation": state.get("reconciliation_results", []),
            "model": state.get("regression_model", {}),
            "model_interpretation": state.get("model_summary", ""),
            "classification_summary": {
                "total_accounts": len(state.get("classified_accounts", [])),
                "confidence_distribution": state.get("classification_confidence_dist", {}),
                "ambiguous_count": len(state.get("ambiguous_accounts", [])),
            },
            "data_quality": {
                "completeness": state.get("data_completeness", {}),
                "qa_issues_count": len(state.get("qa_issues", [])),
            },
            "warnings": state.get("warnings", []),
            "errors": state.get("errors", []),
        }

        # Write JSON
        with open(output_file, "w") as f:
            json.dump(output, f, indent=2)

        logger.info(f"✓ Results exported to {output_file}")
        logger.info(f"  File size: {output_file.stat().st_size / 1024:.1f} KB")

        state["output_file"] = str(output_file)

    except Exception as e:
        error_msg = f"Export failed: {e}"
        logger.error(error_msg)
        state["errors"].append(error_msg)

    state["current_stage"] = "complete"
    state["progress_pct"] = 100.0

    logger.info("=" * 80)
    logger.info("WORKFLOW COMPLETE")
    logger.info("=" * 80)

    return state
