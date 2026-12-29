from typing import Optional
from pydantic import Field, BaseModel

class GenerateRequest(BaseModel):
    prompt: str = Field(..., min_length=1, max_length=2000)
    max_new_tokens: int = Field(50, ge=1, le=512)
    temperature: float = Field(0.7, ge=0.1, le=2.0)

class GenerateResponse(BaseModel):
    generated_text: str
    prompt_tokens: Optional[int] = None 
    completion_tokens: Optional[int] = None
    model_name: str