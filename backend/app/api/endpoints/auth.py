import logging
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import delete, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import get_current_user
from app.auth.jwt import (
    create_access_token,
    generate_link_token,
    generate_refresh_token,
    hash_token,
    refresh_token_expiry,
)
from app.auth.password import hash_password, verify_password
from app.core.config import settings
from app.core.limiter import (
    check_failed_logins,
    count_failed_login,
    everyone,
    limiter,
    may_email,
    per_visitor,
    visitor_key,
)
from app.db.session import get_db
from app.models.user import RefreshToken, User, UserToken
from app.schemas.user import (
    DeleteAccount,
    PasswordResetConfirm,
    PasswordResetRequest,
    SetupPassword,
    TokenResponse,
    UserCreate,
    UserLogin,
    UserOut,
    UserUpdate,
)
from app.services.email import (
    send_account_exists_email,
    send_password_reset_email,
    send_verification_email,
    send_welcome_setup_email,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/auth", tags=["auth"])


REGISTER_RESEND_COOLDOWN = timedelta(minutes=5)


async def _find_user_by_email(db: AsyncSession, email: str) -> User | None:
    result = await db.execute(
        select(User).where(func.lower(User.email) == email.lower()).order_by(User.created_at)
    )
    return result.scalars().first()


@router.post("/register", status_code=status.HTTP_202_ACCEPTED)
@limiter.limit(everyone)
@limiter.limit(per_visitor("10/hour"), key_func=visitor_key)
async def register(request: Request, body: UserCreate, db: AsyncSession = Depends(get_db)) -> dict:
    """Create a free account and email a link to set its password.

    Nobody can sign in until that link is opened, so an account always belongs to
    whoever controls the inbox. The response never reveals whether the address exists.
    """
    email = body.email.lower()
    reply = {"message": "Check your email for a link to finish creating your account."}
    now = datetime.now(timezone.utc)

    user = await _find_user_by_email(db, email)
    if user is not None and user.is_verified:
        if user.is_active and may_email("account-exists", user.email, "1/day"):
            await send_account_exists_email(user.email)
        return reply

    if user is None:
        user = User(email=email, password_hash=hash_password(secrets.token_urlsafe(32)))
        db.add(user)
        try:
            await db.flush()
        except IntegrityError:  # the same address signed up at the same moment
            await db.rollback()
            return reply
    else:
        last_sent = await db.scalar(
            select(func.max(UserToken.created_at)).where(
                UserToken.user_id == user.id, UserToken.purpose == "setup_password"
            )
        )
        if last_sent and now - last_sent < REGISTER_RESEND_COOLDOWN:
            return reply
    if not may_email("setup", email, "5/day"):
        return reply

    raw_token = generate_link_token()
    db.add(UserToken(
        user_id=user.id,
        token_hash=hash_token(raw_token),
        purpose="setup_password",
        expires_at=now + timedelta(hours=24),
    ))
    await db.commit()
    await send_welcome_setup_email(user.email, raw_token)
    return reply


@router.post("/login", response_model=TokenResponse)
async def login(request: Request, body: UserLogin, response: Response, db: AsyncSession = Depends(get_db)) -> TokenResponse:
    check_failed_logins(request)
    user = await _find_user_by_email(db, body.email)

    if user is None or not verify_password(body.password, user.password_hash):
        count_failed_login(request)
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password")
    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account disabled")

    access_token, expires_in = create_access_token(str(user.id), user.role)
    raw_refresh = generate_refresh_token()

    db.add(RefreshToken(
        user_id=user.id,
        token_hash=hash_token(raw_refresh),
        expires_at=refresh_token_expiry(),
    ))
    await db.execute(update(User).where(User.id == user.id).values(last_login=datetime.now(timezone.utc)))
    await db.commit()

    response.set_cookie(
        key="refresh_token",
        value=raw_refresh,
        httponly=True,
        secure=settings.environment == "production",
        samesite="lax",
        max_age=60 * 60 * 24 * 30,
        path="/",
    )
    return TokenResponse(access_token=access_token, expires_in=expires_in)


@router.post("/refresh", response_model=TokenResponse)
async def refresh(
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db),
) -> TokenResponse:
    raw_refresh = request.cookies.get("refresh_token")
    if not raw_refresh:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Refresh token missing")

    token_hash = hash_token(raw_refresh)
    result = await db.execute(
        select(RefreshToken).where(
            RefreshToken.token_hash == token_hash,
            RefreshToken.revoked.is_(False),
            RefreshToken.expires_at > datetime.now(timezone.utc),
        )
    )
    stored: RefreshToken | None = result.scalar_one_or_none()
    if stored is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired refresh token")

    stored.revoked = True
    user_result = await db.execute(select(User).where(User.id == stored.user_id))
    user: User = user_result.scalar_one()

    new_raw_refresh = generate_refresh_token()
    db.add(RefreshToken(
        user_id=user.id,
        token_hash=hash_token(new_raw_refresh),
        expires_at=refresh_token_expiry(),
    ))
    await db.commit()

    access_token, expires_in = create_access_token(str(user.id), user.role)
    response.set_cookie(
        key="refresh_token",
        value=new_raw_refresh,
        httponly=True,
        secure=settings.environment == "production",
        samesite="lax",
        max_age=60 * 60 * 24 * 30,
        path="/",
    )
    return TokenResponse(access_token=access_token, expires_in=expires_in)


@router.post("/setup-password")
async def setup_password(
    body: SetupPassword,
    response: Response,
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Finish sign-up. The link came by email, so using it also verifies the address."""
    token_hash = hash_token(body.token)
    result = await db.execute(
        select(UserToken).where(
            UserToken.token_hash == token_hash,
            UserToken.purpose == "setup_password",
            UserToken.used_at.is_(None),
            UserToken.expires_at > datetime.now(timezone.utc),
        )
    )
    stored = result.scalar_one_or_none()
    if not stored:
        raise HTTPException(status_code=400, detail="Invalid or expired setup link")

    result2 = await db.execute(select(User).where(User.id == stored.user_id))
    user = result2.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=400, detail="User not found")

    now = datetime.now(timezone.utc)
    user.password_hash = hash_password(body.password)
    user.is_verified = True
    await db.execute(
        update(UserToken)
        .where(
            UserToken.user_id == user.id,
            UserToken.purpose == "setup_password",
            UserToken.used_at.is_(None),
        )
        .values(used_at=now)
    )
    await db.commit()

    # Auto login — issue tokens
    raw_refresh = generate_refresh_token()
    access_token, expires_in = create_access_token(str(user.id), user.role)
    db.add(RefreshToken(
        user_id=user.id,
        token_hash=hash_token(raw_refresh),
        expires_at=refresh_token_expiry(),
    ))
    await db.commit()

    response.set_cookie(
        key="refresh_token",
        value=raw_refresh,
        httponly=True,
        secure=settings.environment == "production",
        samesite="lax",
        max_age=60 * 60 * 24 * 30,
        path="/",
    )
    return {"access_token": access_token, "token_type": "bearer", "expires_in": expires_in}


@router.post("/resend-verification")
async def resend_verification(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    if current_user.is_verified:
        return {"message": "Email already verified"}

    # Invalidate old tokens
    from sqlalchemy import update as _update
    await db.execute(
        _update(UserToken)
        .where(UserToken.user_id == current_user.id, UserToken.purpose == "verify_email")
        .values(used_at=datetime.now(timezone.utc))
    )

    raw_token = generate_link_token()
    db.add(UserToken(
        user_id=current_user.id,
        token_hash=hash_token(raw_token),
        purpose="verify_email",
        expires_at=datetime.now(timezone.utc) + timedelta(hours=24),
    ))
    await db.commit()
    await send_verification_email(current_user.email, raw_token)
    return {"message": "Verification email sent"}


@router.get("/verify/{token}")
async def verify_email(token: str, db: AsyncSession = Depends(get_db)) -> dict:
    token_hash = hash_token(token)
    result = await db.execute(
        select(UserToken).where(
            UserToken.token_hash == token_hash,
            UserToken.purpose == "verify_email",
            UserToken.used_at.is_(None),
            UserToken.expires_at > datetime.now(timezone.utc),
        )
    )
    user_token: UserToken | None = result.scalar_one_or_none()
    if user_token is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Verification link is invalid or has expired")

    user_token.used_at = datetime.now(timezone.utc)
    await db.execute(update(User).where(User.id == user_token.user_id).values(is_verified=True))
    await db.commit()
    return {"message": "Email verified. You can now log in."}


@router.get("/me", response_model=UserOut)
async def me(current_user: User = Depends(get_current_user)) -> UserOut:
    return UserOut.model_validate(current_user)


@router.patch("/me", response_model=UserOut)
async def update_me(
    body: UserUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> UserOut:
    for field, value in body.model_dump(exclude_none=True).items():
        setattr(current_user, field, value)
    await db.commit()
    await db.refresh(current_user)
    return UserOut.model_validate(current_user)


@router.post("/me/delete")
@limiter.limit("20/minute")
async def delete_me(
    request: Request,
    body: DeleteAccount,
    response: Response,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Permanently delete the account. Alerts, vehicles, fill-ups and places go with it (FK cascade)."""
    if not verify_password(body.password, current_user.password_hash):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Password is incorrect")
    if current_user.subscription_id and current_user.subscription_status != "inactive":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cancel your subscription first, or email hello@pumpr.co.uk",
        )
    await db.execute(delete(User).where(User.id == current_user.id))
    await db.commit()
    response.delete_cookie("refresh_token", path="/")
    return {"message": "Account deleted"}


@router.post("/logout")
async def logout(request: Request, response: Response, db: AsyncSession = Depends(get_db)) -> dict:
    raw_token = request.cookies.get("refresh_token")
    if raw_token:
        token_hash = hash_token(raw_token)
        result = await db.execute(select(RefreshToken).where(RefreshToken.token_hash == token_hash))
        stored: RefreshToken | None = result.scalar_one_or_none()
        if stored:
            stored.revoked = True
            await db.commit()
    response.delete_cookie("refresh_token", path="/")
    return {"message": "Logged out"}


@router.post("/password-reset", status_code=status.HTTP_202_ACCEPTED)
@limiter.limit(everyone)
@limiter.limit(per_visitor("10/hour"), key_func=visitor_key)
async def request_password_reset(request: Request, body: PasswordResetRequest, db: AsyncSession = Depends(get_db)) -> dict:
    user = await _find_user_by_email(db, body.email)
    if user and user.is_active and may_email("reset", user.email, "3/hour"):
        raw_token = generate_link_token()
        db.add(UserToken(
            user_id=user.id,
            token_hash=hash_token(raw_token),
            purpose="reset_password",
            expires_at=datetime.now(timezone.utc) + timedelta(hours=1),
        ))
        await db.commit()
        await send_password_reset_email(user.email, raw_token)
    return {"message": "If that email is registered you will receive a reset link shortly."}


@router.post("/password-reset/confirm")
async def confirm_password_reset(body: PasswordResetConfirm, db: AsyncSession = Depends(get_db)) -> dict:
    token_hash = hash_token(body.token)
    result = await db.execute(
        select(UserToken).where(
            UserToken.token_hash == token_hash,
            UserToken.purpose == "reset_password",
            UserToken.used_at.is_(None),
            UserToken.expires_at > datetime.now(timezone.utc),
        )
    )
    user_token: UserToken | None = result.scalar_one_or_none()
    if user_token is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Reset link is invalid or has expired")

    user_token.used_at = datetime.now(timezone.utc)
    await db.execute(update(RefreshToken).where(RefreshToken.user_id == user_token.user_id).values(revoked=True))
    await db.execute(update(User).where(User.id == user_token.user_id).values(password_hash=hash_password(body.new_password), is_verified=True))
    await db.commit()
    return {"message": "Password updated. Please log in with your new password."}
