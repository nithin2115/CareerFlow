
import pytest
import jwt

from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import select

from app.main import app
from app.core.auth import get_current_user
from app.core.config import JWT_SECRET_KEY, JWT_ALGORITHM
from app.core.database import get_db
from app.core.jwt import create_access_token
from app.core.security import hash_password, verify_password
from app.models.user import User, UserRole
from app.models.candidate_profile import CandidateProfile
from app.schemas.auth import RegisterRequest, LoginRequest
from app.schemas.candidate_profile import (
    CandidateProfileCreate,
    CandidateProfileUpdate,
)


# ==========================================================
# TEST FIXTURES
# ==========================================================

@asynccontextmanager
async def lifespan_override(application):
    application.state.groq_client = None
    yield


@pytest.fixture
def client(db_session):
    def override_get_db():
        yield db_session

    original_lifespan = app.router.lifespan_context

    app.dependency_overrides[get_db] = override_get_db
    app.router.lifespan_context = lifespan_override

    with TestClient(
        app,
        raise_server_exceptions=False,
    ) as test_client:
        yield test_client

    app.dependency_overrides.clear()
    app.router.lifespan_context = original_lifespan
    app.state.groq_client = None


@pytest.fixture
def candidate_user(db_session):
    user = User(
        username="test_candidate",
        name="Test Candidate",
        email="test_candidate@example.com",
        password_hash=hash_password("Password123"),
        role=UserRole.CANDIDATE,
        is_active=True,
    )

    db_session.add(user)
    db_session.flush()

    return user


@pytest.fixture
def candidate_token(candidate_user):
    return create_access_token(
        {
            "sub": str(candidate_user.id),
            "role": candidate_user.role.value,
        }
    )


@pytest.fixture
def candidate_headers(candidate_token):
    return {
        "Authorization": f"Bearer {candidate_token}"
    }


def create_test_user(
    db_session,
    username="login_candidate",
    email="login_candidate@example.com",
    password="Password123",
    role=UserRole.CANDIDATE,
    is_active=True,
):
    user = User(
        username=username,
        name="Test User",
        email=email,
        password_hash=hash_password(password),
        role=role,
        is_active=is_active,
    )

    db_session.add(user)
    db_session.flush()

    return user


# ==========================================================
# 1. REGISTRATION SCHEMA TESTS
# ==========================================================

def test_registration_schema_accepts_valid_data():
    request = RegisterRequest(
        username="nithin123",
        name="Nithin Kumar",
        email="NITHIN@EXAMPLE.COM",
        password="Password123",
    )

    assert request.username == "nithin123"
    assert str(request.email) == "nithin@example.com"


@pytest.mark.parametrize(
    "password",
    [
        "Short1",
        "A" * 129,
    ],
)
def test_registration_rejects_invalid_password_length(password):
    with pytest.raises(ValidationError):
        RegisterRequest(
            username="testuser",
            name="Test User",
            email="test@example.com",
            password=password,
        )


def test_registration_rejects_username_with_spaces():
    with pytest.raises(ValidationError):
        RegisterRequest(
            username="test user",
            name="Test User",
            email="test@example.com",
            password="Password123",
        )


# ==========================================================
# 2. REGISTRATION API TESTS
# ==========================================================

def test_successful_registration(client):
    response = client.post(
        "/auth/register",
        json={
            "username": "new_candidate",
            "name": "New Candidate",
            "email": "NEW@example.com",
            "password": "Password123",
        },
    )

    assert response.status_code == 200

    data = response.json()

    assert data["username"] == "new_candidate"
    assert data["email"] == "new@example.com"
    assert data["role"] == "candidate"
    assert data["is_active"] is True

    assert "password" not in data
    assert "password_hash" not in data


def test_registration_rejects_duplicate_username(client):
    payload = {
        "username": "duplicate_user",
        "name": "First User",
        "email": "first@example.com",
        "password": "Password123",
    }

    first_response = client.post(
        "/auth/register",
        json=payload,
    )

    assert first_response.status_code == 200

    payload["username"] = "DUPLICATE_USER"
    payload["email"] = "second@example.com"

    second_response = client.post(
        "/auth/register",
        json=payload,
    )

    assert second_response.status_code == 409


def test_registration_rejects_duplicate_email(client):
    first_response = client.post(
        "/auth/register",
        json={
            "username": "first_user",
            "name": "First User",
            "email": "duplicate@example.com",
            "password": "Password123",
        },
    )

    assert first_response.status_code == 200

    second_response = client.post(
        "/auth/register",
        json={
            "username": "second_user",
            "name": "Second User",
            "email": "DUPLICATE@example.com",
            "password": "Password123",
        },
    )

    assert second_response.status_code == 409


# ==========================================================
# 3. LOGIN SCHEMA TESTS
# ==========================================================

def test_login_schema_accepts_username_or_email():
    request = LoginRequest(
        username_or_email="nithin123",
        password="Password123",
    )

    assert request.username_or_email == "nithin123"


# ==========================================================
# 4. LOGIN API TESTS
# ==========================================================

def test_login_with_username(client, db_session):
    create_test_user(db_session)

    response = client.post(
        "/auth/login",
        json={
            "username_or_email": "login_candidate",
            "password": "Password123",
        },
    )

    assert response.status_code == 200
    assert response.json()["token_type"] == "bearer"
    assert response.json()["access_token"]


def test_login_with_email(client, db_session):
    create_test_user(db_session)

    response = client.post(
        "/auth/login",
        json={
            "username_or_email": "login_candidate@example.com",
            "password": "Password123",
        },
    )

    assert response.status_code == 200
    assert response.json()["access_token"]


def test_login_with_case_insensitive_username(client, db_session):
    create_test_user(db_session)

    response = client.post(
        "/auth/login",
        json={
            "username_or_email": "LOGIN_CANDIDATE",
            "password": "Password123",
        },
    )

    assert response.status_code == 200


def test_login_with_case_insensitive_email(client, db_session):
    create_test_user(db_session)

    response = client.post(
        "/auth/login",
        json={
            "username_or_email": "LOGIN_CANDIDATE@EXAMPLE.COM",
            "password": "Password123",
        },
    )

    assert response.status_code == 200


def test_login_rejects_incorrect_password(client, db_session):
    create_test_user(db_session)

    response = client.post(
        "/auth/login",
        json={
            "username_or_email": "login_candidate",
            "password": "WrongPassword123",
        },
    )

    assert response.status_code == 401


def test_login_rejects_unknown_user(client):
    response = client.post(
        "/auth/login",
        json={
            "username_or_email": "unknown@example.com",
            "password": "Password123",
        },
    )

    assert response.status_code == 401


def test_login_rejects_inactive_user(client, db_session):
    create_test_user(
        db_session,
        is_active=False,
    )

    response = client.post(
        "/auth/login",
        json={
            "username_or_email": "login_candidate",
            "password": "Password123",
        },
    )

    assert response.status_code == 403


# ==========================================================
# 5. PASSWORD SECURITY TESTS
# ==========================================================

def test_password_is_hashed():
    password = "Password123"

    stored_hash = hash_password(password)

    assert stored_hash != password
    assert stored_hash.startswith("$argon2")


def test_password_verification_success():
    password = "Password123"
    stored_hash = hash_password(password)

    assert verify_password(password, stored_hash) is True


def test_password_verification_failure():
    stored_hash = hash_password("Password123")

    assert verify_password(
        "WrongPassword123",
        stored_hash,
    ) is False


def test_password_verification_with_invalid_hash():
    assert verify_password(
        "Password123",
        "invalid_hash",
    ) is False


# ==========================================================
# 6. JWT AUTHENTICATION TESTS
# ==========================================================

def test_jwt_creation():
    token = create_access_token(
        {
            "sub": "1",
            "role": "candidate",
        }
    )

    payload = jwt.decode(
        token,
        JWT_SECRET_KEY,
        algorithms=[JWT_ALGORITHM],
    )

    assert payload["sub"] == "1"
    assert payload["role"] == "candidate"
    assert "exp" in payload


def test_access_protected_endpoint_with_valid_token(
    client,
    candidate_headers,
):
    response = client.get(
        "/candidate-profile/me",
        headers=candidate_headers,
    )

    # The token is valid; the profile has not been created.
    assert response.status_code == 404


def test_rejects_invalid_jwt(client):
    response = client.get(
        "/candidate-profile/me",
        headers={
            "Authorization": "Bearer invalid.token.value"
        },
    )

    assert response.status_code == 401


def test_rejects_expired_jwt(client, candidate_user):
    expired_token = jwt.encode(
        {
            "sub": str(candidate_user.id),
            "role": "candidate",
            "exp": datetime.now(timezone.utc)
            - timedelta(minutes=5),
        },
        JWT_SECRET_KEY,
        algorithm=JWT_ALGORITHM,
    )

    response = client.get(
        "/candidate-profile/me",
        headers={
            "Authorization": f"Bearer {expired_token}"
        },
    )

    assert response.status_code == 401


def test_rejects_missing_jwt(client):
    response = client.get("/candidate-profile/me")

    # HTTPBearer's default missing-credential response.
    assert response.status_code == 401


def test_rejects_nonexistent_user_in_jwt(client):
    token = create_access_token(
        {
            "sub": "999999999",
            "role": "candidate",
        }
    )

    response = client.get(
        "/candidate-profile/me",
        headers={
            "Authorization": f"Bearer {token}"
        },
    )

    assert response.status_code == 404


def test_rejects_inactive_user_token(client, db_session):
    user = create_test_user(
        db_session,
        is_active=False,
    )

    token = create_access_token(
        {
            "sub": str(user.id),
            "role": "candidate",
        }
    )

    response = client.get(
        "/candidate-profile/me",
        headers={
            "Authorization": f"Bearer {token}"
        },
    )

    assert response.status_code == 403


# ==========================================================
# 7. CANDIDATE PROFILE API TESTS
# ==========================================================

def test_create_candidate_profile(
    client,
    candidate_headers,
):
    response = client.post(
        "/candidate-profile",
        headers=candidate_headers,
        json={
            "phone": "+919876543210",
            "location": "Hyderabad",
            "professional_summary": "Python developer",
        },
    )

    assert response.status_code == 201

    data = response.json()

    assert data["phone"] == "+919876543210"
    assert data["location"] == "Hyderabad"


def test_candidate_cannot_create_duplicate_profile(
    client,
    candidate_headers,
):
    payload = {
        "phone": "+919876543210",
        "location": "Hyderabad",
    }

    first_response = client.post(
        "/candidate-profile",
        headers=candidate_headers,
        json=payload,
    )

    assert first_response.status_code == 201

    second_response = client.post(
        "/candidate-profile",
        headers=candidate_headers,
        json=payload,
    )

    assert second_response.status_code == 409


def test_get_candidate_profile(
    client,
    candidate_headers,
):
    client.post(
        "/candidate-profile",
        headers=candidate_headers,
        json={
            "phone": "+919876543210",
            "location": "Hyderabad",
        },
    )

    response = client.get(
        "/candidate-profile/me",
        headers=candidate_headers,
    )

    assert response.status_code == 200
    assert response.json()["location"] == "Hyderabad"


def test_update_candidate_profile(
    client,
    candidate_headers,
):
    client.post(
        "/candidate-profile",
        headers=candidate_headers,
        json={
            "phone": "+919876543210",
            "location": "Hyderabad",
        },
    )

    response = client.patch(
        "/candidate-profile/me",
        headers=candidate_headers,
        json={
            "location": "Bangalore",
        },
    )

    assert response.status_code == 200
    assert response.json()["location"] == "Bangalore"
    assert response.json()["phone"] == "+919876543210"


def test_clear_candidate_phone_number(
    client,
    candidate_headers,
):
    client.post(
        "/candidate-profile",
        headers=candidate_headers,
        json={
            "phone": "+919876543210",
        },
    )

    response = client.patch(
        "/candidate-profile/me",
        headers=candidate_headers,
        json={
            "phone": None,
        },
    )

    assert response.status_code == 200
    assert response.json()["phone"] is None


def test_candidate_profile_rejects_invalid_phone(
    client,
    candidate_headers,
):
    response = client.post(
        "/candidate-profile",
        headers=candidate_headers,
        json={
            "phone": "12345",
        },
    )

    assert response.status_code == 422


def test_delete_candidate_profile(
    client,
    candidate_headers,
):
    client.post(
        "/candidate-profile",
        headers=candidate_headers,
        json={
            "phone": "+919876543210",
        },
    )

    response = client.delete(
        "/candidate-profile/me",
        headers=candidate_headers,
    )

    assert response.status_code == 204

    get_response = client.get(
        "/candidate-profile/me",
        headers=candidate_headers,
    )

    assert get_response.status_code == 404


def test_recruiter_cannot_access_candidate_profile(
    client,
    db_session,
):
    recruiter = create_test_user(
        db_session,
        username="test_recruiter",
        email="test_recruiter@example.com",
        role=UserRole.RECRUITER,
    )

    token = create_access_token(
        {
            "sub": str(recruiter.id),
            "role": "recruiter",
        }
    )

    response = client.get(
        "/candidate-profile/me",
        headers={
            "Authorization": f"Bearer {token}"
        },
    )

    assert response.status_code == 403


# ==========================================================
# 8. INTERNATIONAL PHONE SCHEMA TESTS
# ==========================================================

def test_valid_indian_phone_number():
    profile = CandidateProfileCreate(
        phone="+919876543210",
    )

    assert profile.phone == "+919876543210"


def test_phone_number_is_normalized_to_e164():
    profile = CandidateProfileCreate(
        phone="+1 202 555 0125",
    )

    assert profile.phone == "+12025550125"


@pytest.mark.parametrize(
    "phone",
    [
        "12345",
        "invalid-phone",
        "+999123456789",
    ],
)
def test_invalid_international_phone_numbers(phone):
    with pytest.raises(ValidationError):
        CandidateProfileCreate(phone=phone)


def test_phone_number_is_optional():
    profile = CandidateProfileCreate()

    assert profile.phone is None


def test_phone_can_be_cleared_in_update_schema():
    update = CandidateProfileUpdate(phone=None)

    assert update.model_dump(
        exclude_unset=True
    ) == {
        "phone": None
    }


def test_location_update_does_not_include_phone():
    update = CandidateProfileUpdate(
        location="Hyderabad",
    )

    assert update.model_dump(
        exclude_unset=True
    ) == {
        "location": "Hyderabad"
    }
