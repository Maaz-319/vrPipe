from fastapi import FastAPI

app = FastAPI(title="vrPipe runner")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
