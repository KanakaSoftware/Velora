from datetime import date


def get_current_date() -> dict:
    """Returns today's date in ISO format. Use this to anchor any timeline or document date."""
    return {"date": date.today().isoformat()}


def echo(message: str) -> dict:
    """Echoes the message back — useful for testing tool connectivity."""
    return {"echo": message}
