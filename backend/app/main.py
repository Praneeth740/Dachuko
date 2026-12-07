from fastapi import FastAPI

app = FastAPI(title="ClipVault API")


@app.get("/api/health")
def health_check():
    return {"status": "ok"}