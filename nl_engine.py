from typing import Dict, Any
from openai import OpenAI
import sparql_executor
import algebra_engine
import optimizer_engine
from rdflib.plugins.sparql.parser import parseQuery

def nl_to_sparql(text: str, endpoint: str, llm_endpoint: str, llm_model: str) -> Dict[str, Any]:
    """
    Translates Natural Language to a SPARQL query, executes it, and optimizes it.
    """
    results = {
        "original_nl": text,
        "generated_query": None,
        "generated_algebra": None,
        "optimized_query": None,
        "execution_results": None,
        "success": False,
        "error": None
    }
    
    # 1. Get Schema
    schema_info = sparql_executor.get_endpoint_schema(endpoint)
    
    # 2. Generate initial SPARQL query
    try:
        client = optimizer_engine.get_llm_client(llm_endpoint)
        
        prompt = f"""
You are an expert SPARQL developer. Translate the following natural language request into a valid SPARQL query.

Natural Language Request: "{text}"

Target Endpoint Schema Info:
{schema_info}

CRITICAL: Return ONLY the raw SPARQL query string. Do not include markdown formatting, explanations, or any other text.
"""
        response = client.chat.completions.create(
            model=llm_model,
            messages=[
                {"role": "system", "content": "You are a SPARQL query generator. Output ONLY raw SPARQL."},
                {"role": "user", "content": prompt}
            ],
            temperature=0.2
        )
        
        generated_query = response.choices[0].message.content.strip()
        if generated_query.startswith("```"):
            generated_query = "\n".join(generated_query.split("\n")[1:-1])
            
        results["generated_query"] = generated_query
        
        # 3. Validate syntax
        try:
            parseQuery(generated_query)
        except Exception as e:
            results["error"] = f"LLM generated invalid SPARQL syntax: {str(e)}\nQuery: {generated_query}"
            return results
            
        # 4. Generate algebra for initial query
        alg_res = algebra_engine.parse_to_algebra(generated_query)
        if alg_res["success"]:
            results["generated_algebra"] = alg_res["tree"]
            
        # 5. Optimize the generated query
        # Note: We use max_iterations=3 here to save time on the initial generation phase
        opt_res = optimizer_engine.optimize_query(
            generated_query, 
            endpoint, 
            llm_endpoint, 
            llm_model, 
            max_iterations=3
        )
        
        if opt_res["success"]:
            results["optimized_query"] = opt_res["best_query"]
            results["optimization_details"] = opt_res
            final_query_to_run = opt_res["best_query"]
        else:
            # Fallback to generated if optimization fails
            final_query_to_run = generated_query
            results["error"] = f"Optimization failed: {opt_res.get('error')}. Using initial generation."
            
        # 6. Execute final query to get results
        exec_res = sparql_executor.execute_query(final_query_to_run, endpoint)
        if exec_res["success"]:
            results["execution_results"] = exec_res
            results["success"] = True
        else:
            results["error"] = f"Final query execution failed: {exec_res.get('error')}"
            
    except Exception as e:
        results["error"] = f"NL to SPARQL process failed: {str(e)}"
        
    return results
