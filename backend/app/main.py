from fastapi import FastAPI

from app.api.restaurants import router as restaurants_router

app = FastAPI(title="RestroPilot API", version="0.1.0")
app.include_router(restaurants_router)


@app.get("/health")
def health():
    return {"status": "ok"}
