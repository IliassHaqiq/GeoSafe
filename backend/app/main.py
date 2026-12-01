import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import consumer, db
from app.routers.api import router

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    db.open_pool()
    consumer.start()
    yield
    consumer.stop()
    db.close_pool()


app = FastAPI(
    title="GeoSafe Maroc",
    version="1.0.0",
    description=(
        "Prototype académique de surveillance des risques d'inondation à Casablanca. "
        "Les mesures, seuils et zones sont simulés. Ce n'est pas un système officiel."
    ),
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def no_store(request, call_next):
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    return response


app.include_router(router)
