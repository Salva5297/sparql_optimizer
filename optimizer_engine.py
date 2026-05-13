from typing import Dict, Any, List
from openai import OpenAI
import json
import sparql_executor
import algebra_engine

def get_llm_client(llm_endpoint: str):
    """Initializes an OpenAI client pointing to a local endpoint (Ollama/LM Studio)."""
    return OpenAI(
        base_url=llm_endpoint.rstrip('/') + ('/v1' if not llm_endpoint.endswith('/v1') else ''),
        api_key="local-llm-key" # Ignored by local servers
    )

def optimize_query(original_query: str, endpoint: str, llm_endpoint: str, llm_model: str, max_iterations: int = 5) -> Dict[str, Any]:
    """
    Optimizes a SPARQL query iteratively using an LLM.
    """
    results = {
        "original_query": original_query,
        "iterations": [],
        "best_query": None,
        "best_time": float('inf'),
        "success": False,
        "error": None
    }
    
    # 1. Execute original query to get baseline
    baseline = sparql_executor.execute_query(original_query, endpoint)
    if not baseline["success"]:
        results["error"] = f"Original query failed: {baseline.get('error')}"
        return results
        
    baseline_results = baseline.get("results", [])
    baseline_time = baseline.get("execution_time_ms", 0)
    
    results["iterations"].append({
        "iteration": 0,
        "query": original_query,
        "execution_time_ms": baseline_time,
        "status": "baseline",
        "result_count": len(baseline_results),
        "valid": True
    })
    
    results["best_query"] = original_query
    results["best_time"] = baseline_time
    
    # Get schema to help LLM
    schema_info = sparql_executor.get_endpoint_schema(endpoint)
    
    current_best_query = original_query
    
    try:
        client = get_llm_client(llm_endpoint)
        
        # Iteration loop
        for i in range(1, max_iterations + 1):
            prompt = _build_optimization_prompt(current_best_query, schema_info, results["iterations"])
            
            # Call LLM
            response = client.chat.completions.create(
                model=llm_model,
                messages=[
                    {"role": "system", "content": "You are a SPARQL optimization expert. Your task is to rewrite SPARQL queries to execute faster without changing the results they produce. Focus on triple pattern reordering, filter placement, and avoiding cross-products. Return ONLY the raw SPARQL query string, no markdown blocks, no explanations."},
                    {"role": "user", "content": prompt}
                ],
                temperature=0.2
            )
            
            proposed_query = response.choices[0].message.content.strip()
            
            # Remove markdown formatting if the LLM ignored instructions
            if proposed_query.startswith("```"):
                proposed_query = "\n".join(proposed_query.split("\n")[1:-1])
                
            if proposed_query == current_best_query:
                # LLM couldn't find further optimizations
                break
                
            # Evaluate proposed query
            eval_result = sparql_executor.execute_query(proposed_query, endpoint)
            
            iteration_data = {
                "iteration": i,
                "query": proposed_query,
                "execution_time_ms": eval_result.get("execution_time_ms", 0),
                "status": "evaluated",
                "result_count": 0,
                "valid": False,
                "error": None
            }
            
            if not eval_result["success"]:
                iteration_data["status"] = "failed_execution"
                iteration_data["error"] = eval_result.get("error")
            else:
                proposed_results = eval_result.get("results", [])
                iteration_data["result_count"] = len(proposed_results)
                
                # Verify semantic equivalence!
                if sparql_executor.compare_results(baseline_results, proposed_results):
                    iteration_data["valid"] = True
                    
                    if iteration_data["execution_time_ms"] < results["best_time"]:
                        iteration_data["status"] = "new_best"
                        results["best_time"] = iteration_data["execution_time_ms"]
                        results["best_query"] = proposed_query
                        current_best_query = proposed_query
                    else:
                        iteration_data["status"] = "slower"
                else:
                    iteration_data["status"] = "invalid_results"
                    iteration_data["error"] = "Results do not match original query"
                    
            results["iterations"].append(iteration_data)
            
        results["success"] = True
        
        # Attach algebra for the best query
        algebra_res = algebra_engine.parse_to_algebra(results["best_query"])
        if algebra_res["success"]:
            results["best_query_algebra"] = algebra_res["tree"]
            
    except Exception as e:
        results["error"] = f"Optimization process failed: {str(e)}"
        
    return results

def _build_optimization_prompt(current_query: str, schema: str, history: List[Dict]) -> str:
    prompt = f"""
Current SPARQL Query:
```sparql
{current_query}
```

Endpoint Schema Summary:
{schema}

"""
    failed_attempts = [h for h in history if not h["valid"] and h["iteration"] > 0]
    if failed_attempts:
        prompt += "Previous failed optimization attempts to avoid:\n"
        for h in failed_attempts:
            reason = h.get('error', 'Unknown error')
            prompt += f"- Query resulted in: {reason}\n"
            
    prompt += """
Please optimize the current query to improve execution time.
Techniques to consider:
1. Reorder triple patterns (most selective first).
2. Move filters as early as possible.
3. Replace slow filters with VALUES where applicable.
4. Eliminate cross-products.

CRITICAL: The optimized query MUST return the exact same results as the original query.
Return ONLY the optimized SPARQL query.
"""
    return prompt
