"""The web server. Routes stay thin: read the request, call a service, return the result.

Run from the backend folder:  uvicorn app.main:app --reload
"""

from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException, Request
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from app.db import Base, make_engine
from app.schemas import LoginRequest, SignupRequest, TokenResponse
from app.services import auth


def get_session(request: Request):
    """One database session per request."""
    with Session(request.app.state.engine) as session:
        yield session


def create_app(engine: Engine | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.engine = engine or make_engine()
        Base.metadata.create_all(app.state.engine)  # creates only missing tables
        yield
        app.state.engine.dispose()

    app = FastAPI(title="Twiggy Commerce API", lifespan=lifespan)

    @app.get("/health")
    def health():
        return {"status": "ok"}

    @app.post("/api/auth/signup", status_code=201, response_model=TokenResponse)
    def signup(body: SignupRequest, session: Session = Depends(get_session)):
        try:
            user = auth.create_user(session, **body.model_dump())
        except auth.EmailTaken:
            raise HTTPException(409, "This email already has an account.")
        token = auth.issue_token(session, user)
        session.commit()  # user and token are saved together, or not at all
        return TokenResponse(token=token)

    @app.post("/api/auth/login", response_model=TokenResponse)
    def login(body: LoginRequest, session: Session = Depends(get_session)):
        user = auth.authenticate(session, body.email, body.password)
        if user is None:
            # Same message for both cases, so it does not say which emails exist.
            raise HTTPException(401, "Wrong email or password.")
        token = auth.issue_token(session, user)
        session.commit()
        return TokenResponse(token=token)

    return app


app = create_app()
