# scripts/run_workflow.py
"""
Main workflow execution script for Intelligence Budget Estimation.

This script orchestrates the complete multi-agent workflow:
1. Data Acquisition - Download and parse budget documents
2. Classification - Classify accounts as intelligence-related
3. QA - Validate classification results
4. Reconciliation - Calculate black budget residuals
5. Statistical Modeling - OLS regression analysis
6. Export Results - Save final estimates to JSON

Run with: uv run python scripts/run_workflow.py
"""

import json
import sys
import traceback
from datetime import datetime
from pathlib import Path

from config import logger, settings
from tools import load_budget_accounts, validate_budget_accounts
from workflow.graph import create_workflow
from workflow.state import WorkflowState


def display_banner() -> None:
    """Display welcome banner."""
    print("\n" + "=" * 80)
    print("INTELLIGENCE BUDGET ESTIMATION WORKFLOW")
    print("=" * 80)
    print(f"Project: {settings.project_name} v{settings.version}")
    print(f"Fiscal Years: {settings.fiscal_years}")
    print(f"Date: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 80 + "\n")


def validate_environment() -> bool:
    """
    Check that required dependencies and models are available.

    Returns:
        True if environment is valid, False otherwise
    """
    print("Validating environment...")

    # Check Ollama
    try:
        import requests

        response = requests.get(f"{settings.ollama_base_url.rstrip('/v1')}/api/tags", timeout=5)
        response.raise_for_status()

        print(f"✓ Ollama running at {settings.ollama_base_url}")

        # Check for required models
        models_response = response.json()
        available_models = [m["name"] for m in models_response.get("models", [])]
        print(f"  Available models: {len(available_models)}")

        required_models = [
            "mistral:7b",  # Classification
            "qwen2.5:72b",  # Other tasks
            "qwen2.5-coder:32b",  # Data acquisition
        ]

        print(f"Checking {len(required_models)} required models...")
        for model in required_models:
            found = any(model in m for m in available_models)
            status = "✓ Found" if found else "✗ Missing"
            print(f"  {status}: {model}")

    except Exception as e:
        print(f"✗ Ollama check failed: {e}")
        print("  Make sure Ollama is running: ollama serve")
        return False

    # Check data directories
    print("Checking data directories...")
    if not settings.raw_data_dir.exists():
        settings.raw_data_dir.mkdir(parents=True, exist_ok=True)
        print(f"✓ Created data directory: {settings.raw_data_dir}")
    else:
        print(f"✓ Data directory exists: {settings.raw_data_dir}")

    # Check Docling
    print("Checking for Docling...")
    try:
        import docling

        print("✓ Docling installed for PDF parsing")
    except ImportError:
        print("⚠ Docling not installed - PDF parsing will be slower")
        print("  Install with: uv pip install docling")

    print("Environment validation complete.\n")
    return True


def preload_budget_data() -> list[dict]:
    """
    Pre-load budget data before workflow starts.

    This caches the data and avoids re-parsing during workflow execution.
    Uses load_budget_accounts() which handles caching automatically.

    Returns:
        List of all budget accounts across all fiscal years
    """
    print("=" * 80)
    print("PRE-LOADING BUDGET DATA")
    print("=" * 80)
    print("This will download and parse R-1 exhibits if not already cached.")
    print("First-time parsing with Docling takes ~4-5 min per PDF.\n")

    all_accounts = []
    results = {}

    for fy in settings.fiscal_years:
        print(f"FY{fy}:")

        try:
            # Load budget accounts - uses cache automatically
            # FIXED: Use 'data_dir' parameter (snake_case)
            accounts = load_budget_accounts(
                fiscal_year=fy,
                data_dir=str(settings.raw_data_dir),  # ← FIXED: Changed from datadir to data_dir
                use_memory_cache=True,
                use_disk_cache=True,
            )

            total_funding = sum(a.get("budget_authority", 0) for a in accounts)

            results[fy] = {
                "success": True,
                "count": len(accounts),
                "total_funding": total_funding,
            }

            print(f"  ✓ Loaded {len(accounts)} accounts (${total_funding:.1f}B)")
            all_accounts.extend(accounts)

        except Exception as e:
            error_msg = f"Failed to load FY{fy}: {e}"
            logger.error(error_msg)
            print(f"  ✗ Failed: {e}")
            results[fy] = {
                "success": False,
                "error": str(e),
            }

    print("\n" + "=" * 80)
    print(f"Pre-loading complete: {len(all_accounts)} total accounts")
    print("=" * 80 + "\n")

    return all_accounts


def initialize_workflow_state(budget_accounts: list[dict]) -> dict:
    """
    Initialize workflow state with pre-loaded budget data.

    Args:
        budget_accounts: Pre-loaded budget accounts from all fiscal years

    Returns:
        Initialized workflow state dictionary
    """
    logger.info("Initializing workflow state...")

    # Group accounts by fiscal year
    accounts_by_year = {}
    for account in budget_accounts:
        fy = account.get("fiscal_year", 0)
        if fy not in accounts_by_year:
            accounts_by_year[fy] = []
        accounts_by_year[fy].append(account)

    initial_state = {
        "fiscal_years": settings.fiscal_years,
        "current_stage": "initialized",
        "progress_pct": 0.0,
        "raw_data_files": [],
        "raw_budget_accounts": budget_accounts,
        "data_completeness": {
            "overall": len(budget_accounts) / (len(settings.fiscal_years) * 500),
            "by_year": {str(fy): len(accts) / 500 for fy, accts in accounts_by_year.items()},
        },
        "classified_accounts": [],
        "ambiguous_accounts": [],
        "classification_confidence_dist": {"High": 0, "Medium": 0, "Low": 0},
        "qa_issues": [],
        "reconciliation_results": [],
        "regression_model": None,
        "model_summary": "",
        "final_estimates": {},
        "errors": [],
        "warnings": [],
        "quality_gates_passed": {
            "data_acquisition": True,
            "classification": False,
            "qa": False,
            "reconciliation": False,
            "statistical_modeling": False,
        },
        "metadata": {
            "workflow_start_time": datetime.utcnow().isoformat() + "Z",
            "project_name": settings.project_name,
            "version": settings.version,
            "fiscal_years": settings.fiscal_years,
            "total_accounts_loaded": len(budget_accounts),
            "accounts_by_year": {str(fy): len(accts) for fy, accts in accounts_by_year.items()},
        },
    }

    return initial_state


def run_workflow() -> bool:
    """
    Execute the complete workflow.

    Returns:
        True if workflow completed successfully, False otherwise
    """
    try:
        # Step 1: Validate environment
        print("\nStep 1: Validating Environment")
        print("=" * 80)
        if not validate_environment():
            return False

        # Step 2: Pre-load budget data
        print("Step 2: Loading Budget Data")
        budget_accounts = preload_budget_data()

        if not budget_accounts:
            print("❌ No budget data loaded. Cannot proceed.")
            return False

        # Step 3: Initialize workflow state
        print("Step 3: Initializing Workflow State")
        initial_state = initialize_workflow_state(budget_accounts)

        print(f"Workflow state initialized with {len(budget_accounts)} accounts")
        print(f"Distribution by year: {initial_state['metadata']['accounts_by_year']}\n")

        # Step 4: Create and execute workflow
        print("Step 4: Creating Workflow Graph")
        print("=" * 80)
        workflow = create_workflow()
        print("✓ LangGraph workflow created\n")

        print("Step 5: Executing Workflow")
        print("=" * 80)
        print("Workflow will now execute through 6 stages:")
        print("  1. Data Acquisition - Validate loaded budget data")
        print("  2. Classification - Classify accounts (optimized with Mistral 7B)")
        print("  3. QA - Validate classifications")
        print("  4. Reconciliation - Calculate black budget residuals")
        print("  5. Statistical Modeling - OLS regression analysis")
        print("  6. Export Results - Save to JSON\n")
        print("This may take 10-30 minutes depending on the number of accounts.\n")

        # Execute workflow
        final_state = workflow.invoke(initial_state)

        # Step 5: Display results
        print("\n" + "=" * 80)
        print("WORKFLOW EXECUTION COMPLETE")
        print("=" * 80)

        stage = final_state.get("current_stage", "unknown")
        progress = final_state.get("progress_pct", 0)

        print(f"Final Stage: {stage}")
        print(f"Progress: {progress:.1f}%\n")

        # Quality gates
        if final_state.get("quality_gates_passed"):
            print("Quality Gates:")
            for gate_name, passed in final_state["quality_gates_passed"].items():
                status = "✓ PASSED" if passed else "✗ FAILED"
                print(f"  {gate_name}: {status}")

        # Errors and warnings
        if final_state.get("errors"):
            print(f"\n❌ Errors ({len(final_state['errors'])}):")
            for error in final_state["errors"][:5]:
                print(f"  - {error}")
            if len(final_state["errors"]) > 5:
                print(f"  ... and {len(final_state['errors']) - 5} more")

        if final_state.get("warnings"):
            print(f"\n⚠ Warnings ({len(final_state['warnings'])}):")
            for warning in final_state["warnings"][:5]:
                print(f"  - {warning}")
            if len(final_state["warnings"]) > 5:
                print(f"  ... and {len(final_state['warnings']) - 5} more")

        # Classification metrics
        if final_state.get("classified_accounts"):
            print(f"\nClassification Results:")
            print(f"  Total Classified: {len(final_state['classified_accounts'])}")
            conf_dist = final_state.get("classification_confidence_dist", {})
            print(f"  High Confidence: {conf_dist.get('High', 0)}")
            print(f"  Medium Confidence: {conf_dist.get('Medium', 0)}")
            print(f"  Low Confidence: {conf_dist.get('Low', 0)}")
            print(
                f"  Ambiguous (flagged for review): {len(final_state.get('ambiguous_accounts', []))}"
            )

        # Statistical model
        if final_state.get("regression_model"):
            model = final_state["regression_model"]
            print(f"\nStatistical Model:")
            print(f"  R²: {model.get('r_squared', 0):.3f}")
            print(f"  MAPE: {model.get('mape', 0):.1f}%")
            print(f"  Durbin-Watson: {model.get('durbin_watson', 0):.2f}")

        if final_state.get("model_summary"):
            print(f"\nModel Summary:")
            print(f"  {final_state['model_summary'][:200]}...")

        # Output file
        output_file = settings.outputs_dir / "black_budget_estimates.json"
        if output_file.exists():
            file_size_kb = output_file.stat().st_size / 1024
            print(f"\n✓ Results exported to: {output_file}")
            print(f"  File size: {file_size_kb:.1f} KB")

        print("\n" + "=" * 80)
        print("WORKFLOW COMPLETE")
        print("=" * 80 + "\n")

        return True

    except KeyboardInterrupt:
        print("\n⚠ Workflow interrupted by user")
        logger.warning("Workflow interrupted by user")
        return False

    except Exception as e:
        print("\n" + "=" * 80)
        print("WORKFLOW FAILED")
        print("=" * 80)
        print(f"Error: {e}\n")
        logger.error(f"Workflow failed: {e}", exc_info=True)
        traceback.print_exc()
        return False


def main() -> None:
    """Entry point."""
    display_banner()

    success = run_workflow()

    sys.exit(0 if success else 1)


if __name__ == "__main__":
    main()
