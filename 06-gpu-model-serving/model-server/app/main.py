import logging
import os
from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException
from .model_loader import ModelManager
from .schemas import GenerateRequest, GenerateResponse

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

MODEL_NAME = os.getenv("MODEL_NAME", "gpt2")
model_manager = ModelManager(model_name=MODEL_NAME)


@asynccontextmanager
async def lifespan(app: FastAPI):
    model_manager.load()
    yield
    logger.info("Shutting down model server")


app = FastAPI(
    title="GPU Model Serving Mesh",
    description="Production-style PyTorch model serving on Kubernetes",
    version="0.1.0",
    lifespan=lifespan,
)


@app.get("/health")
def health():
    return {
        "status": "ok",
        "model_loaded": model_manager.model is not None,
        "model_name": model_manager.model_name,
        "device": model_manager.device,
    }


@app.get("/ready")
def ready():
    if model_manager.model is None:
        raise HTTPException(status_code=503, detail="Model not loaded")
    return {"status": "ready"}


@app.post("/generate", response_model=GenerateResponse)
def generate(req: GenerateRequest):
    try:
        text, prompt_tokens, completion_tokens = model_manager.generate(
            prompt=req.prompt,
            max_new_tokens=req.max_new_tokens,
            temperature=req.temperature,
        )
        return GenerateResponse(
            generated_text=text,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            model_name=model_manager.model_name,
        )
    except Exception as e:
        logger.exception("Generation failed")
        raise HTTPException(status_code=500, detail=str(e))
