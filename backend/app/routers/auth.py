from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from argon2.exceptions import VerificationError
from app.core.database import get_db
from app.core.security import hash_password, verify_password
from app.core.jwt import create_access_token
from app.models.user import User
from app.schemas.auth import (
    RegisterRequest,
    RegisterResponse,
    LoginRequest,
    LoginResponse,
)

router = APIRouter(prefix="/auth",tags=["Authentication"])

#register 
@router.post("/register", response_model=RegisterResponse)
def register(
    request: RegisterRequest,
    db: Session = Depends(get_db),
):
    normalized_email = str(request.email).strip().lower()

    existing_username = db.scalar(
        select(User).where(User.username == request.username)
    )

    if existing_username:
        raise HTTPException(
            status_code=409,
            detail="Username already registered.",
        )

    existing_email = db.scalar(
        select(User).where(
            func.lower(User.email) == normalized_email
        )
    )

    if existing_email:
        raise HTTPException(
            status_code=409,
            detail="Email already registered.",
        )

    user = User(
        username=request.username.lower(),
        name=request.name,
        email=normalized_email,
        password_hash=hash_password(request.password),
    )

    try:
        db.add(user)
        db.commit()
        db.refresh(user)

    except IntegrityError as exc:
        db.rollback()

        raise HTTPException(
            status_code=409,
            detail="Username or email already registered.",
        ) from exc

    return RegisterResponse(
        id=user.id,
        username=user.username,
        name=user.name,
        email=user.email,
        role=user.role.value,
        is_active=user.is_active,
    )

#login 

@router.post("/login", response_model=LoginResponse)
def login(
    request: LoginRequest,
    db: Session = Depends(get_db),
):
    login_value = request.username_or_email.strip()

    is_email = "@" in login_value

    if is_email:
        user = db.scalar(
            select(User).where(
                func.lower(User.email) == login_value.lower()
            )
        )
    else:
        login_value = login_value.lower()

        user = db.scalar(
            select(User).where(
                func.lower(User.username) == login_value
            )
        )

    # Common authentication checks for both login methods
    invalid_credentials = HTTPException(
        status_code=401,
        detail="Invalid username/email or password.",
    )

    if user is None:
        raise invalid_credentials

    if not user.is_active:
        raise HTTPException(
            status_code=403,
            detail="User account is inactive.",
        )

    password_valid = verify_password(
        request.password,
        user.password_hash,
    )

    if not password_valid:
        raise invalid_credentials

    access_token = create_access_token(
        {
            "sub": str(user.id),
            "role": user.role.value,
        }
    )

    return LoginResponse(
        access_token=access_token,
        token_type="bearer",
    )