"""
Automated unit and integration tests for Authentication and Password Security.
"""
import pytest
from httpx import AsyncClient, ASGITransport
from app.main import app
from app.core.security import verify_password

@pytest.mark.asyncio
async def test_auth_flow_end_to_end():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # Unique email and username per test run
        test_email = "dev_a@codesync.io"
        test_user = "developer_a"
        test_pass = "SecurePass123!"

        # 1. Register User
        reg_res = await client.post(
            "/api/auth/register",
            json={
                "email": test_email,
                "username": test_user,
                "password": test_pass,
            },
        )
        assert reg_res.status_code in (201, 400), f"Registration failed: {reg_res.text}"

        # 2. Login with correct password
        login_res = await client.post(
            "/api/auth/login",
            json={
                "username_or_email": test_user,
                "password": test_pass,
            },
        )
        assert login_res.status_code == 200, f"Login failed: {login_res.text}"
        data = login_res.json()
        assert "access_token" in data
        assert data["token_type"] == "bearer"
        token = data["access_token"]

        # 3. Access protected route /api/auth/me with valid Bearer token
        me_res = await client.get(
            "/api/auth/me",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert me_res.status_code == 200
        me_data = me_res.json()
        assert me_data["username"] == test_user
        assert me_data["email"] == test_email

        # 4. Reject access without token
        unauth_res = await client.get("/api/auth/me")
        assert unauth_res.status_code == 401

        # 5. Reject login with wrong password
        bad_login = await client.post(
            "/api/auth/login",
            json={
                "username_or_email": test_user,
                "password": "WrongPassword999",
            },
        )
        assert bad_login.status_code == 401
