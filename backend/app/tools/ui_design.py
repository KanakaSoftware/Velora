def generate_component_hierarchy(
    page_name: str,
    components: list,
    parent_components: list,
) -> dict:
    """
    Builds a nested component tree for a given page or screen.

    Args:
        page_name: Name of the page or screen (e.g. "Dashboard", "LoginPage").
        components: Flat list of all component names on the page.
        parent_components: Parent component name for each component;
            use an empty string for root-level components.

    Returns:
        dict with a nested component_tree and total component count.
    """
    children: dict = {}
    roots: list = []
    for comp, parent in zip(components, parent_components):
        if not parent:
            roots.append(comp)
        else:
            children.setdefault(parent, []).append(comp)

    def build(node: str) -> dict:
        return {"name": node, "children": [build(c) for c in children.get(node, [])]}

    return {
        "page": page_name,
        "component_tree": [build(r) for r in roots],
        "total_components": len(components),
    }


def create_ux_flow(screens: list, transitions: list) -> dict:
    """
    Maps a user journey as an ordered sequence of screen transitions.

    Args:
        screens: Ordered list of screen names the user visits.
        transitions: Action or event that triggers each screen change
            (one fewer entry than screens; the last screen has no outgoing transition).

    Returns:
        dict with an ordered flow list, entry screen, and exit screen.
    """
    flow = [
        {
            "step": i + 1,
            "screen": screen,
            "triggered_by": transitions[i] if i < len(transitions) else None,
        }
        for i, screen in enumerate(screens)
    ]
    return {
        "entry_screen": screens[0] if screens else None,
        "exit_screen": screens[-1] if screens else None,
        "flow": flow,
        "total_screens": len(screens),
    }


def suggest_design_tokens(brand_colors: list, font_families: list) -> dict:
    """
    Suggests a design token set for the design system based on brand inputs.

    Args:
        brand_colors: List of primary brand hex codes in priority order —
            e.g. ["#1A73E8", "#34A853", "#FBBC04"].
        font_families: Font family names in priority order —
            e.g. ["Inter", "Roboto", "sans-serif"].

    Returns:
        dict with color tokens, typography scale, spacing scale, and border radius tokens.
    """
    token_names = ["primary", "secondary", "tertiary", "accent"]
    colors = {token_names[i]: c for i, c in enumerate(brand_colors[:4])}
    colors.update({
        "surface": "#FFFFFF",
        "background": "#F8F9FA",
        "error": "#D93025",
        "on_primary": "#FFFFFF",
    })
    return {
        "colors": colors,
        "typography": {
            "font_family_base": font_families[0] if font_families else "Inter",
            "font_family_fallback": ", ".join(font_families[1:]) or "sans-serif",
            "scale": {
                "xs": "0.75rem", "sm": "0.875rem", "base": "1rem",
                "lg": "1.25rem", "xl": "1.5rem", "2xl": "2rem", "3xl": "3rem",
            },
        },
        "spacing": {
            "xs": "4px", "sm": "8px", "md": "16px",
            "lg": "24px", "xl": "32px", "2xl": "48px", "3xl": "64px",
        },
        "border_radius": {"sm": "4px", "md": "8px", "lg": "16px", "full": "9999px"},
        "breakpoints": {"sm": "640px", "md": "768px", "lg": "1024px", "xl": "1280px"},
    }


def estimate_wireframe_count(pages: list, avg_components_per_page: int) -> dict:
    """
    Estimates the number of wireframes needed for the project.

    Args:
        pages: List of page or screen names to be designed.
        avg_components_per_page: Average number of distinct component variations per page.

    Returns:
        dict with wireframe counts for desktop and mobile, total, and recommended design sprint count.
    """
    desktop = len(pages) * max(1, avg_components_per_page // 3)
    mobile = round(desktop * 0.8)
    total = desktop + mobile
    return {
        "pages": pages,
        "desktop_wireframes": desktop,
        "mobile_wireframes": mobile,
        "total_wireframes": total,
        "recommended_design_sprints": max(1, round(total / 20)),
    }
