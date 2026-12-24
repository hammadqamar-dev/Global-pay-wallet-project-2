from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded

from app.config import CORS_ORIGINS
from app.database import Base, engine
from app.security import limiter
from app.routers import auth, wallets
from app.logging_config import logger

# Create database tables
Base.metadata.create_all(bind=engine)

app = FastAPI(
    title="GlobalPay Wallet API",
    description="Digital Wallet Backend API — Transactions, Security, Idempotency & Deployment",
    version="2.0.0",
)

# Rate limiting setup
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

# CORS setup
app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    logger.error(f"Unhandled error on {request.url.path}: {exc}")
    return JSONResponse(
        status_code=500,
        content={"detail": "Internal server error"},
    )


@app.get("/", tags=["Health"])
def health_check():
    return {
        "status": "ok",
        "service": "GlobalPay Wallet API",
        "docs": "/docs",
    }


app.include_router(auth.router)
app.include_router(wallets.router)
