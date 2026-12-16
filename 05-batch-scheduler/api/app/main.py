from fastapi import FastAPI

app = FastAPI(title="Neuroscale API - Pure K8s Test")

@app.get("/")
def read_root():
    return {"message": "Neuroscale Backend is running on Kubernetes!"}

@app.get("/health")
def health_check():
    return {"status": "healthy"}