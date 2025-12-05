# workflow/graph.py
"""
LangGraph workflow definition for Intelligence Budget Estimation.

Defines the workflow graph with nodes and edges for the multi-agent pipeline.
"""

from typing import Any

from langgraph.graph import END, StateGraph

from config import logger
from workflow import nodes
from workflow.state import WorkflowState


def create_workflow() -> Any:
    """
    Create the intelligence budget estimation workflow graph.

    Workflow stages:
        1. Data Acquisition - Load and validate budget data
        2. Classification - Classify accounts as intelligence-related
        3. QA - Validate classification results
        4. Reconciliation - Calculate black budget residuals
        5. Statistical Modeling - Fit OLS regression model
        6. Export Results - Save final estimates to JSON

    Returns:
        Compiled StateGraph ready for execution with .invoke() method
    """
    logger.info("Creating workflow graph")

    # Create workflow graph
    workflow = StateGraph(WorkflowState)

    # Add nodes
    workflow.add_node("data_acquisition", nodes.data_acquisition_node)
    workflow.add_node("classification", nodes.classification_node)
    workflow.add_node("qa", nodes.qa_node)
    workflow.add_node("reconciliation", nodes.reconciliation_node)
    workflow.add_node("statistical_modeling", nodes.statistical_modeling_node)
    workflow.add_node("export_results", nodes.export_results_node)

    # Define workflow edges (sequential flow)
    workflow.set_entry_point("data_acquisition")
    workflow.add_edge("data_acquisition", "classification")
    workflow.add_edge("classification", "qa")
    workflow.add_edge("qa", "reconciliation")
    workflow.add_edge("reconciliation", "statistical_modeling")
    workflow.add_edge("statistical_modeling", "export_results")
    workflow.add_edge("export_results", END)

    # Compile and return
    compiled_workflow = workflow.compile()

    logger.info("Workflow graph created successfully")

    return compiled_workflow


def create_workflow_with_conditionals() -> Any:
    """
    Create workflow with conditional branching (advanced version).

    Adds quality gates that can stop workflow if data quality is too low.

    Returns:
        Compiled StateGraph with conditional edges
    """
    logger.info("Creating workflow graph with conditionals")

    workflow = StateGraph(WorkflowState)

    # Add nodes
    workflow.add_node("data_acquisition", nodes.data_acquisition_node)
    workflow.add_node("classification", nodes.classification_node)
    workflow.add_node("qa", nodes.qa_node)
    workflow.add_node("reconciliation", nodes.reconciliation_node)
    workflow.add_node("statistical_modeling", nodes.statistical_modeling_node)
    workflow.add_node("export_results", nodes.export_results_node)

    # Define conditional function for quality gates
    def should_continue_after_qa(state: WorkflowState) -> str:
        """Check if QA passed."""
        qa_passed = state.get("quality_gates_passed", {}).get("qa", False)
        if qa_passed:
            return "reconciliation"
        else:
            logger.warning("QA quality gate failed, proceeding anyway")
            return "reconciliation"  # Could return END to stop workflow

    def should_continue_after_data(state: WorkflowState) -> str:
        """Check if data acquisition passed."""
        data_passed = state.get("quality_gates_passed", {}).get("data_acquisition", False)
        if data_passed:
            return "classification"
        else:
            logger.warning("Data acquisition quality gate failed, proceeding anyway")
            return "classification"  # Could return END to stop workflow

    # Set entry point
    workflow.set_entry_point("data_acquisition")

    # Add conditional edges
    workflow.add_conditional_edges(
        "data_acquisition",
        should_continue_after_data,
        {"classification": "classification", END: END},
    )

    workflow.add_edge("classification", "qa")

    workflow.add_conditional_edges(
        "qa", should_continue_after_qa, {"reconciliation": "reconciliation", END: END}
    )

    workflow.add_edge("reconciliation", "statistical_modeling")
    workflow.add_edge("statistical_modeling", "export_results")
    workflow.add_edge("export_results", END)

    compiled_workflow = workflow.compile()

    logger.info("Workflow graph with conditionals created successfully")

    return compiled_workflow
