from fastapi import FastAPI

app = FastAPI(
    title="AegisOps Demo Service",
    description="A sample service monitored by the AegisOps platform.",
    version="1.0.0",
)


@app.get("/")
def read_root():
    return {
        "service": "AegisOps Demo Service",
        "status": "running",
    }


@app.get("/health")
def health_check():
    return {
        "status": "healthy",
    }