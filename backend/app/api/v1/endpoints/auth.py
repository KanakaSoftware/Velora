"""Sign-in routes: provider config, single-account login, OAuth start/callback/exchange, refresh and logout."""

from fastapi import APIRouter, HTTPException, Request, Response, status
from fastapi.responses import JSONResponse, RedirectResponse
from starlette.concurrency import run_in_threadpool

from app.core.auth import oauth, refresh_store, single_user
from app.core.auth.tokens import ACCESS_TOKEN_SECONDS, issue_access_token
from app.core.config import settings
from app.core.logging_config import get_logger
from app.schemas.auth import AuthConfigOut, ExchangeIn, LoginIn, TokenOut

logger = get_logger(__name__)

router = APIRouter()

REFRESH_COOKIE = "velora_refresh"
OAUTH_COOKIE = "velora_oauth"
COOKIE_PATH = "/v1/auth"
OAUTH_COOKIE_SECONDS = 600

LOGIN_FAILED_DETAIL = "That email and password don't match."
LOGIN_LOCKED_DETAIL = "Too many failed attempts. Try again in a few minutes."
CODE_EXPIRED_DETAIL = "Sign-in link expired. Please sign in again."
SESSION_EXPIRED_DETAIL = "Session expired"


def _require_provider(provider: str) -> None:
    """404 unless the server runs this provider."""
    if settings.AUTH_PROVIDER != provider:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not found.")


def _set_cookie(response: Response, name: str, value: str, max_age: int) -> None:
    """Set one of our httpOnly, Lax cookies scoped to the auth routes."""
    response.set_cookie(
        name, value, max_age=max_age, path=COOKIE_PATH, httponly=True, samesite="lax",
        secure=settings.APP_ENV == "production",
    )


def _clear_cookie(response: Response, name: str) -> None:
    """Remove one of our cookies."""
    response.delete_cookie(
        name, path=COOKIE_PATH, httponly=True, samesite="lax", secure=settings.APP_ENV == "production"
    )


def _signed_in(response: Response, email: str, refresh_token: str | None) -> TokenOut:
    """The token response; sets the refresh cookie when there is a new refresh token."""
    if refresh_token is not None:
        _set_cookie(response, REFRESH_COOKIE, refresh_token, refresh_store.REFRESH_TOKEN_SECONDS)
    return TokenOut(access_token=issue_access_token(email), expires_in=ACCESS_TOKEN_SECONDS, email=email.lower())


def _frontend_redirect(path: str) -> RedirectResponse:
    """302 to a page of the frontend, clearing the OAuth state cookie."""
    response = RedirectResponse(f"{settings.CORS_ORIGINS.rstrip('/')}{path}", status_code=status.HTTP_302_FOUND)
    _clear_cookie(response, OAUTH_COOKIE)
    return response


@router.get("/config", response_model=AuthConfigOut)
def auth_config() -> AuthConfigOut:
    """Which sign-in the frontend shows."""
    if settings.AUTH_PROVIDER == "oauth":
        return AuthConfigOut(provider="oauth", provider_name=oauth.provider_name())
    return AuthConfigOut(provider="single", provider_name=None)


@router.post("/login", response_model=TokenOut)
async def login(body: LoginIn, request: Request, response: Response) -> TokenOut:
    """Single-account sign-in, throttled per client IP."""
    _require_provider("single")
    ip = request.client.host if request.client else "unknown"
    if single_user.is_locked(ip):
        logger.warning("auth.login_failed", email=body.email, ip=ip, locked=True)
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=LOGIN_LOCKED_DETAIL)
    if not single_user.check_credentials(body.email, body.password):
        single_user.record_failure(ip)
        logger.warning("auth.login_failed", email=body.email, ip=ip)
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=LOGIN_FAILED_DETAIL)
    single_user.clear_failures(ip)
    email = single_user.account_email()
    logger.info("auth.login_succeeded", email=body.email, ip=ip)
    refresh_token = await run_in_threadpool(refresh_store.create, email)
    return _signed_in(response, email, refresh_token)


@router.get("/oauth/start")
async def oauth_start(request: Request) -> RedirectResponse:
    """Send the browser to the provider's sign-in page."""
    _require_provider("oauth")
    redirect_uri = settings.OAUTH_REDIRECT_URI or str(request.url_for("oauth_callback"))
    try:
        url, state_cookie = await oauth.start(redirect_uri)
    except oauth.OAuthFailure as exc:
        logger.warning("auth.oauth_failed", case=exc.case, issuer_host=oauth.issuer_host())
        return _frontend_redirect(f"/sign-in?error={exc.redirect_error}")
    response = RedirectResponse(url, status_code=status.HTTP_302_FOUND)
    _set_cookie(response, OAUTH_COOKIE, state_cookie, OAUTH_COOKIE_SECONDS)
    return response


@router.get("/callback", name="oauth_callback")
async def oauth_callback(
    request: Request, code: str | None = None, state: str | None = None, error: str | None = None
) -> RedirectResponse:
    """Finish the provider sign-in and hand the frontend a one-time code."""
    _require_provider("oauth")
    try:
        email = await oauth.finish(code, state, error, request.cookies.get(OAUTH_COOKIE))
    except oauth.OAuthFailure as exc:
        logger.warning("auth.oauth_failed", case=exc.case, issuer_host=oauth.issuer_host())
        return _frontend_redirect(f"/sign-in?error={exc.redirect_error}")
    logger.info("auth.oauth_succeeded", email=email, issuer_host=oauth.issuer_host())
    return _frontend_redirect(f"/auth/complete?code={oauth.issue_code(email)}")


@router.post("/exchange", response_model=TokenOut)
async def exchange(body: ExchangeIn, response: Response) -> TokenOut:
    """Trade the one-time code from the callback for tokens."""
    _require_provider("oauth")
    email = oauth.redeem_code(body.code)
    if email is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=CODE_EXPIRED_DETAIL)
    refresh_token = await run_in_threadpool(refresh_store.create, email)
    return _signed_in(response, email, refresh_token)


@router.post("/refresh", response_model=TokenOut)
async def refresh(request: Request, response: Response):
    """A new access token for the refresh cookie, rotating it (no rotation inside the grace window)."""
    token = request.cookies.get(REFRESH_COOKIE)
    try:
        if not token:
            raise refresh_store.InvalidRefreshToken("missing")
        email, new_token = await run_in_threadpool(refresh_store.rotate, token)
    except refresh_store.InvalidRefreshToken:
        expired = JSONResponse(status_code=status.HTTP_401_UNAUTHORIZED, content={"detail": SESSION_EXPIRED_DETAIL})
        _clear_cookie(expired, REFRESH_COOKIE)
        return expired
    return _signed_in(response, email, new_token)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(request: Request) -> Response:
    """End the session server-side and clear the refresh cookie."""
    token = request.cookies.get(REFRESH_COOKIE)
    if token:
        await run_in_threadpool(refresh_store.revoke, token)
    response = Response(status_code=status.HTTP_204_NO_CONTENT)
    _clear_cookie(response, REFRESH_COOKIE)
    return response
