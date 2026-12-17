from fastapi import FastAPI
from pydantic import BaseModel

from app.engine import analyze
from app.layers.output_guard import check_output

app = FastAPI(title="PromptShield", version="1.0",
              description="Real-time prompt injection and jailbreak firewall")


class Request(BaseModel):
    text: str


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/analyze")
def analyze_endpoint(req: Request):
    return analyze(req.text)


class OutputRequest(BaseModel):
    response: str
    system_prompt: str = ""
    canary: str = ""


@app.post("/check-output")
def check_output_endpoint(req: OutputRequest):
    return check_output(req.response, req.system_prompt, req.canary)