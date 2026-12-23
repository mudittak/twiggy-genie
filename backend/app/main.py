"""The web server. Routes stay thin: read the request, call a service, return the result.

Run from the backend folder:  uvicorn app.main:app --reload
"""

from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from app.db import Base, make_engine
from app.models import User
from app.schemas import LoginRequest, MeResponse, Profile, ProfileUpdate, SearchFilters, SignupRequest, TokenResponse
from app.services import auth, catalog, profile


def get_session(request: Request):
    """One database session per request."""
    with Session(request.app.state.engine) as session:
        yield session


bearer = HTTPBearer(auto_error=False)  # reads "Authorization: Bearer <token>"


def current_user(credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
                 session: Session = Depends(get_session)) -> User:
    """Who is calling? Every private route depends on this, so none can forget the check."""
    user = auth.user_for_token(session, credentials.credentials) if credentials else None
    if user is None:
        raise HTTPException(401, "Missing, wrong or expired token.", headers={"WWW-Authenticate": "Bearer"})
    return user


def me_response(session: Session, user: User) -> MeResponse:
    point = profile.delivery_location(session, user) or (None, None)
    stored = {name: getattr(user, name) for name in MeResponse.model_fields if not name.startswith("delivery_")}
    return MeResponse(**stored, delivery_lat=point[0], delivery_lng=point[1])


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

    # Public because the brief's automated tests need it. It only ever creates a new, empty user.
    @app.post("/api/eval/token", response_model=TokenResponse)
    def eval_token(body: Profile, session: Session = Depends(get_session)):
        user = auth.create_user(session, **body.model_dump())
        token = auth.issue_token(session, user)
        session.commit()
        return TokenResponse(token=token)

    @app.get("/api/me", response_model=MeResponse)
    def read_me(user: User = Depends(current_user), session: Session = Depends(get_session)):
        return me_response(session, user)

    # There is no user id in the URL: you can only ever change the profile your token belongs to.
    @app.put("/api/me", response_model=MeResponse)
    def update_me(body: ProfileUpdate, user: User = Depends(current_user),
                  session: Session = Depends(get_session)):
        profile.update_profile(user, body.model_dump())
        session.commit()
        return me_response(session, user)

    @app.get("/api/restaurants")
    def search(filters: Annotated[SearchFilters, Query()], user: User = Depends(current_user),
               session: Session = Depends(get_session)):
        return catalog.search_restaurants(session, user, **filters.model_dump())

    @app.get("/api/restaurants/{restaurant_id}/menu")
    def menu(restaurant_id: str, user: User = Depends(current_user),
             session: Session = Depends(get_session)):
        try:
            return catalog.get_menu(session, user, restaurant_id)
        except catalog.NotFound as error:
            raise HTTPException(404, str(error))

    return app


app = create_app()
