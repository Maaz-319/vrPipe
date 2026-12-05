from fastapi import FastAPI

app = FastAPI(title="vrPipe")


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
