from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
import logging

from app.core.config import CORS_ORIGINS, CORS_ORIGIN_REGEX
from app.routes.repository import router as repository_router
from app.routes.chat import router as chat_router
from app.routes.artifacts import router as artifacts_router


logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")

app = FastAPI(
    title="AI GitHub Repository Assistant API",
    version="1.0.0",
)


app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_origin_regex=CORS_ORIGIN_REGEX,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


app.include_router(
    repository_router
)
app.include_router(
    chat_router
)
app.include_router(artifacts_router)


@app.get("/")
async def root():

    return {
        "status": "ok",
        "message": (
            "AI GitHub Repository "
            "Assistant API"
        ),
    }
