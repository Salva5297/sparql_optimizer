from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
import os

import algebra_engine
import optimizer_engine
import nl_engine
import sparql_executor

app = FastAPI(title="SPARQL Optimizer API")

# Setup CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# --- Models ---
class AlgebraRequest(BaseModel):
    query: str

class OptimizeRequest(BaseModel):
    query: str
    endpoint: str
    llm_endpoint: str
    llm_model: str
    max_iterations: int = 5

class NLRequest(BaseModel):
    text: str
    endpoint: str
    llm_endpoint: str
    llm_model: str

class CheckRequest(BaseModel):
    endpoint: str

class ExecuteRequest(BaseModel):
    query: str
    endpoint: str

# --- Endpoints ---

@app.post("/api/algebra")
async def get_algebra(req: AlgebraRequest):
    result = algebra_engine.parse_to_algebra(req.query)
    if not result["success"]:
        raise HTTPException(status_code=400, detail=result["error"])
    return result

@app.post("/api/optimize")
async def optimize(req: OptimizeRequest):
    result = optimizer_engine.optimize_query(
        req.query, req.endpoint, req.llm_endpoint, req.llm_model, req.max_iterations
    )
    if not result["success"]:
        raise HTTPException(status_code=500, detail=result["error"])
    return result

@app.post("/api/nl-to-sparql")
async def nl_to_sparql_endpoint(req: NLRequest):
    result = nl_engine.nl_to_sparql(
        req.text, req.endpoint, req.llm_endpoint, req.llm_model
    )
    if not result["success"]:
        raise HTTPException(status_code=500, detail=result["error"])
    return result

@app.post("/api/execute")
async def execute_query(req: ExecuteRequest):
    result = sparql_executor.execute_query(req.query, req.endpoint)
    if not result["success"]:
        raise HTTPException(status_code=500, detail=result["error"])
    return result

@app.post("/api/check-endpoint")
async def check_endpoint(req: CheckRequest):
    # Simple ASK query to check connectivity
    query = "ASK { ?s ?p ?o }"
    result = sparql_executor.execute_query(query, req.endpoint, timeout=5)
    if not result["success"]:
        raise HTTPException(status_code=400, detail=f"Endpoint unreachable: {result.get('error')}")
    return {"status": "ok"}

@app.post("/api/check-llm")
async def check_llm(req: CheckRequest):
    try:
        client = optimizer_engine.get_llm_client(req.endpoint)
        # Try to list models as a connection test
        client.models.list()
        return {"status": "ok"}
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"LLM endpoint unreachable: {str(e)}")

# Create static dir if it doesn't exist
os.makedirs("static", exist_ok=True)
os.makedirs("static/css", exist_ok=True)
os.makedirs("static/js", exist_ok=True)

# Mount static files for the frontend
app.mount("/", StaticFiles(directory="static", html=True), name="static")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
