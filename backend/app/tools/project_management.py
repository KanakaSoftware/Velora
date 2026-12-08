from datetime import date, timedelta


def calculate_phase_dates(start_date: str, phase_durations_weeks: dict) -> dict:
    """
    Calculates start and end dates for each project phase sequentially.

    Args:
        start_date: Project kick-off date in ISO format (YYYY-MM-DD).
        phase_durations_weeks: Mapping of phase name to its duration in weeks,
            e.g. {"Discovery": 2, "Development": 8, "QA": 3, "Release": 1}.

    Returns:
        dict with each phase mapped to start_date and end_date, plus overall project_end_date.
    """
    current = date.fromisoformat(start_date)
    schedule: dict = {}
    for phase, weeks in phase_durations_weeks.items():
        phase_end = current + timedelta(weeks=int(weeks))
        schedule[phase] = {
            "start_date": current.isoformat(),
            "end_date": phase_end.isoformat(),
            "duration_weeks": weeks,
        }
        current = phase_end
    return {"schedule": schedule, "project_end_date": current.isoformat()}


def estimate_team_composition(
    feature_count: int,
    complexity: str,
    deadline_weeks: int,
) -> dict:
    """
    Recommends team size and role breakdown based on scope and timeline.

    Args:
        feature_count: Total number of features or user stories to deliver.
        complexity: Overall project complexity — 'low', 'medium', or 'high'.
        deadline_weeks: Available delivery window in weeks.

    Returns:
        dict with recommended roles and headcount, total team size, and estimated sprint count.
    """
    velocity_per_sprint = {"low": 10, "medium": 6, "high": 3}.get(complexity.lower(), 6)
    sprints_needed = max(1, round(feature_count / velocity_per_sprint))
    devs = max(2, round((feature_count / velocity_per_sprint) / (deadline_weeks / 2)))
    team = {
        "tech_lead": 1,
        "backend_developers": max(1, devs // 2),
        "frontend_developers": max(1, devs // 2),
        "qa_engineers": max(1, devs // 3),
        "devops_engineer": 1,
        "project_manager": 1,
    }
    return {
        "recommended_team": team,
        "total_headcount": sum(team.values()),
        "estimated_sprints": sprints_needed,
        "sprint_duration_weeks": 2,
    }


def build_risk_matrix(
    risks: list,
    probabilities: list,
    impacts: list,
    mitigations: list,
) -> dict:
    """
    Structures a prioritised risk matrix with severity scoring.

    Args:
        risks: List of risk descriptions.
        probabilities: Probability level for each risk — 'low', 'medium', or 'high'.
        impacts: Impact level for each risk — 'low', 'medium', or 'high'.
        mitigations: Mitigation strategy string for each risk.

    Returns:
        dict with a sorted risk_matrix list (highest severity first),
        overall_risk_score, and project-level risk_level.
    """
    weight = {"low": 1, "medium": 2, "high": 3}
    matrix = []
    for risk, prob, impact, mitigation in zip(risks, probabilities, impacts, mitigations):
        score = weight.get(prob.lower(), 1) * weight.get(impact.lower(), 1)
        matrix.append({
            "risk": risk,
            "probability": prob,
            "impact": impact,
            "severity_score": score,
            "priority": (
                "critical" if score >= 6
                else "high" if score >= 4
                else "medium" if score >= 2
                else "low"
            ),
            "mitigation": mitigation,
        })
    matrix.sort(key=lambda r: r["severity_score"], reverse=True)
    total = sum(r["severity_score"] for r in matrix)
    return {
        "risk_matrix": matrix,
        "overall_risk_score": total,
        "risk_level": (
            "critical" if total >= 20
            else "high" if total >= 12
            else "medium" if total >= 6
            else "low"
        ),
    }


def map_dependencies(tasks: list, depends_on: list) -> dict:
    """
    Maps task dependencies and derives the critical path via topological sort.

    Args:
        tasks: List of task or milestone names.
        depends_on: For each task, a comma-separated string of predecessor names,
            or an empty string if the task has no dependencies.

    Returns:
        dict with dependency_map, independent_tasks that can start immediately,
        and critical_path as a topologically ordered list.
    """
    dep_map: dict = {}
    for task, deps_str in zip(tasks, depends_on):
        dep_map[task] = [d.strip() for d in deps_str.split(",") if d.strip()]

    independent = [t for t, deps in dep_map.items() if not deps]
    visited: set = set()
    order: list = []

    def visit(node: str) -> None:
        if node in visited:
            return
        visited.add(node)
        for dep in dep_map.get(node, []):
            visit(dep)
        order.append(node)

    for task in tasks:
        visit(task)

    return {
        "dependency_map": dep_map,
        "independent_tasks": independent,
        "critical_path": order,
    }
