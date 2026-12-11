import secrets
from datetime import UTC, datetime
from typing import Annotated

from app.api.dependencies import DatabaseSession
from app.core.config import settings
from app.core.security import create_access_token, get_password_hash
from app.models.recovery_token import ConsumedRecoveryToken
from app.models.user import User
from app.schemas.user import (
    Token,
    UserCreate,
    UserLogin,
    UserRecoveryGenerationResponse,
    UserRecoveryRequestInternal,
    UserRecoveryStatusInternal,
    UserRecoveryStatusResponse,
    UserResetPasswordInternal,
    UserResponse,
)
from app.services.user_service import (
    authenticate_user,
    create_user,
    get_user_by_login,
)
from fastapi import APIRouter, Depends, Header, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError

router = APIRouter()


def require_recovery_service_secret(
    service_secret: str | None,
) -> None:
    if service_secret is None or not secrets.compare_digest(
        service_secret, settings.RECOVERY_SERVICE_SECRET
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Credencial de serviço inválida",
        )


@router.post(
    "/prepare-recovery-internal",
    response_model=UserRecoveryGenerationResponse,
)
async def prepare_recovery_internal(
    payload: UserRecoveryRequestInternal,
    db: DatabaseSession,
    service_secret: Annotated[str | None, Header(alias="X-Internal-Secret")] = None,
) -> UserRecoveryGenerationResponse:
    require_recovery_service_secret(service_secret)
    result = await db.execute(
        update(User)
        .where(
            User.email == str(payload.email),
            User.is_active.is_(True),
        )
        .values(recovery_generation=User.recovery_generation + 1)
        .returning(User.recovery_generation)
    )
    recovery_generation = result.scalar_one_or_none()
    if recovery_generation is None:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Usuário não encontrado",
        )
    await db.commit()
    return UserRecoveryGenerationResponse(
        recovery_generation=recovery_generation
    )


@router.post(
    "/recovery-status-internal",
    response_model=UserRecoveryStatusResponse,
)
async def recovery_status_internal(
    payload: UserRecoveryStatusInternal,
    db: DatabaseSession,
    service_secret: Annotated[str | None, Header(alias="X-Internal-Secret")] = None,
) -> UserRecoveryStatusResponse:
    require_recovery_service_secret(service_secret)
    user = await db.scalar(select(User).where(User.email == str(payload.email)))
    consumed = await db.scalar(
        select(ConsumedRecoveryToken.token_id).where(
            ConsumedRecoveryToken.token_id == payload.recovery_token_id
        )
    )
    invalid_generation = (
        user is None
        or not user.is_active
        or user.recovery_generation != payload.recovery_generation
    )
    return UserRecoveryStatusResponse(
        consumed=consumed is not None or invalid_generation
    )


@router.post(
    "/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED
)
async def register(user_in: UserCreate, db: DatabaseSession) -> UserResponse:
    if await get_user_by_login(db, user_in.username) or await get_user_by_login(
        db, str(user_in.email)
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="Usuário já existe"
        )
    try:
        user = await create_user(db, user_in)
    except IntegrityError:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="Usuário já existe"
        )
    return UserResponse.model_validate(user)


@router.post(
    "/login",
    response_model=Token,
    summary="User login with JSON payload",
    description="Accepts username (or email) and password as JSON.",
)
async def login_json(
    login_in: UserLogin,
    db: DatabaseSession,
) -> Token:
    user = await authenticate_user(db, login_in.username, login_in.password)
    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Nome de usuário ou senha incorretos",
            headers={"WWW-Authenticate": "Bearer"},
        )
    access_token = create_access_token(
        user.id,
        extra_claims={"username": user.username, "is_admin": user.is_admin},
    )
    return Token(access_token=access_token)


@router.post(
    "/token",
    response_model=Token,
    summary="OAuth2 compatible token login (form-data)",
    description="Accepts username and password as form url-encoded data for OAuth2/Swagger.",
)
async def login_form(
    form_data: Annotated[OAuth2PasswordRequestForm, Depends()],
    db: DatabaseSession,
) -> Token:
    user = await authenticate_user(db, form_data.username, form_data.password)
    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Nome de usuário ou senha incorretos",
            headers={"WWW-Authenticate": "Bearer"},
        )
    access_token = create_access_token(
        user.id,
        extra_claims={"username": user.username, "is_admin": user.is_admin},
    )
    return Token(access_token=access_token)


@router.post(
    "/reset-password-internal",
    summary="Internal endpoint to reset user password",
    status_code=status.HTTP_200_OK,
)
async def reset_password_internal(
    payload: UserResetPasswordInternal,
    db: DatabaseSession,
    service_secret: Annotated[str | None, Header(alias="X-Internal-Secret")] = None,
) -> dict[str, str]:
    require_recovery_service_secret(service_secret)
    user = await db.scalar(select(User).where(User.email == str(payload.email)))
    if user is None:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Usuário não encontrado",
        )
    if not user.is_active or user.recovery_generation != payload.recovery_generation:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Token expirado, inválido ou já utilizado",
        )
    db.add(ConsumedRecoveryToken(token_id=payload.recovery_token_id))
    user.hashed_password = get_password_hash(payload.new_password)
    user.recovery_generation += 1
    user.updated_at = datetime.now(UTC)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Token de recuperação já utilizado",
        ) from None
    return {"message": "Password successfully updated"}
