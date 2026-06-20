from fastapi import FastAPI, Response
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1 import chat_router
from app.container import container
from app.infrastructure.config import settings


app = FastAPI(
    title=settings.APP_ENV.title() + " Traffic Law Chatbot API",
    description="Agentic RAG API for Vietnamese traffic-law question answering.",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(chat_router, prefix="/api/v1")


@app.get("/", tags=["system"])
def root():
    return {
        "name": "Traffic Law Chatbot API",
        "status": "running",
        "docs": "/docs",
        "health": "/health",
        "chat": "/api/v1/chat",
    }


@app.get("/favicon.ico", include_in_schema=False)
def favicon():
    return Response(status_code=204)


@app.get("/health", tags=["system"])
def health():
    return {
        "status": "ok",
        "environment": settings.APP_ENV,
        "llm_enabled": settings.has_llm(),
        "neo4j_enabled": settings.has_neo4j(),
        "web_search_enabled": settings.has_web_search(),
        "mongo_checkpoint_enabled": settings.has_mongo_checkpoint(),
    }


@app.get("/ready", tags=["system"])
def ready():
    container.warmup()
    return {"status": "ready"}


@app.on_event("shutdown")
def shutdown_event():
    container.cleanup()


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
