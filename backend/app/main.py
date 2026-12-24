"""The web server. Routes stay thin: read the request, call a service, return the result.

Run from the backend folder:  uvicorn app.main:app --reload
"""

from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import Engine
from sqlalchemy.orm import Session
from starlette.routing import Route

from app.db import Base, make_engine
from app.mcp_server import build_http_app, build_server
from app.models import User
from app.schemas import (AddToCart, LoginRequest, MeResponse, PlaceOrder, PreviewOrder, Profile,
                         ProfileUpdate, SearchFilters, SetQuantity, SignupRequest, TokenResponse)
from app.services import auth, cart, catalog, orders, profile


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
    get_engine = lambda: app.state.engine  # set at startup, below
    mcp_server = build_server(get_engine)
    mcp_route = Route("/mcp", endpoint=build_http_app(mcp_server, get_engine))

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.engine = engine or make_engine()
        Base.metadata.create_all(app.state.engine)  # creates only missing tables
        async with mcp_server.session_manager.run():  # MCP needs this running while the app does
            yield
        app.state.engine.dispose()

    app = FastAPI(title="Twiggy Commerce API", lifespan=lifespan)

    # Services raise these; turning them into HTTP errors here keeps every route short.
    @app.exception_handler(catalog.NotFound)
    def not_found(request: Request, error: catalog.NotFound):
        return JSONResponse({"detail": str(error)}, status_code=404)

    @app.exception_handler(cart.CartError)
    def rule_broken(request: Request, error: cart.CartError):
        return JSONResponse({"detail": str(error)}, status_code=409)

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
        return catalog.get_menu(session, user, restaurant_id)

    @app.get("/api/cart")
    def view_cart(user: User = Depends(current_user), session: Session = Depends(get_session)):
        return cart.view(session, user)

    def saved_cart(session: Session, user: User) -> dict:
        result = cart.view(session, user)
        session.commit()
        return result

    @app.post("/api/cart/items")
    def add_to_cart(body: AddToCart, user: User = Depends(current_user),
                    session: Session = Depends(get_session)):
        cart.add_item(session, user, body.dish_id, body.quantity)
        return saved_cart(session, user)

    @app.put("/api/cart/items/{dish_id}")
    def set_quantity(dish_id: str, body: SetQuantity, user: User = Depends(current_user),
                     session: Session = Depends(get_session)):
        cart.set_quantity(session, user, dish_id, body.quantity)
        return saved_cart(session, user)

    @app.delete("/api/cart")
    def clear_cart(user: User = Depends(current_user), session: Session = Depends(get_session)):
        cart.clear(session, user)
        return saved_cart(session, user)

    @app.post("/api/orders/preview")
    def preview_order(body: PreviewOrder, user: User = Depends(current_user),
                      session: Session = Depends(get_session)):
        result = orders.preview(session, user, body.max_total)
        session.commit()
        return result

    @app.post("/api/orders", status_code=201)
    def place_order(body: PlaceOrder, user: User = Depends(current_user),
                    session: Session = Depends(get_session)):
        result = orders.place(session, user, body.confirmation_id, body.confirm_large)
        session.commit()  # order, used confirmation and empty cart are saved together
        return result

    @app.get("/api/orders")
    def order_history(user: User = Depends(current_user), session: Session = Depends(get_session)):
        return orders.history(session, user)

    @app.get("/api/orders/{order_id}")
    def track_order(order_id: int, user: User = Depends(current_user),
                    session: Session = Depends(get_session)):
        return orders.track(session, user, order_id)

    @app.post("/api/orders/{order_id}/cancel")
    def cancel_order(order_id: int, user: User = Depends(current_user),
                     session: Session = Depends(get_session)):
        result = orders.cancel(session, user, order_id)
        session.commit()
        return result

    app.router.routes.append(mcp_route)
    return app


app = create_app()
