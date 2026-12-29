from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.orm import Session
from fastapi import Depends

from app.database import get_db
from app.routers import auth, documents, search, collections


app = FastAPI(title="ClipVault API")

# Vite's local development origins need permission to send the Authorization
# header used by the frontend API client.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(
    auth.router,
    prefix="/api/auth",
    tags=["Authentication"],
)

app.include_router(
    documents.router,
    prefix="/api/documents",
    tags=["Documents"],
)

app.include_router(
    search.router,
    prefix="/api/search",
    tags=["Search"],
)

app.include_router(
    collections.router,
    prefix="/api/collections",
    tags=["Collections"],
)

@app.get("/api/health")
def health_check():
    return {"status": "ok"}


# this is temporary endpoint for db connection check
''' @app.get("/api/db-check")
def check_db(db : Session = Depends(get_db)):
    result = db.execute(text("SELECT 1")).scalar()
    return {"database":"connected", "result":result} '''
