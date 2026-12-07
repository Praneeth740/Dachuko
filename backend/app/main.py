from fastapi import FastAPI
from sqlalchemy import text
from sqlalchemy.orm import Session
from fastapi import Depends

from app.database import get_db

app = FastAPI(title="ClipVault API")


@app.get("/api/health")
def health_check():
    return {"status": "ok"}

# this is temporary endpoint for db connection check
''' @app.get("/api/db-check")
def check_db(db : Session = Depends(get_db)):
    result = db.execute(text("SELECT 1")).scalar()
    return {"database":"connected", "result":result} '''
