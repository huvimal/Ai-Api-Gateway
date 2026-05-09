from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded
from pydantic import BaseModel
from groq import AsyncGroq
from dotenv import load_dotenv
import time, hashlib, json, re, uvicorn
from datetime import datetime
from collections import defaultdict

load_dotenv()

limiter = Limiter(key_func=get_remote_address)
app = FastAPI(title="AI API Gateway")
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

client = AsyncGroq()
cache_store: dict = {}
metrics = defaultdict(lambda: {"requests": 0, "cache_hits": 0, "total_tokens": 0,
                                "total_cost": 0.0, "latencies": []})

MODELS = {
    "fast":   {"name": "llama-3.1-8b-instant", "cost": 0.06},
    "medium": {"name": "qwen/qwen3-32b",        "cost": 0.44},
    "smart":  {"name": "openai/gpt-oss-20b",    "cost": 0.75},
}

def classify(q: str) -> str:
    q = q.lower()
    if re.search(r'\d+[\+\-\*\/]\d+|^(là gì|dịch|define)', q): return "fast"
    if re.search(r'(phân tích|analyze|code|strategy|thiết kế)', q): return "smart"
    return "medium"

def cache_key(text: str) -> str:
    return hashlib.md5(text.encode()).hexdigest()

class GatewayRequest(BaseModel):
    message: str
    user_id: str = "anonymous"
    model_tier: str = "auto"
    max_tokens: int = 300
    use_cache: bool = True

@app.post("/v1/chat")
@limiter.limit("60/minute")
async def gateway_chat(request: Request, req: GatewayRequest):
    tier = req.model_tier if req.model_tier != "auto" else classify(req.message)
    model_cfg = MODELS.get(tier, MODELS["medium"])

    if req.use_cache:
        key = cache_key(req.message + tier)
        if key in cache_store:
            metrics[req.user_id]["requests"] += 1
            metrics[req.user_id]["cache_hits"] += 1
            return {**cache_store[key], "cached": True, "latency_ms": 0}

    start = time.time()
    resp = await client.chat.completions.create(
        model=model_cfg["name"],
        messages=[{"role": "user", "content": req.message}],
        max_tokens=req.max_tokens
    )
    latency = int((time.time() - start) * 1000)
    tokens = resp.usage.total_tokens
    cost = (tokens * model_cfg["cost"]) / 1_000_000

    metrics[req.user_id]["requests"] += 1
    metrics[req.user_id]["total_tokens"] += tokens
    metrics[req.user_id]["total_cost"] += cost
    metrics[req.user_id]["latencies"].append(latency)

    result = {
        "answer": resp.choices[0].message.content,
        "model_used": model_cfg["name"],
        "model_tier": tier,
        "tokens": tokens,
        "estimated_cost": cost,
        "cached": False,
        "latency_ms": latency
    }
    if req.use_cache:
        cache_store[cache_key(req.message + tier)] = result

    return result

@app.get("/v1/metrics")
async def get_metrics():
    total = sum(m["requests"] for m in metrics.values())
    hits  = sum(m["cache_hits"] for m in metrics.values())
    cost  = sum(m["total_cost"] for m in metrics.values())
    lats  = [l for m in metrics.values() for l in m["latencies"]]
    return {
        "total_requests": total,
        "cache_hit_rate": f"{hits/total*100:.1f}%" if total else "0%",
        "total_cost_usd": round(cost, 6),
        "avg_latency_ms": round(sum(lats)/len(lats)) if lats else 0,
        "cached_responses": len(cache_store),
    }

@app.get("/health")
async def health():
    return {"status": "ok", "time": datetime.now().isoformat()}

if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8080)