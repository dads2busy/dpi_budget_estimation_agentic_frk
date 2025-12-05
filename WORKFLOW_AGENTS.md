Here's a comprehensive ASCII diagram showing the workflow nodes and their associated agents:

```
┌────────────────────────────────────────────────────────────────────────────────────────────┐
│                          LANGGRAPH WORKFLOW: NODE → AGENT MAPPING                          │
│                                                                                             │
│                          Intelligence Budget Estimation System                              │
└────────────────────────────────────────────────────────────────────────────────────────────┘

                                        ┌─────────────┐
                                        │   START     │
                                        │ (Initial    │
                                        │   State)    │
                                        └──────┬──────┘
                                               │
                                               ▼
┌──────────────────────────────────────────────────────────────────────────────────────────────┐
│ NODE 1: DATA ACQUISITION                                                                     │
│ ────────────────────────────────────────────────────────────────────────────────────────     │
│ Function: data_acquisition_node()                                        Progress: 15%       │
│                                                                                              │
│ Agents Used:                                                                                 │
│   ┌─────────────────────────────────────┐        ┌──────────────────────────────────┐      │
│   │  Data Acquisition Agent             │        │  Quality Assurance Agent         │      │
│   │  ────────────────────────────────   │        │  ──────────────────────────────  │      │
│   │  Model: qwen2.5-coder:32b           │        │  Model: glm4:9b                  │      │
│   │                                     │        │                                  │      │
│   │  Tasks:                             │        │  Tasks:                          │      │
│   │  • Download ODNI budget docs        │───────▶│  • Validate completeness ≥95%    │      │
│   │  • Download DoD R-1 exhibits        │        │  • Check totals match ODNI       │      │
│   │  • Parse SEC 10-K filings           │        │  • Verify all FYs present        │      │
│   │  • Extract structured data          │        │  • Generate QualityReport        │      │
│   │                                     │        │                                  │      │
│   │  Output: DataExtractionOutput       │        │  Output: QualityReport           │      │
│   └─────────────────────────────────────┘        └──────────────────────────────────┘      │
│                                                                                              │
│ Quality Gate: ✓ Data completeness ≥95%                                                      │
└──────────────────────────────────────┬───────────────────────────────────────────────────────┘
                                       │
                                       ▼
┌──────────────────────────────────────────────────────────────────────────────────────────────┐
│ NODE 2: CLASSIFICATION                                                                       │
│ ────────────────────────────────────────────────────────────────────────────────────────     │
│ Function: classification_node()                                          Progress: 40%       │
│                                                                                              │
│ Agents Used:                                                                                 │
│   ┌─────────────────────────────────────┐        ┌──────────────────────────────────┐      │
│   │  Classification Agent               │        │  Quality Assurance Agent         │      │
│   │  ────────────────────────────────   │        │  ──────────────────────────────  │      │
│   │  Model: qwen2.5:72b                 │        │  Model: glm4:9b                  │      │
│   │                                     │        │                                  │      │
│   │  Tasks:                             │        │  Tasks:                          │      │
│   │  • Load budget accounts             │        │  • Check confidence distribution │      │
│   │  • Apply Tier 1: IC agency check    │───────▶│    (≥70% High+Medium)            │      │
│   │  • Apply Tier 2: BA code analysis   │        │  • Validate aggregate sanity     │      │
│   │  • Apply Tier 3: Keyword matching   │        │    (30-70% coverage)             │      │
│   │  • Apply Tier 4: LLM reasoning      │        │  • Check ambiguity rate (≤15%)   │      │
│   │  • Flag ambiguous for review        │        │  • Generate QualityReport        │      │
│   │                                     │        │                                  │      │
│   │  For EACH account:                  │        │  Output: QualityReport           │      │
│   │    Output: ClassificationOutput     │        │                                  │      │
│   │      • intelligence_flag (Y/N/U)    │        │                                  │      │
│   │      • confidence_score (H/M/L)     │        │                                  │      │
│   │      • tiers triggered              │        │                                  │      │
│   │      • justification                │        │                                  │      │
│   └─────────────────────────────────────┘        └──────────────────────────────────┘      │
│                                                                                              │
│ Quality Gate: ✓ Confidence dist OK  ✓ Coverage ratio acceptable  ✓ Low ambiguity           │
└──────────────────────────────────────┬───────────────────────────────────────────────────────┘
                                       │
                                       ▼
┌──────────────────────────────────────────────────────────────────────────────────────────────┐
│ NODE 3: RECONCILIATION                                                                       │
│ ────────────────────────────────────────────────────────────────────────────────────────     │
│ Function: reconciliation_node()                                          Progress: 65%       │
│                                                                                              │
│ Agents Used:                                                                                 │
│   ┌─────────────────────────────────────┐        ┌──────────────────────────────────┐      │
│   │  Reconciliation Agent               │        │  Quality Assurance Agent         │      │
│   │  ────────────────────────────────   │        │  ──────────────────────────────  │      │
│   │  Model: qwen2.5:72b                 │        │  Model: glm4:9b                  │      │
│   │                                     │        │                                  │      │
│   │  Tasks:                             │        │  Tasks:                          │      │
│   │  • Load NIP/MIP disclosed totals    │        │  • Verify accounting identity:   │      │
│   │  • Sum Y-flagged accounts           │───────▶│    (NIP+MIP) = (ID+Residual)     │      │
│   │  • Identify duplicates              │        │  • Check residual plausibility   │      │
│   │    - NIP/MIP overlaps               │        │    (40-70% of total)             │      │
│   │    - Reimbursable agreements        │        │  • Validate coverage ratio       │      │
│   │    - Transfer accounts              │        │    stability (YoY <20%)          │      │
│   │  • Apply reprogramming adjustments  │        │  • Generate QualityReport        │      │
│   │  • Calculate residual:              │        │                                  │      │
│   │    (NIP+MIP) - ID_dedup + Reprog    │        │  Output: QualityReport           │      │
│   │                                     │        │                                  │      │
│   │  For EACH fiscal year:              │        │                                  │      │
│   │    Output: ReconciliationOutput     │        │                                  │      │
│   │      • nip_total, mip_total         │        │                                  │      │
│   │      • identified_deduplicated      │        │                                  │      │
│   │      • residual_black_budget ◄──────┼────────┼──── THE KEY OUTPUT!              │      │
│   │      • coverage_ratio               │        │                                  │      │
│   └─────────────────────────────────────┘        └──────────────────────────────────┘      │
│                                                                                              │
│ Quality Gate: ✓ Accounting identity holds  ✓ Residual plausible  ✓ No math errors          │
└──────────────────────────────────────┬───────────────────────────────────────────────────────┘
                                       │
                                       ▼
┌──────────────────────────────────────────────────────────────────────────────────────────────┐
│ NODE 4: STATISTICAL MODELING                                                                 │
│ ────────────────────────────────────────────────────────────────────────────────────────     │
│ Function: statistical_modeling_node()                                    Progress: 85%       │
│                                                                                              │
│ Processing:                                                                                  │
│   ┌──────────────────────────────────────────────┐                                          │
│   │  Python/Statsmodels (not an agent)           │                                          │
│   │  ────────────────────────────────────────    │                                          │
│   │  • Prepare time series data (FY2019-2025)    │                                          │
│   │  • Run OLS regression:                       │                                          │
│   │      y = Residual                            │                                          │
│   │      X = [Defense_Budget, Threat_Index]      │                                          │
│   │  • Calculate diagnostics:                    │                                          │
│   │      - R² (coefficient of determination)     │                                          │
│   │      - MAPE (mean absolute % error)          │                                          │
│   │      - Durbin-Watson (autocorrelation)       │                                          │
│   │      - F-statistic (overall significance)    │                                          │
│   │  • Generate predictions with 85-115% CI      │                                          │
│   │                                              │                                          │
│   │  Output: RegressionResult (Pydantic model)   │                                          │
│   └──────────────────┬───────────────────────────┘                                          │
│                      │                                                                       │
│                      ▼                                                                       │
│   ┌─────────────────────────────────────┐        ┌──────────────────────────────────┐      │
│   │  Statistical Modeling Agent         │        │  Quality Assurance Agent         │      │
│   │  ────────────────────────────────   │        │  ──────────────────────────────  │      │
│   │  Model: qwen2.5:72b                 │        │  Model: glm4:9b                  │      │
│   │                                     │        │                                  │      │
│   │  Tasks:                             │        │  Tasks:                          │      │
│   │  • Receive regression results       │        │  • Validate R² ≥ 0.50            │      │
│   │  • Translate to plain English:      │───────▶│  • Check MAPE ≤ 20%              │      │
│   │    - Explain coefficients           │        │  • Verify Durbin-Watson in range │      │
│   │    - Discuss model fit (R², MAPE)   │        │    (1.5 < DW < 2.5)              │      │
│   │    - Note limitations               │        │  • Check for multicollinearity   │      │
│   │    - Describe uncertainty           │        │    (VIF < 5)                     │      │
│   │                                     │        │  • Generate QualityReport        │      │
│   │  Output: ModelingSummary            │        │                                  │      │
│   │    (plain-English description)      │        │  Output: QualityReport           │      │
│   └─────────────────────────────────────┘        └──────────────────────────────────┘      │
│                                                                                              │
│ Quality Gate: ✓ Model fit adequate  ✓ Diagnostics acceptable  ✓ No statistical issues      │
└──────────────────────────────────────┬───────────────────────────────────────────────────────┘
                                       │
                                       ▼
┌──────────────────────────────────────────────────────────────────────────────────────────────┐
│ NODE 5: FINAL REPORT                                                                         │
│ ────────────────────────────────────────────────────────────────────────────────────────     │
│ Function: final_report_node()                                            Progress: 100%      │
│                                                                                              │
│ Processing (No agents - pure Python):                                                        │
│   ┌──────────────────────────────────────────────────────────────────────────┐              │
│   │  • Compile black budget estimates for all fiscal years                   │              │
│   │  • Add confidence intervals (85%-115%)                                   │              │
│   │  • Include regression model parameters and diagnostics                   │              │
│   │  • Attach quality gate results from all stages                           │              │
│   │  • Add metadata (thread_id, timestamp, models used)                      │              │
│   │  • Format as JSON                                                        │              │
│   │  • Save to: data/outputs/black_budget_estimates_fy2019_2025.json        │              │
│   │  • Log summary to console                                                │              │
│   │                                                                          │              │
│   │  Output: JSON file + console summary                                     │              │
│   └──────────────────────────────────────────────────────────────────────────┘              │
│                                                                                              │
│ Final State: "complete" | Progress: 100% | All quality gates: PASSED                        │
└──────────────────────────────────────┬───────────────────────────────────────────────────────┘
                                       │
                                       ▼
                                ┌─────────────┐
                                │     END     │
                                │  Workflow   │
                                │  Complete   │
                                └─────────────┘


═══════════════════════════════════════════════════════════════════════════════════════════════
                                    AGENT SUMMARY
═══════════════════════════════════════════════════════════════════════════════════════════════

┌──────────────────────────┬─────────────────────┬──────────────────────────────────────────────┐
│ Agent                    │ Model               │ Used In Nodes                                │
├──────────────────────────┼─────────────────────┼──────────────────────────────────────────────┤
│ Data Acquisition Agent   │ qwen2.5-coder:32b   │ • Node 1: Data Acquisition                   │
│                          │                     │   (Downloads, parses documents)              │
├──────────────────────────┼─────────────────────┼──────────────────────────────────────────────┤
│ Classification Agent     │ qwen2.5:72b         │ • Node 2: Classification                     │
│                          │                     │   (Multi-tier account classification)        │
├──────────────────────────┼─────────────────────┼──────────────────────────────────────────────┤
│ Reconciliation Agent     │ qwen2.5:72b         │ • Node 3: Reconciliation                     │
│                          │                     │   (Calculate residuals, deduplication)       │
├──────────────────────────┼─────────────────────┼──────────────────────────────────────────────┤
│ Statistical Modeling     │ qwen2.5:72b         │ • Node 4: Statistical Modeling               │
│ Agent                    │                     │   (Plain-English model summary)              │
├──────────────────────────┼─────────────────────┼──────────────────────────────────────────────┤
│ Quality Assurance Agent  │ glm4:9b             │ • Node 1: Validate data completeness         │
│                          │ (Fast & efficient)  │ • Node 2: Validate classification quality    │
│                          │                     │ • Node 3: Validate reconciliation            │
│                          │                     │ • Node 4: Validate statistical model         │
│                          │                     │   (Used in ALL nodes with quality gates!)    │
└──────────────────────────┴─────────────────────┴──────────────────────────────────────────────┘


═══════════════════════════════════════════════════════════════════════════════════════════════
                                  EXECUTION FLOW
═══════════════════════════════════════════════════════════════════════════════════════════════

Time: 0s      ──▶  Data Acquisition     ◄─── Data Acquisition Agent + QA Agent
                   (15% complete)

Time: ~6s     ──▶  Classification       ◄─── Classification Agent + QA Agent
                   (40% complete)             (Processes EACH account sequentially)

Time: ~3.5min ──▶  Reconciliation       ◄─── Reconciliation Agent + QA Agent
                   (65% complete)             (One call per fiscal year)

Time: ~5.5min ──▶  Statistical Modeling ◄─── Python statsmodels + Statistical Agent + QA Agent
                   (85% complete)

Time: ~5.5min ──▶  Final Report         ◄─── Pure Python (no agents)
                   (100% complete)

Total Duration: ~6 minutes (with mock data, 2 accounts)
              ~30-45 minutes (with real data, 10,000 accounts)


═══════════════════════════════════════════════════════════════════════════════════════════════
                              CHECKPOINT & STATE PERSISTENCE
═══════════════════════════════════════════════════════════════════════════════════════════════

                    After Each Node Completes:
                    
                    ┌──────────────────────────────────┐
                    │  LangGraph Checkpoint Manager    │
                    │  ──────────────────────────────  │
                    │  • Saves current state to:       │
                    │    checkpoints/workflow.db       │
                    │  • Includes:                     │
                    │    - All data from completed     │
                    │      nodes                       │
                    │    - Quality gate results        │
                    │    - Progress percentage         │
                    │    - Thread ID                   │
                    │                                  │
                    │  IF CRASH: Can resume from       │
                    │            last checkpoint!      │
                    └──────────────────────────────────┘


═══════════════════════════════════════════════════════════════════════════════════════════════
                                 KEY DESIGN PATTERNS
═══════════════════════════════════════════════════════════════════════════════════════════════

1. SEQUENTIAL PROCESSING:
   Each node completes fully before the next begins. No parallelization within the main flow.

2. QUALITY GATES:
   QA Agent validates output at EVERY node. If validation fails, workflow can halt.

3. STATE ACCUMULATION:
   Each node ADDS to the state (append-only for lists). Previous node outputs remain available.

4. SPECIALIZED MODELS:
   • 72B model: Complex reasoning (classification, reconciliation, statistics)
   • 32B coder: Structured data extraction
   • 9B model: Fast validation checks (used 4x per workflow!)

5. HUMAN-IN-THE-LOOP:
   Ambiguous classifications can be flagged for human review, then workflow resumes.

6. STRUCTURED OUTPUTS:
   All agents return Pydantic models (type-safe, validated JSON).

```

This diagram shows:
1. **Node-to-Agent mapping** - which agents are used in each node
2. **Processing flow** - what happens at each stage
3. **Quality gates** - where validation occurs
4. **Execution timeline** - approximate durations
5. **Agent summary table** - consolidated view of all 5 agents
6. **Design patterns** - how the system is architected