from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
import logging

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
    allow_origins=[
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:3001",
        "http://127.0.0.1:3001",
    ],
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
