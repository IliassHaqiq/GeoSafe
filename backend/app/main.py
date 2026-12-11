import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import consumer, db
from app.live import hub
from app.routers.api import router

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    hub.bind(asyncio.get_running_loop())
    db.open_pool()
    consumer.start()
    yield
    consumer.stop()
    db.close_pool()


app = FastAPI(
    title="GeoSafe Maroc",
    version="1.0.0",
    description=(
        "Prototype de surveillance des risques d'inondation à Casablanca. "
        "La commune et les arrondissements suivent OpenStreetMap. "
        "Les mesures restent simulées. Ce n'est pas une carte officielle."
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
