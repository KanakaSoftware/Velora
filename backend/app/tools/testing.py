def categorize_test_cases(test_cases: list, categories: list) -> dict:
    """
    Groups test cases by testing category.

    Args:
        test_cases: List of test case descriptions.
        categories: Category for each test case — e.g. "unit", "integration",
            "e2e", "performance", "security", "smoke".

    Returns:
        dict with grouped test cases, per-category counts, and total.
    """
    grouped: dict = {}
    for tc, cat in zip(test_cases, categories):
        grouped.setdefault(cat, []).append(tc)
    return {
        "grouped": grouped,
        "counts": {cat: len(tcs) for cat, tcs in grouped.items()},
        "total": len(test_cases),
    }


def calculate_test_coverage(total_requirements: int, covered_requirements: int) -> dict:
    """
    Calculates requirement-level test coverage percentage.

    Args:
        total_requirements: Total number of requirements or user stories.
        covered_requirements: Number of requirements covered by at least one test case.

    Returns:
        dict with coverage percentage, gap count, and pass/fail status against 80% threshold.
    """
    pct = round((covered_requirements / total_requirements) * 100, 1) if total_requirements else 0.0
    return {
        "total_requirements": total_requirements,
        "covered": covered_requirements,
        "uncovered": total_requirements - covered_requirements,
        "coverage_percent": pct,
        "status": "acceptable" if pct >= 80 else "needs_improvement",
    }


def estimate_test_effort(
    test_cases_count: int,
    complexity: str,
    automation_ratio_percent: int,
) -> dict:
    """
    Estimates total testing effort in person-days.

    Args:
        test_cases_count: Total number of test cases planned.
        complexity: Overall complexity — "low", "medium", or "high".
        automation_ratio_percent: Percentage of test cases to automate (0–100).

    Returns:
        dict with manual effort, automation setup effort, and total effort in person-days.
    """
    hours_per_case = {"low": 0.5, "medium": 1.5, "high": 3.0}.get(complexity.lower(), 1.5)
    manual_cases = round(test_cases_count * (1 - automation_ratio_percent / 100))
    auto_cases = test_cases_count - manual_cases
    manual_days = round(manual_cases * hours_per_case / 8, 1)
    auto_days = round(auto_cases * hours_per_case * 2.5 / 8, 1)
    return {
        "manual_test_cases": manual_cases,
        "automated_test_cases": auto_cases,
        "manual_effort_days": manual_days,
        "automation_setup_days": auto_days,
        "total_effort_days": manual_days + auto_days,
    }


def generate_test_matrix(features: list, test_levels: list) -> dict:
    """
    Generates a feature-vs-test-level coverage matrix.

    Args:
        features: List of feature or module names.
        test_levels: List of test levels to apply across all features —
            e.g. ["unit", "integration", "e2e", "performance"].

    Returns:
        dict with a matrix mapping each feature to applicable test levels,
        feature count, and total matrix cells.
    """
    return {
        "matrix": {feature: test_levels for feature in features},
        "features_count": len(features),
        "test_levels": test_levels,
        "total_cells": len(features) * len(test_levels),
    }
