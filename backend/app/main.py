from fastapi import FastAPI

from app.features.auth.router import router as auth_router
from app.features.auth.router import users_router
from app.features.documents.router import router as doc_router
from app.features.chat.router import router as chat_router

app = FastAPI(
    title="My FastAPI Backend",
    description="Backend API using FastAPI and Uvicorn",
    version="1.0.0"
)
app.include_router(auth_router)
app.include_router(users_router)
app.include_router(doc_router)
app.include_router(chat_router)


@app.get("/")
async def root():
    return {
        "message": "FastAPI backend is running!"
    }


@app.get("/health")
async def health_check():
    return {
        "status": "healthy"
    }   