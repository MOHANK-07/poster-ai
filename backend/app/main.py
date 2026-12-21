from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import sessionmaker

from app.api.health import router
from app.auth.routes import router as auth_router
from app.business.routes import router as business_router
from app.core.config import Settings
from app.core.database import build_engine
from app.core.errors import install_errors
from app.images.routes import router as image_router
from app.posters.routes import router as poster_router
from app.workflow.routes import router as workflow_router

settings = Settings()


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    engine = build_engine(settings)
    app.state.engine = engine
    app.state.sessions = sessionmaker(engine)
    try:
        yield
    finally:
        engine.dispose()


app = FastAPI(title="PosterAI", lifespan=lifespan)
app.state.settings = settings
install_errors(app)
app.include_router(auth_router)
app.include_router(business_router)
app.include_router(poster_router)
app.include_router(workflow_router)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[str(settings.frontend_url).rstrip("/")],
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "DELETE"],
    allow_headers=["Content-Type", "X-PosterAI", "If-Match"],
)
app.include_router(router, prefix="/api")
app.include_router(image_router)
