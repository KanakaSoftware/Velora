"""Startup check of the auth settings: a wrong provider, missing value or bad discovery URL stops the server."""

from urllib.parse import urlparse

from app.core.auth import oauth
from app.core.config import settings
from app.core.logging_config import get_logger

logger = get_logger(__name__)

PROVIDERS = ("single", "oauth")
REQUIRED = {
    "single": ("SINGLE_USER_EMAIL", "SINGLE_USER_PASSWORD"),
    "oauth": ("OAUTH_CLIENT_ID", "OAUTH_CLIENT_SECRET", "OAUTH_DISCOVERY_URL"),
}
# Entra endpoints that accept any tenant's users; only a tenant ID is allowed in their place.
ENTRA_HOST = "login.microsoftonline.com"
ENTRA_MULTI_TENANT_SEGMENTS = {"common", "organizations", "consumers"}


def _entra_tenant() -> str:
    """The tenant segment of an Entra discovery URL (the first path part), lowercased."""
    path = urlparse(settings.OAUTH_DISCOVERY_URL).path
    return path.strip("/").split("/", 1)[0].lower()


async def check_auth_config() -> None:
    """Raise RuntimeError naming the problem when the auth settings can't work."""
    provider = settings.AUTH_PROVIDER
    if provider not in PROVIDERS:
        raise RuntimeError(f'AUTH_PROVIDER must be "single" or "oauth", got "{provider}".')
    for name in REQUIRED[provider]:
        if not getattr(settings, name).strip():
            raise RuntimeError(f"{name} is required when AUTH_PROVIDER={provider}.")

    if provider == "single":
        if "@" not in settings.SINGLE_USER_EMAIL:
            raise RuntimeError("SINGLE_USER_EMAIL must be an email address.")
        logger.info("auth.configured", provider=provider)
        return

    if not settings.OAUTH_DISCOVERY_URL.startswith("https://"):
        raise RuntimeError("OAUTH_DISCOVERY_URL must start with https://.")
    host = oauth.discovery_host()
    if host == ENTRA_HOST and _entra_tenant() in ENTRA_MULTI_TENANT_SEGMENTS:
        raise RuntimeError(
            "OAUTH_DISCOVERY_URL must use your Entra tenant ID; multi-tenant endpoints are not supported."
        )
    try:
        await oauth.load_discovery()
    except oauth.DiscoveryMultiTenant as exc:
        raise RuntimeError(
            "OAUTH_DISCOVERY_URL is a multi-tenant endpoint; use your tenant's own discovery URL."
        ) from exc
    except oauth.DiscoveryInvalid as exc:
        raise RuntimeError(
            f"OAUTH_DISCOVERY_URL doesn't point to an OpenID Connect discovery document ({exc})."
        ) from exc
    except oauth.DiscoveryUnreachable as exc:
        logger.warning("auth.discovery_unreachable", discovery_host=host, error=str(exc))

    if settings.OAUTH_REDIRECT_URI:
        logger.info("auth.redirect_uri", redirect_uri=settings.OAUTH_REDIRECT_URI)
    else:
        logger.info("auth.redirect_uri", derived_from_request=True)
    logger.info("auth.configured", provider=provider, discovery_host=host)
