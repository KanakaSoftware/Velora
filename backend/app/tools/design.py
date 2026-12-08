def define_system_context(
    system_name: str,
    actors: list,
    external_systems: list,
    description: str,
) -> dict:
    """
    Defines the system context showing human actors, the system boundary, and external dependencies.

    Args:
        system_name: Name of the system being designed.
        actors: List of human or external actor names that interact with the system.
        external_systems: List of external systems or services the system depends on.
        description: One-paragraph description of the system's purpose.

    Returns:
        dict with system name, actor list, external dependency list, and context summary.
    """
    return {
        "system_name": system_name,
        "description": description,
        "actors": actors,
        "external_systems": external_systems,
        "total_actors": len(actors),
        "total_external_systems": len(external_systems),
    }


def describe_component(
    name: str,
    layer: str,
    responsibilities: list,
    dependencies: list,
    technology: str,
) -> dict:
    """
    Documents a single architectural component within the system.

    Args:
        name: Component name (e.g. "AuthService", "APIGateway").
        layer: Architectural layer — e.g. "presentation", "application", "domain", "infrastructure".
        responsibilities: List of things this component is responsible for.
        dependencies: List of other components or services this component depends on.
        technology: Primary technology or framework used (e.g. "FastAPI", "PostgreSQL").

    Returns:
        dict with the component's full definition.
    """
    return {
        "component": name,
        "layer": layer,
        "technology": technology,
        "responsibilities": responsibilities,
        "dependencies": dependencies,
        "responsibility_count": len(responsibilities),
    }


def define_data_flow(
    source: str,
    destination: str,
    data_description: str,
    protocol: str,
    direction: str,
) -> dict:
    """
    Documents a data flow between two components or actors.

    Args:
        source: Name of the source component or actor.
        destination: Name of the destination component or service.
        data_description: What data is being transferred (e.g. "User credentials", "JWT token").
        protocol: Communication protocol — e.g. "REST/HTTPS", "gRPC", "WebSocket", "Pub/Sub".
        direction: Flow direction — "request-response", "event", "stream", or "batch".

    Returns:
        dict describing the data flow edge.
    """
    return {
        "source": source,
        "destination": destination,
        "data": data_description,
        "protocol": protocol,
        "direction": direction,
    }


def recommend_tech_stack(
    layer: str,
    options_considered: list,
    recommended: str,
    rationale: str,
) -> dict:
    """
    Documents a technology decision for a specific architecture layer.

    Args:
        layer: Architecture layer or concern (e.g. "Backend API", "Database", "Message Queue").
        options_considered: List of technologies evaluated (e.g. ["FastAPI", "Django", "Flask"]).
        recommended: The chosen technology.
        rationale: Reason for the choice — performance, ecosystem, team skills, cost, etc.

    Returns:
        dict with the technology decision record (TDR).
    """
    return {
        "layer": layer,
        "options_considered": options_considered,
        "recommended": recommended,
        "rationale": rationale,
        "alternatives_count": len(options_considered) - 1,
    }


def document_api_contract(
    endpoint: str,
    method: str,
    description: str,
    request_fields: list,
    response_fields: list,
    auth_required: bool,
) -> dict:
    """
    Documents an API contract for a REST endpoint.

    Args:
        endpoint: URL path (e.g. "/api/v1/users/{id}").
        method: HTTP method — "GET", "POST", "PUT", "PATCH", or "DELETE".
        description: What this endpoint does.
        request_fields: List of request body or query parameter names.
        response_fields: List of response body field names.
        auth_required: Whether the endpoint requires authentication.

    Returns:
        dict with the full API contract definition.
    """
    return {
        "endpoint": endpoint,
        "method": method.upper(),
        "description": description,
        "request_schema": {"fields": request_fields, "count": len(request_fields)},
        "response_schema": {"fields": response_fields, "count": len(response_fields)},
        "auth_required": auth_required,
    }


def create_db_schema_entry(
    table_name: str,
    columns: list,
    column_types: list,
    primary_key: str,
    foreign_keys: list,
) -> dict:
    """
    Defines a database table schema entry.

    Args:
        table_name: Name of the table (e.g. "users", "orders").
        columns: List of column names.
        column_types: SQL data type for each column (e.g. "VARCHAR(255)", "INTEGER", "TIMESTAMP").
        primary_key: Name of the primary key column.
        foreign_keys: List of foreign key strings in format "column -> table.column".

    Returns:
        dict with the full table schema definition.
    """
    return {
        "table": table_name,
        "columns": [{"name": c, "type": t} for c, t in zip(columns, column_types)],
        "primary_key": primary_key,
        "foreign_keys": foreign_keys,
        "column_count": len(columns),
    }


def describe_design_pattern(
    pattern_name: str,
    category: str,
    intent: str,
    applicability: list,
    participants: list,
    consequences: list,
) -> dict:
    """
    Documents an applicable design pattern for the system.

    Args:
        pattern_name: Name of the pattern (e.g. "Repository", "CQRS", "Saga", "Factory").
        category: GoF or architectural category — "creational", "structural",
            "behavioral", or "architectural".
        intent: One-sentence description of the pattern's purpose.
        applicability: List of conditions where this pattern applies in this system.
        participants: List of classes or components that play a role in this pattern.
        consequences: List of trade-offs — benefits and drawbacks.

    Returns:
        dict with the full pattern documentation entry.
    """
    return {
        "pattern": pattern_name,
        "category": category,
        "intent": intent,
        "applicability": applicability,
        "participants": participants,
        "consequences": consequences,
        "applicability_count": len(applicability),
    }
