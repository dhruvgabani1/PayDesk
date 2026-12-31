import os, time, secrets, base64, threading
from collections import deque
from fastapi import Request, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from argon2 import PasswordHasher
import jwt

roles = ("analyst", "reviewer")


class Login(BaseModel):
    role: str
    password: str = Field(min_length=1, max_length=256)


def install(api):
    secret = os.getenv("JWT_SIGNING_KEY", "")
    attempts = deque()
    lock = threading.Lock()

    @api.post("/session")
    def login(data: Login):
        now = int(time.time())
        if len(secret) < 40:
            raise HTTPException(503, "Start through Connect.cmd")
        with lock:
            while attempts and attempts[0] < now - 60:
                attempts.popleft()
            if len(attempts) >= 15:
                raise HTTPException(429, "Please wait one minute")
            attempts.append(now)
        try:
            if data.role not in roles:
                raise ValueError()
            ph = base64.b64decode(os.environ[data.role.upper() + "_HASH"]).decode()
            PasswordHasher().verify(ph, data.password)
        except Exception:
            raise HTTPException(401, "Invalid login")
        claims = dict(
            sub=data.role,
            iat=now,
            exp=now + 14400,
            iss="paydesk",
            aud="operations",
            jti=secrets.token_hex(16),
        )
        return JSONResponse(
            {"token": jwt.encode(claims, secret, algorithm="HS256")},
            headers={"Cache-Control": "no-store"},
        )

    @api.middleware("http")
    async def protect(request: Request, call_next):
        if request.url.path not in (
            "/",
            "/session",
            "/webhook",
            "/ready",
            "/docs",
            "/docs/oauth2-redirect",
            "/openapi.json",
            "/redoc",
        ):
            try:
                header = request.headers.get("authorization", "")
                if len(secret) < 40 or not header.startswith("Bearer "):
                    raise ValueError()
                claims = jwt.decode(
                    header[7:],
                    secret,
                    algorithms=["HS256"],
                    audience="operations",
                    issuer="paydesk",
                    options={"require": ["exp", "iat", "sub", "jti"]},
                )
                if claims["sub"] not in roles:
                    raise ValueError()
                request.state.role = claims["sub"]
            except (jwt.PyJWTError, ValueError):
                return JSONResponse({"detail": "Sign in again"}, 401)
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        return response
