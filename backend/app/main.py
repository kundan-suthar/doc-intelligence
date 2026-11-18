from fastapi import FastAPI

app = FastAPI(
    title="My FastAPI Backend",
    description="Backend API using FastAPI and Uvicorn",
    version="1.0.0"
)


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