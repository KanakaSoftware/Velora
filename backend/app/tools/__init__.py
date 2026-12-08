from app.tools.common import echo, get_current_date
from app.tools.design import (
    create_db_schema_entry,
    define_data_flow,
    define_system_context,
    describe_component,
    describe_design_pattern,
    document_api_contract,
    recommend_tech_stack,
)
from app.tools.project_management import (
    build_risk_matrix,
    calculate_phase_dates,
    estimate_team_composition,
    map_dependencies,
)
from app.tools.testing import (
    calculate_test_coverage,
    categorize_test_cases,
    estimate_test_effort,
    generate_test_matrix,
)
from app.tools.ui_design import (
    create_ux_flow,
    estimate_wireframe_count,
    generate_component_hierarchy,
    suggest_design_tokens,
)

__all__ = [
    # common
    "echo",
    "get_current_date",
    # project_management
    "calculate_phase_dates",
    "estimate_team_composition",
    "build_risk_matrix",
    "map_dependencies",
    # testing
    "categorize_test_cases",
    "calculate_test_coverage",
    "estimate_test_effort",
    "generate_test_matrix",
    # ui_design
    "generate_component_hierarchy",
    "create_ux_flow",
    "suggest_design_tokens",
    "estimate_wireframe_count",
    # design
    "define_system_context",
    "describe_component",
    "define_data_flow",
    "recommend_tech_stack",
    "document_api_contract",
    "create_db_schema_entry",
    "describe_design_pattern",
]
