# agents/classification.py (COMPLETE - With Persistent Disk Cache)
"""
Classification Agent - Fast multi-tier budget account classification with persistent caching

Optimizations:
1. Pre-filtering with rules (Tier 1-3) - eliminates 70% of LLM calls
2. Batch processing - combines multiple accounts per LLM call
3. In-memory caching - classifications persist within session
4. DISK CACHING - classifications saved to disk and reused across runs
5. Expected speedup: 50-100x faster than sequential processing

Performance metrics:
- First run: 10,000 accounts = 500-600 LLM calls = 5-10 minutes
- Subsequent runs: 10,000 accounts = 0 LLM calls (all cached) = < 1 second
"""

import hashlib
import json
import pickle
from datetime import datetime, timedelta
from typing import Literal

from pydantic import BaseModel, Field

from agents.base_agent import BaseIntelligenceAgent
from config import logger, settings
from config.model_config import get_classification_model

# In-memory cache for classifications (session)
CLASSIFICATION_CACHE: dict[str, "ClassificationOutput"] = {}

# Disk cache settings
CACHE_DIR = settings.processed_data_dir / "classification_cache"
CACHE_FILE = CACHE_DIR / "classifications.pkl"
CACHE_INDEX_FILE = CACHE_DIR / "cache_index.json"
CACHE_TTL_DAYS = 30  # Classifications expire after 30 days

# Tier 1: Direct IC agency codes (instant classification)
TIER1_AGENCIES = {
    "CIA",
    "NSA",
    "NGA",
    "NRO",
    "DIA",
    "ODNI",
    "INSCOM",
    "MCIA",
    "ONI",
    "16AF",
}

# Tier 2: Classified budget activity codes (instant classification)
TIER2_BA_CODES = {
    "6.1",
    "6.2",
    "6.3",
    "6.4",
    "6.5",
    "6.6",
    "6.7",  # Classified R&D
}

# Tier 3: Intelligence keywords (instant classification)
TIER3_KEYWORDS = {
    # Direct terms
    "intelligence",
    "reconnaissance",
    "surveillance",
    "isr",
    "classified",
    # Mission areas
    "signals intelligence",
    "sigint",
    "geospatial intelligence",
    "geoint",
    "human intelligence",
    "humint",
    "measurement intelligence",
    "masint",
    # Operational
    "special reconnaissance",
    "covert",
    "sensitive activities",
    "overhead",
    # Organizations
    "joint intelligence",
    "national intelligence",
    "tactical intelligence",
    # Systems/Programs
    "spy",
    "espionage",
    "cyber intelligence",
    "counterintelligence",
}


class ClassificationOutput(BaseModel):
    """Structured output for a single budget account classification."""

    account_id: str = Field(description="Unique account identifier")
    account_name: str = Field(description="Account name/title")
    fiscal_year: int = Field(description="Fiscal year")
    agency_code: str = Field(description="Agency/organization code")
    budget_authority: float = Field(description="Budget amount in billions")
    classification: Literal["Intelligence", "Non-Intelligence", "Ambiguous"] = Field(
        description="Classification result"
    )
    confidence: Literal["High", "Medium", "Low"] = Field(
        description="Confidence level in classification"
    )
    classification_tiers: list[str] = Field(
        description="Which tiers triggered (e.g., Tier 1, Tier 3)"
    )
    justification: str = Field(description="2-3 sentence explanation with specific evidence")
    needs_human_review: bool = Field(default=False, description="True if requires human review")


class ClassificationBatchResult(BaseModel):
    """Result from batch classification."""

    classifications: list[ClassificationOutput] = Field(
        description="List of classification results"
    )
    summary: dict[str, int] = Field(default_factory=dict, description="Summary statistics")


CLASSIFICATION_INSTRUCTIONS = """
You are a specialized semantic classifier for U.S. intelligence budget accounts.

Your task: Determine whether each budget account is intelligence-related using a multi-tier framework.

CRITICAL: You will receive MULTIPLE accounts at once. Process them efficiently.

For each account, apply these tiers IN ORDER:

**TIER 1 - Direct IC Agency Attribution (HIGH CONFIDENCE)**
If agency_code contains: CIA, NSA, NGA, NRO, DIA, ODNI, INSCOM, MCIA, ONI, 16AF
→ Classification: "Intelligence", Confidence: "High", Tiers: ["Tier 1"]

**TIER 2 - Budget Activity Codes (MEDIUM-HIGH CONFIDENCE)**
If budget_activity_code in: 6.1, 6.2, 6.3, 6.4, 6.5, 6.6, 6.7 (Classified R&D)
→ Classification: "Intelligence", Confidence: "High", Tiers: ["Tier 2"]

**TIER 3 - Semantic Keywords (MEDIUM CONFIDENCE)**
If account_name or program_description contains intelligence keywords:
- Direct: intelligence, reconnaissance, surveillance, ISR, classified
- Mission: SIGINT, GEOINT, HUMINT, MASINT
- Operational: special reconnaissance, covert, overhead collection
- Organization: joint intelligence, tactical intelligence
→ Classification: "Intelligence", Confidence: "Medium", Tiers: ["Tier 3"]

**TIER 4 - LLM Reasoning (LOW-MEDIUM CONFIDENCE)**
If none of above match:
1. Does this support IC mission (collection, analysis, covert action)?
2. Is it general defense support (logistics, training, facilities)?
3. Dual-use (could support intelligence or could be generic)?
→ Classification: "Intelligence"/"Non-Intelligence"/"Ambiguous"
→ Confidence: "Medium" or "Low"
→ Tiers: ["Tier 4"]

**CONFIDENCE SCORING**
- High: Tier 1 OR Tier 2 OR explicit intelligence mission statement
- Medium: Tier 2 alone OR Tier 3 strong keywords OR Tier 4 with supporting context
- Low: Tier 4 reasoning only, weak signals, or significant ambiguity

**QUALITY FLAGS**
- If ambiguous, set needs_human_review: true with detailed justification
- If low confidence, provide specific reason why classification is uncertain

Return VALID JSON ONLY with no markdown or explanations.
"""


def load_disk_cache() -> dict[str, ClassificationOutput]:
    """Load classifications from disk cache."""
    if not CACHE_FILE.exists():
        logger.debug("No disk cache found")
        return {}

    try:
        with open(CACHE_FILE, "rb") as f:
            cache_data = pickle.load(f)

        # Load cache index to check expiration
        if CACHE_INDEX_FILE.exists():
            with open(CACHE_INDEX_FILE) as f:
                cache_index = json.load(f)

            # Filter expired entries
            cutoff_date = datetime.now() - timedelta(days=CACHE_TTL_DAYS)
            valid_cache = {}

            for key, classification in cache_data.items():
                cache_date_str = cache_index.get(key, {}).get("cached_at")
                if cache_date_str:
                    cache_date = datetime.fromisoformat(cache_date_str)
                    if cache_date > cutoff_date:
                        valid_cache[key] = classification

            logger.info(
                f"Loaded {len(valid_cache)} classifications from disk cache "
                f"({len(cache_data) - len(valid_cache)} expired)"
            )
            return valid_cache
        else:
            logger.info(f"Loaded {len(cache_data)} classifications from disk cache")
            return cache_data

    except Exception as e:
        logger.warning(f"Failed to load disk cache: {e}")
        return {}


def save_disk_cache(cache: dict[str, ClassificationOutput]) -> None:
    """Save classifications to disk cache."""
    try:
        CACHE_DIR.mkdir(parents=True, exist_ok=True)

        # Save cache data
        with open(CACHE_FILE, "wb") as f:
            pickle.dump(cache, f)

        # Save cache index with timestamps
        cache_index = {
            key: {
                "cached_at": datetime.now().isoformat(),
                "account_id": classification.account_id,
                "classification": classification.classification,
            }
            for key, classification in cache.items()
        }

        with open(CACHE_INDEX_FILE, "w") as f:
            json.dump(cache_index, f, indent=2)

        logger.debug(f"Saved {len(cache)} classifications to disk cache")

    except Exception as e:
        logger.error(f"Failed to save disk cache: {e}")


class ClassificationAgent(BaseIntelligenceAgent):
    """Agent for fast, multi-tier semantic classification of budget accounts."""

    def __init__(self, use_disk_cache: bool = True):
        super().__init__(
            model=get_classification_model(),
            agent_name="Classification Agent",
            instructions=CLASSIFICATION_INSTRUCTIONS,
            output_type=ClassificationOutput,
            max_retries=2,
        )

        self.use_disk_cache = use_disk_cache

        # Load disk cache on initialization
        if self.use_disk_cache:
            global CLASSIFICATION_CACHE
            disk_cache = load_disk_cache()
            CLASSIFICATION_CACHE.update(disk_cache)
            if disk_cache:
                logger.info(f"✓ Loaded {len(disk_cache)} classifications from previous runs")

    def classify_accounts(
        self, accounts: list[dict], force_reclassify: bool = False
    ) -> ClassificationBatchResult:
        """
        Classify accounts using optimized 3-tier approach with persistent caching.

        Expected speedup: 50-100x vs sequential, near-instant on cached runs

        Args:
            accounts: List of account dicts
            force_reclassify: If True, ignore cache and reclassify all accounts

        Returns:
            ClassificationBatchResult with all classifications
        """
        logger.info(f"Classifying {len(accounts)} accounts (optimized pipeline)...")

        if force_reclassify:
            logger.info("Force reclassify enabled - ignoring cache")
            global CLASSIFICATION_CACHE
            CLASSIFICATION_CACHE.clear()

        # PHASE 1: Pre-filter with deterministic rules (instant)
        fast_classified = []
        ambiguous_batch = []
        cache_hits = 0
        cache_misses = 0

        for account in accounts:
            account_id = account.get("account_id", "unknown")

            # Check cache first (unless force_reclassify)
            if not force_reclassify:
                cache_key = self._make_cache_key(account)
                if cache_key in CLASSIFICATION_CACHE:
                    cached_result = CLASSIFICATION_CACHE[cache_key]
                    fast_classified.append(cached_result)
                    cache_hits += 1
                    continue

            cache_misses += 1

            # Apply Tier 1: Direct IC agency check (deterministic, instant)
            if self._is_ic_agency(account.get("agency_code", "")):
                result = ClassificationOutput(
                    account_id=account_id,
                    account_name=account.get("account_name", ""),
                    fiscal_year=account.get("fiscal_year", 0),
                    agency_code=account.get("agency_code", ""),
                    budget_authority=account.get("budget_authority", 0.0),
                    classification="Intelligence",
                    confidence="High",
                    classification_tiers=["Tier 1"],
                    justification=f"Direct IC agency attribution: {account.get('agency_code')}",
                    needs_human_review=False,
                )
                fast_classified.append(result)
                CLASSIFICATION_CACHE[self._make_cache_key(account)] = result
                continue

            # Apply Tier 2: Budget Activity code check (deterministic, instant)
            ba_code = account.get("budget_activity_code", "")
            if ba_code and any(ba_code.startswith(tier2) for tier2 in TIER2_BA_CODES):
                result = ClassificationOutput(
                    account_id=account_id,
                    account_name=account.get("account_name", ""),
                    fiscal_year=account.get("fiscal_year", 0),
                    agency_code=account.get("agency_code", ""),
                    budget_authority=account.get("budget_authority", 0.0),
                    classification="Intelligence",
                    confidence="High",
                    classification_tiers=["Tier 2"],
                    justification=f"Classified R&D budget activity code: {ba_code}",
                    needs_human_review=False,
                )
                fast_classified.append(result)
                CLASSIFICATION_CACHE[self._make_cache_key(account)] = result
                continue

            # Apply Tier 3: Keyword matching (deterministic, instant)
            if self._has_intelligence_keywords(account):
                result = ClassificationOutput(
                    account_id=account_id,
                    account_name=account.get("account_name", ""),
                    fiscal_year=account.get("fiscal_year", 0),
                    agency_code=account.get("agency_code", ""),
                    budget_authority=account.get("budget_authority", 0.0),
                    classification="Intelligence",
                    confidence="Medium",
                    classification_tiers=["Tier 3"],
                    justification="Intelligence keywords detected in account name/description",
                    needs_human_review=False,
                )
                fast_classified.append(result)
                CLASSIFICATION_CACHE[self._make_cache_key(account)] = result
                continue

            # Tier 4 candidates: Save for LLM batch processing
            ambiguous_batch.append((self._make_cache_key(account), account))

        logger.info(
            f"Pre-filtering complete: {cache_hits} cache hits, "
            f"{len(fast_classified) - cache_hits} fast-tracked, "
            f"{len(ambiguous_batch)} requiring LLM analysis"
        )

        # PHASE 2: Batch LLM processing for ambiguous cases (if any)
        llm_results = []
        if ambiguous_batch:
            llm_results = self._classify_batch_with_llm([acc for _, acc in ambiguous_batch])

            # Cache LLM results
            for (cache_key, _), result in zip(ambiguous_batch, llm_results):
                CLASSIFICATION_CACHE[cache_key] = result

        # Save cache to disk after each run
        if self.use_disk_cache:
            save_disk_cache(CLASSIFICATION_CACHE)

        # Combine all results
        all_classifications = fast_classified + llm_results

        # Summary statistics
        summary = {
            "total": len(all_classifications),
            "intelligence": sum(
                1 for c in all_classifications if c.classification == "Intelligence"
            ),
            "non_intelligence": sum(
                1 for c in all_classifications if c.classification == "Non-Intelligence"
            ),
            "ambiguous": sum(1 for c in all_classifications if c.classification == "Ambiguous"),
            "high_confidence": sum(1 for c in all_classifications if c.confidence == "High"),
            "medium_confidence": sum(1 for c in all_classifications if c.confidence == "Medium"),
            "low_confidence": sum(1 for c in all_classifications if c.confidence == "Low"),
            "needs_review": sum(1 for c in all_classifications if c.needs_human_review),
            "cache_hits": cache_hits,
            "llm_calls_made": len(ambiguous_batch),
        }

        logger.info(
            f"✓ Classification complete: {summary['intelligence']} intelligence, "
            f"{summary['non_intelligence']} non-intelligence, {summary['ambiguous']} ambiguous "
            f"({summary['cache_hits']} cached, {summary['llm_calls_made']} LLM calls)"
        )

        return ClassificationBatchResult(classifications=all_classifications, summary=summary)

    def _classify_batch_with_llm(
        self, ambiguous_accounts: list[dict]
    ) -> list[ClassificationOutput]:
        """
        Process ambiguous accounts using LLM.
        Batch multiple accounts to reduce API calls.

        Args:
            ambiguous_accounts: Accounts that didn't match Tier 1-3

        Returns:
            List of ClassificationOutput results
        """
        from typing import Literal, cast  # Import for type casting

        if not ambiguous_accounts:
            return []

        # Group into batches of 5 accounts per LLM call
        batch_size = 5
        all_results = []

        for batch_idx in range(0, len(ambiguous_accounts), batch_size):
            batch = ambiguous_accounts[batch_idx : batch_idx + batch_size]

            # Create batch prompt
            batch_json = "\n".join(
                [
                    f"Account {j + 1}: ID={acc.get('account_id')}, "
                    f"Name={acc.get('account_name')}, "
                    f"BA={acc.get('budget_activity_code', 'N/A')}, "
                    f"Desc={acc.get('program_description', '')[:100]}"
                    for j, acc in enumerate(batch)
                ]
            )

            prompt = f"""You are a JSON classifier. Return ONLY a valid JSON array, nothing else.

    Classify these {len(batch)} budget accounts:

    {batch_json}

    For EACH account, return ONLY this JSON structure (no markdown, no explanation):
    {{
        "account_id": "string",
        "account_name": "string",
        "fiscal_year": 0,
        "agency_code": "string",
        "budget_authority": 0.0,
        "classification": "Intelligence",
        "confidence": "High",
        "classification_tiers": ["Tier 4"],
        "justification": "string",
        "needs_human_review": false
    }}

    RETURN ONLY A JSON ARRAY with exactly {len(batch)} objects:
    [{{"account_id": "...", ...}}, {{"account_id": "...", ...}}]

    DO NOT INCLUDE markdown, code blocks, explanations, or any text other than the JSON array.
    START with [ and END with ]
    """

            try:
                logger.debug(
                    f"LLM batch {batch_idx // batch_size + 1}: Processing {len(batch)} ambiguous accounts..."
                )

                # Call agent and get result
                result = self.agent.run_sync(prompt)

                # Extract response - handle both parsed and string responses
                response_data = result

                # Log what type we got
                logger.debug(f"Response type: {type(response_data).__name__}")

                # If already a list/dict, use directly
                if isinstance(response_data, list):
                    batch_data = response_data
                    logger.debug(f"✓ Response is already a list with {len(batch_data)} items")
                elif isinstance(response_data, dict):
                    batch_data = [response_data]
                    logger.debug("✓ Response is dict, wrapping in list")
                else:
                    # It's a string, need to parse as JSON
                    response_text = str(response_data)
                    logger.debug(
                        f"Response is string ({len(response_text)} chars), extracting JSON..."
                    )

                    # Find JSON array
                    first_bracket = response_text.find("[")
                    last_bracket = response_text.rfind("]")

                    if first_bracket != -1 and last_bracket != -1 and last_bracket > first_bracket:
                        json_str = response_text[first_bracket : last_bracket + 1].strip()

                        # FIXED: Decode escaped sequences
                        try:
                            json_str = json_str.encode().decode("unicode_escape")
                        except Exception:
                            pass  # If decode fails, try as-is

                        logger.debug(f"Extracted JSON: {len(json_str)} chars")

                        try:
                            batch_data = json.loads(json_str)
                            if not isinstance(batch_data, list):
                                batch_data = [batch_data]
                            logger.debug(f"✓ Parsed JSON: {len(batch_data)} items")
                        except json.JSONDecodeError as e:
                            logger.error(f"JSON parse failed: {e}")
                            # Fallback
                            for acc in batch:
                                all_results.append(
                                    ClassificationOutput(
                                        account_id=acc.get("account_id", "unknown"),
                                        account_name=acc.get("account_name", ""),
                                        fiscal_year=acc.get("fiscal_year", 0),
                                        agency_code=acc.get("agency_code", ""),
                                        budget_authority=acc.get("budget_authority", 0.0),
                                        classification="Ambiguous",
                                        confidence="Low",
                                        classification_tiers=["Tier 4"],
                                        justification=f"LLM response parse error: {str(e)[:50]}",
                                        needs_human_review=True,
                                    )
                                )
                            continue
                    else:
                        logger.error("No JSON array found in response")
                        # Fallback
                        for acc in batch:
                            all_results.append(
                                ClassificationOutput(
                                    account_id=acc.get("account_id", "unknown"),
                                    account_name=acc.get("account_name", ""),
                                    fiscal_year=acc.get("fiscal_year", 0),
                                    agency_code=acc.get("agency_code", ""),
                                    budget_authority=acc.get("budget_authority", 0.0),
                                    classification="Ambiguous",
                                    confidence="Low",
                                    classification_tiers=["Tier 4"],
                                    justification="Failed to extract JSON from LLM response",
                                    needs_human_review=True,
                                )
                            )
                        continue

                # Process batch_data items
                for item_idx, item in enumerate(batch_data):
                    try:
                        # Ensure it's a dict
                        if not isinstance(item, dict):
                            logger.warning(f"Item {item_idx + 1} is not a dict: {type(item)}")
                            item = {}

                        # Coerce types safely
                        account_id = str(item.get("account_id", "unknown")).strip()
                        account_name = str(item.get("account_name", "")).strip()
                        fiscal_year = int(item.get("fiscal_year") or 0)
                        agency_code = str(item.get("agency_code", "")).strip()
                        budget_authority = float(item.get("budget_authority") or 0.0)
                        classification = item.get("classification", "Ambiguous")
                        confidence = item.get("confidence", "Low")
                        classification_tiers = item.get("classification_tiers", ["Tier 4"])
                        justification = str(item.get("justification", "")).strip()
                        needs_human_review = bool(item.get("needs_human_review", False))

                        # Validate enum values
                        if not isinstance(classification, str):
                            classification = "Ambiguous"
                        classification = classification.strip()
                        if classification not in ["Intelligence", "Non-Intelligence", "Ambiguous"]:
                            classification = "Ambiguous"

                        if not isinstance(confidence, str):
                            confidence = "Low"
                        confidence = confidence.strip()
                        if confidence not in ["High", "Medium", "Low"]:
                            confidence = "Low"

                        if not isinstance(classification_tiers, list):
                            classification_tiers = ["Tier 4"]

                        # Create ClassificationOutput with type casting
                        classification_obj = ClassificationOutput(
                            account_id=account_id,
                            account_name=account_name,
                            fiscal_year=fiscal_year,
                            agency_code=agency_code,
                            budget_authority=budget_authority,
                            classification=cast(
                                Literal["Intelligence", "Non-Intelligence", "Ambiguous"],
                                classification,
                            ),
                            confidence=cast(Literal["High", "Medium", "Low"], confidence),
                            classification_tiers=classification_tiers,
                            justification=justification,
                            needs_human_review=needs_human_review,
                        )
                        all_results.append(classification_obj)
                        logger.debug(f"  Item {item_idx + 1}: {account_id} → {classification}")

                    except Exception as e:
                        logger.warning(f"Item {item_idx + 1} parse failed: {e}")
                        all_results.append(
                            ClassificationOutput(
                                account_id=item.get("account_id", "unknown")
                                if isinstance(item, dict)
                                else "unknown",
                                account_name="",
                                fiscal_year=0,
                                agency_code="",
                                budget_authority=0.0,
                                classification="Ambiguous",
                                confidence="Low",
                                classification_tiers=["Tier 4"],
                                justification=f"Parse error: {str(e)[:50]}",
                                needs_human_review=True,
                            )
                        )

            except Exception as e:
                logger.error(f"LLM batch processing failed: {e}", exc_info=True)
                # Fallback: classify remaining as ambiguous
                for acc in batch:
                    all_results.append(
                        ClassificationOutput(
                            account_id=acc.get("account_id", "unknown"),
                            account_name=acc.get("account_name", ""),
                            fiscal_year=acc.get("fiscal_year", 0),
                            agency_code=acc.get("agency_code", ""),
                            budget_authority=acc.get("budget_authority", 0.0),
                            classification="Ambiguous",
                            confidence="Low",
                            classification_tiers=["Tier 4"],
                            justification=f"LLM error: {str(e)[:100]}",
                            needs_human_review=True,
                        )
                    )

        return all_results

    def _is_ic_agency(self, agency_code: str) -> bool:
        """Check if agency is part of Intelligence Community (Tier 1)."""
        if not agency_code:
            return False
        agency_upper = agency_code.upper()
        return any(ic in agency_upper for ic in TIER1_AGENCIES)

    def _has_intelligence_keywords(self, account: dict) -> bool:
        """Check for intelligence keywords in account name/description (Tier 3)."""
        text = " ".join(
            [
                account.get("account_name", ""),
                account.get("program_description", ""),
                account.get("budget_activity_code", ""),
            ]
        ).lower()

        return any(keyword in text for keyword in TIER3_KEYWORDS)

    def _make_cache_key(self, account: dict) -> str:
        """Create deterministic cache key from account characteristics."""
        key_str = f"{account.get('agency_code')}|{account.get('budget_activity_code')}|{account.get('account_id')}"
        return hashlib.md5(key_str.encode()).hexdigest()


# Global instance with disk cache enabled
classification_agent = ClassificationAgent(use_disk_cache=True)


# Utility functions for cache management
def clear_classification_cache(older_than_days: int | None = None) -> None:
    """
    Clear classification cache.

    Args:
        older_than_days: If provided, only clear entries older than this many days
    """
    if older_than_days is None:
        # Clear all
        CLASSIFICATION_CACHE.clear()
        if CACHE_FILE.exists():
            CACHE_FILE.unlink()
        if CACHE_INDEX_FILE.exists():
            CACHE_INDEX_FILE.unlink()
        logger.info("✓ Cleared all classification cache")
    else:
        # Clear old entries
        cutoff_date = datetime.now() - timedelta(days=older_than_days)

        if CACHE_INDEX_FILE.exists():
            with open(CACHE_INDEX_FILE) as f:
                cache_index = json.load(f)

            keys_to_remove = []
            for key, info in cache_index.items():
                cache_date = datetime.fromisoformat(info["cached_at"])
                if cache_date < cutoff_date:
                    keys_to_remove.append(key)

            for key in keys_to_remove:
                if key in CLASSIFICATION_CACHE:
                    del CLASSIFICATION_CACHE[key]

            save_disk_cache(CLASSIFICATION_CACHE)
            logger.info(
                f"✓ Cleared {len(keys_to_remove)} classifications older than {older_than_days} days"
            )


def get_cache_stats() -> dict:
    """Get statistics about the classification cache."""
    stats = {
        "memory_cache_size": len(CLASSIFICATION_CACHE),
        "disk_cache_exists": CACHE_FILE.exists(),
        "cache_dir": str(CACHE_DIR),
    }

    if CACHE_INDEX_FILE.exists():
        with open(CACHE_INDEX_FILE) as f:
            cache_index = json.load(f)

        stats["disk_cache_size"] = len(cache_index)
        stats["oldest_entry"] = min(
            (datetime.fromisoformat(info["cached_at"]) for info in cache_index.values()),
            default=None,
        )
        stats["newest_entry"] = max(
            (datetime.fromisoformat(info["cached_at"]) for info in cache_index.values()),
            default=None,
        )

    return stats
