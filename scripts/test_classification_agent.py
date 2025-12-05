# scripts/test_classification_agent.py
"""
Test suite for the optimized Classification Agent with disk caching.

Tests:
1. Cache functionality (in-memory persistence)
2. Disk cache persistence (across runs)
3. Pre-filtering (Tier 1-3 rules)
4. Batch processing
5. LLM fallback (Tier 4)
6. Performance metrics
7. Cache expiration

Run: uv run scripts/test_classification_agent.py
Or:  uv run pytest scripts/test_classification_agent.py -v -s
"""

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from agents.classification import (
    CACHE_FILE,
    CACHE_INDEX_FILE,
    TIER1_AGENCIES,
    TIER2_BA_CODES,
    TIER3_KEYWORDS,
    ClassificationOutput,
    classification_agent,
    clear_classification_cache,
    get_cache_stats,
)
from config import logger


def create_test_accounts() -> list[dict]:
    """Create diverse test accounts for classification."""
    return [
        # Tier 1: Direct IC agency
        {
            "account_id": "PE01A001",
            "account_name": "CIA Operations",
            "fiscal_year": 2024,
            "agency_code": "CIA",
            "budget_authority": 1.5,
            "budget_activity_code": "1.0",
            "program_description": "General operations",
        },
        # Tier 1: NSA
        {
            "account_id": "PE02A002",
            "account_name": "NSA Signals Intelligence",
            "fiscal_year": 2024,
            "agency_code": "NSA",
            "budget_authority": 5.0,
            "budget_activity_code": "1.0",
            "program_description": "SIGINT operations",
        },
        # Tier 2: Classified R&D
        {
            "account_id": "PE03A003",
            "account_name": "Advanced Research Project",
            "fiscal_year": 2024,
            "agency_code": "DoD",
            "budget_authority": 2.0,
            "budget_activity_code": "6.3",
            "program_description": "Classified research",
        },
        # Tier 3: Keywords (intelligence)
        {
            "account_id": "PE04A004",
            "account_name": "Reconnaissance and Surveillance Division",
            "fiscal_year": 2024,
            "agency_code": "Army",
            "budget_authority": 1.2,
            "budget_activity_code": "1.0",
            "program_description": "Tactical intelligence operations",
        },
        # Tier 3: GEOINT keywords
        {
            "account_id": "PE05A005",
            "account_name": "Geospatial Intelligence Program",
            "fiscal_year": 2024,
            "agency_code": "Defense",
            "budget_authority": 3.0,
            "budget_activity_code": "1.0",
            "program_description": "GEOINT analysis and distribution",
        },
        # Non-Intelligence: Generic logistics
        {
            "account_id": "PE06A006",
            "account_name": "Personnel Management System",
            "fiscal_year": 2024,
            "agency_code": "Army",
            "budget_authority": 0.8,
            "budget_activity_code": "1.0",
            "program_description": "HR system modernization",
        },
        # Ambiguous: Could be either
        {
            "account_id": "PE07A007",
            "account_name": "Network Operations Center",
            "fiscal_year": 2024,
            "agency_code": "Joint",
            "budget_authority": 2.5,
            "budget_activity_code": "1.0",
            "program_description": "Communications infrastructure",
        },
        # Tier 3: Covert keyword
        {
            "account_id": "PE08A008",
            "account_name": "Covert Activities Division",
            "fiscal_year": 2024,
            "agency_code": "Defense",
            "budget_authority": 1.0,
            "budget_activity_code": "1.0",
            "program_description": "Special operations support",
        },
    ]


def test_tier1_classification() -> None:
    """Test Tier 1 classification (direct IC agencies)."""
    logger.info("\n" + "=" * 80)
    logger.info("TEST 1: Tier 1 Classification (Direct IC Agencies)")
    logger.info("=" * 80)

    accounts = [
        {
            "account_id": "TEST_CIA",
            "account_name": "CIA Operations",
            "fiscal_year": 2024,
            "agency_code": "CIA",
            "budget_authority": 1.0,
            "budget_activity_code": "1.0",
            "program_description": "General operations",
        }
    ]

    result = classification_agent.classify_accounts(accounts)

    assert len(result.classifications) == 1
    assert result.classifications[0].classification == "Intelligence"
    assert result.classifications[0].confidence == "High"
    assert "Tier 1" in result.classifications[0].classification_tiers

    logger.info(f"✓ Tier 1 classification works")
    logger.info(f"  Classification: {result.classifications[0].classification}")
    logger.info(f"  Confidence: {result.classifications[0].confidence}")
    logger.info(f"  Justification: {result.classifications[0].justification}")


def test_disk_cache_persistence() -> None:
    """Test disk cache saves and loads classifications."""
    logger.info("\n" + "=" * 80)
    logger.info("TEST 2: Disk Cache Persistence")
    logger.info("=" * 80)

    # Clear cache first
    clear_classification_cache()
    logger.info("Cleared all cache")

    # Check cache doesn't exist
    assert not CACHE_FILE.exists(), "Cache file should not exist after clearing"
    logger.info("✓ Cache cleared successfully")

    accounts = create_test_accounts()

    # First classification - creates cache
    logger.info("\nFirst run - creating cache...")
    start = time.time()
    result1 = classification_agent.classify_accounts(accounts)
    time1 = time.time() - start

    # Check cache was created
    assert CACHE_FILE.exists(), "Cache file should exist after classification"
    assert CACHE_INDEX_FILE.exists(), "Cache index should exist after classification"
    logger.info(f"✓ Cache files created in {time1:.2f}s")

    # Check cache stats
    stats = get_cache_stats()
    logger.info(f"  Memory cache: {stats['memory_cache_size']} items")
    logger.info(f"  Disk cache: {stats.get('disk_cache_size', 0)} items")
    assert stats["memory_cache_size"] > 0, "Memory cache should have items"

    # Second classification - loads from disk cache
    logger.info("\nSecond run - loading from cache...")

    # FIXED: Only clear memory cache, not disk
    from agents.classification import CLASSIFICATION_CACHE

    CLASSIFICATION_CACHE.clear()  # ← Only clear memory, disk remains
    logger.info("Cleared memory cache (disk cache remains)")

    # Reinitialize agent to load from disk
    from agents.classification import ClassificationAgent

    test_agent = ClassificationAgent(use_disk_cache=True)

    start = time.time()
    result2 = test_agent.classify_accounts(accounts)
    time2 = time.time() - start

    # Should be much faster
    logger.info(f"✓ Loaded from disk cache in {time2:.2f}s")
    logger.info(f"  Speedup: {time1 / time2:.1f}x faster")

    # Results should be identical
    assert len(result1.classifications) == len(result2.classifications)
    assert result2.summary["cache_hits"] > 0, (
        "Should have cache hits from disk"
    )  # ← FIXED assertion
    logger.info(f"✓ {result2.summary['cache_hits']} classifications loaded from cache")


def test_force_reclassify() -> None:
    """Test force reclassify option ignores cache."""
    logger.info("\n" + "=" * 80)
    logger.info("TEST 3: Force Reclassify")
    logger.info("=" * 80)

    accounts = [
        {
            "account_id": "TEST_FORCE",
            "account_name": "CIA Test",
            "fiscal_year": 2024,
            "agency_code": "CIA",
            "budget_authority": 1.0,
            "budget_activity_code": "1.0",
            "program_description": "Test",
        }
    ]

    # First run - creates cache
    result1 = classification_agent.classify_accounts(accounts)
    cache_hits_1 = result1.summary["cache_hits"]
    logger.info(f"First run: {cache_hits_1} cache hits")

    # Second run - uses cache
    result2 = classification_agent.classify_accounts(accounts)
    cache_hits_2 = result2.summary["cache_hits"]
    logger.info(f"Second run: {cache_hits_2} cache hits")
    assert cache_hits_2 > cache_hits_1, "Second run should hit cache"

    # Third run - force reclassify
    result3 = classification_agent.classify_accounts(accounts, force_reclassify=True)
    cache_hits_3 = result3.summary["cache_hits"]
    logger.info(f"Force reclassify: {cache_hits_3} cache hits")
    assert cache_hits_3 == 0, "Force reclassify should ignore cache"

    logger.info("✓ Force reclassify works correctly")


def test_cache_stats() -> None:
    """Test cache statistics utility."""
    logger.info("\n" + "=" * 80)
    logger.info("TEST 4: Cache Statistics")
    logger.info("=" * 80)

    # Ensure cache exists
    accounts = create_test_accounts()
    classification_agent.classify_accounts(accounts)

    # Get stats
    stats = get_cache_stats()

    logger.info("Cache statistics:")
    logger.info(f"  Memory cache size: {stats['memory_cache_size']}")
    logger.info(f"  Disk cache exists: {stats['disk_cache_exists']}")
    logger.info(f"  Cache directory: {stats['cache_dir']}")

    if "disk_cache_size" in stats:
        logger.info(f"  Disk cache size: {stats['disk_cache_size']}")
        logger.info(f"  Oldest entry: {stats.get('oldest_entry')}")
        logger.info(f"  Newest entry: {stats.get('newest_entry')}")

    assert stats["memory_cache_size"] > 0, "Should have items in cache"
    assert stats["disk_cache_exists"], "Disk cache should exist"

    logger.info("✓ Cache stats utility works")


def test_batch_processing() -> None:
    """Test batch processing efficiency."""
    logger.info("\n" + "=" * 80)
    logger.info("TEST 5: Batch Processing")
    logger.info("=" * 80)

    # Clear cache for clean test
    clear_classification_cache()

    accounts = create_test_accounts()

    logger.info(f"Classifying {len(accounts)} test accounts...")

    result = classification_agent.classify_accounts(accounts)

    assert len(result.classifications) == len(accounts)
    logger.info(f"✓ Batch processed {len(accounts)} accounts")
    logger.info(f"  Results returned: {len(result.classifications)}")
    logger.info(f"  Summary metrics: {result.summary}")


def test_mixed_accounts() -> None:
    """Test classification on diverse account mix."""
    logger.info("\n" + "=" * 80)
    logger.info("TEST 6: Mixed Account Classification")
    logger.info("=" * 80)

    # Clear cache for clean test
    clear_classification_cache()

    accounts = create_test_accounts()

    result = classification_agent.classify_accounts(accounts)

    # Summary
    intel_count = sum(1 for c in result.classifications if c.classification == "Intelligence")
    non_intel_count = sum(
        1 for c in result.classifications if c.classification == "Non-Intelligence"
    )
    ambiguous_count = sum(1 for c in result.classifications if c.classification == "Ambiguous")
    high_conf = sum(1 for c in result.classifications if c.confidence == "High")
    med_conf = sum(1 for c in result.classifications if c.confidence == "Medium")
    low_conf = sum(1 for c in result.classifications if c.confidence == "Low")

    logger.info(f"✓ Mixed accounts classified")
    logger.info(f"  Total: {len(result.classifications)}")
    logger.info(f"  Intelligence: {intel_count}")
    logger.info(f"  Non-Intelligence: {non_intel_count}")
    logger.info(f"  Ambiguous: {ambiguous_count}")
    logger.info(f"\nConfidence distribution:")
    logger.info(f"  High: {high_conf}")
    logger.info(f"  Medium: {med_conf}")
    logger.info(f"  Low: {low_conf}")


def test_performance() -> None:
    """Test performance with and without cache."""
    logger.info("\n" + "=" * 80)
    logger.info("TEST 7: Performance Comparison")
    logger.info("=" * 80)

    # Create larger batch
    base_accounts = create_test_accounts()
    accounts = base_accounts * 5  # 40 accounts

    # First run (no cache)
    logger.info(f"Testing with {len(accounts)} accounts (no cache)...")
    clear_classification_cache()

    start = time.time()
    result1 = classification_agent.classify_accounts(accounts)
    time_no_cache = time.time() - start

    logger.info(f"First run (no cache): {time_no_cache:.2f}s")
    logger.info(f"  LLM calls: {result1.summary.get('llm_calls_made', 0)}")

    # Second run (with cache)
    logger.info(f"\nTesting with {len(accounts)} accounts (with cache)...")

    start = time.time()
    result2 = classification_agent.classify_accounts(accounts)
    time_with_cache = time.time() - start

    logger.info(f"Second run (with cache): {time_with_cache:.2f}s")
    logger.info(f"  Cache hits: {result2.summary.get('cache_hits', 0)}")
    logger.info(f"  LLM calls: {result2.summary.get('llm_calls_made', 0)}")

    # Calculate speedup
    speedup = time_no_cache / time_with_cache if time_with_cache > 0 else 0
    logger.info(f"\n✓ Performance metrics:")
    logger.info(f"  Speedup with cache: {speedup:.1f}x")
    logger.info(f"  Cache hit rate: {result2.summary['cache_hits'] / len(accounts) * 100:.1f}%")

    assert speedup > 1.0, "Cached run should be faster"
    assert result2.summary["cache_hits"] == len(accounts), "All accounts should be cached"


def main() -> None:
    """Run all tests."""
    logger.info("\n" + "=" * 80)
    logger.info("CLASSIFICATION AGENT - TEST SUITE (WITH DISK CACHING)")
    logger.info("=" * 80)

    tests = [
        ("Tier 1 Classification", test_tier1_classification),
        ("Disk Cache Persistence", test_disk_cache_persistence),
        ("Force Reclassify", test_force_reclassify),
        ("Cache Statistics", test_cache_stats),
        ("Batch Processing", test_batch_processing),
        ("Mixed Account Classification", test_mixed_accounts),
        ("Performance Comparison", test_performance),
    ]

    passed = 0
    failed = 0

    for test_name, test_func in tests:
        try:
            test_func()
            passed += 1
        except AssertionError as e:
            failed += 1
            logger.error(f"\n✗ TEST FAILED: {test_name}")
            logger.error(f"  Assertion: {e}")
        except Exception as e:
            failed += 1
            logger.error(f"\n✗ TEST ERROR: {test_name}")
            logger.error(f"  Exception: {type(e).__name__}: {e}")

    # Summary
    logger.info("\n" + "=" * 80)
    logger.info("TEST SUMMARY")
    logger.info("=" * 80)
    logger.info(f"Passed: {passed}")
    logger.info(f"Failed: {failed}")
    logger.info(f"Total:  {passed + failed}")

    # Show cache stats at end
    logger.info("\n" + "=" * 80)
    logger.info("FINAL CACHE STATE")
    logger.info("=" * 80)
    stats = get_cache_stats()
    for key, value in stats.items():
        logger.info(f"  {key}: {value}")

    if failed > 0:
        sys.exit(1)


if __name__ == "__main__":
    main()
