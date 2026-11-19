from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import create_access_token
from app.database import get_session
from app.features.auth import service
from app.features.auth.dependencies import get_current_user
from app.features.auth.models import User
from app.features.auth.schemas import Token, UserCreate, UserRead
from app.features.auth.service import EmailAlreadyExistsError, InvalidCredentialsError

router = APIRouter(prefix="/auth", tags=["auth"])
users_router = APIRouter(prefix="/users", tags=["users"])


@users_router.get("/me", response_model=UserRead)
async def read_current_user(
    user: User = Depends(get_current_user),
) -> UserRead:
    """Return the authenticated user's public profile."""
    return UserRead.model_validate(user)


@router.post("/login", response_model=Token)
async def login_user(
    form_data: OAuth2PasswordRequestForm = Depends(),
    session: AsyncSession = Depends(get_session),
) -> Token:
    """Authenticate a user and return a bearer access token."""
    try:
        user = await service.authenticate_user(
            session,
            email=form_data.username,
            password=form_data.password,
        )
    except InvalidCredentialsError as error:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"},
        ) from error

    return Token(access_token=create_access_token(user.id))


@router.post(
    "/register",
    response_model=UserRead,
    status_code=status.HTTP_201_CREATED,
)
async def register_user(
    user_data: UserCreate,
    session: AsyncSession = Depends(get_session),
) -> UserRead:
    """Register a user and return their public profile."""
    try:
        user = await service.register_user(
            session,
            email=str(user_data.email),
            password=user_data.password,
        )
    except EmailAlreadyExistsError as error:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email already registered",
        ) from error

    return UserRead.model_validate(user)