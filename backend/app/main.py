from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.routes.repository import router as repository_router
from app.routes.chat import router as chat_router


app = FastAPI(
    title="AI GitHub Repository Assistant API",
    version="1.0.0",
)


app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
        "http://127.0.0.1:3000",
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


@app.get("/")
async def root():

    return {
        "status": "ok",
        "message": (
            "AI GitHub Repository "
            "Assistant API"
        ),
    }