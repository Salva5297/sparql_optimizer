import time
import json
from SPARQLWrapper import SPARQLWrapper, JSON
from typing import Dict, Any, List

def execute_query(query: str, endpoint: str, timeout: int = 30) -> Dict[str, Any]:
    """
    Executes a SPARQL query against a given endpoint and measures execution time.
    """
    sparql = SPARQLWrapper(endpoint)
    sparql.setQuery(query)
    sparql.setReturnFormat(JSON)
    sparql.setTimeout(timeout)

    start_time = time.time()
    try:
        results = sparql.queryAndConvert()
        execution_time = time.time() - start_time
        
        # Determine if it's a SELECT/ASK or CONSTRUCT/DESCRIBE query result
        # SPARQLWrapper returns a dict for JSON results (SELECT/ASK)
        if isinstance(results, dict):
            if "results" in results and "bindings" in results["results"]:
                return {
                    "success": True,
                    "results": results["results"]["bindings"],
                    "execution_time_ms": execution_time * 1000,
                    "type": "SELECT",
                    "variables": results.get("head", {}).get("vars", [])
                }
            elif "boolean" in results:
                return {
                    "success": True,
                    "results": [{"boolean": results["boolean"]}],
                    "execution_time_ms": execution_time * 1000,
                    "type": "ASK"
                }
        
        # If it's a graph result (not handled well by JSON return format directly, but just in case)
        return {
            "success": True,
            "results": str(results),
            "execution_time_ms": execution_time * 1000,
            "type": "OTHER"
        }

    except Exception as e:
        execution_time = time.time() - start_time
        return {
            "success": False,
            "error": str(e),
            "execution_time_ms": execution_time * 1000
        }

def normalize_results(results: List[Dict]) -> str:
    """
    Normalizes a list of SPARQL result bindings to a string for comparison.
    Sorts the results so order doesn't matter unless ORDER BY was used.
    """
    if not results:
        return "[]"
    
    normalized_list = []
    for row in results:
        normalized_row = {}
        for var, val in row.items():
            # Simplify the binding representation
            if isinstance(val, dict) and "value" in val:
                normalized_row[var] = val["value"]
            else:
                normalized_row[var] = str(val)
        
        # Convert row to a sortable tuple
        row_tuple = tuple(sorted(normalized_row.items()))
        normalized_list.append(row_tuple)
    
    # Sort the list of rows
    normalized_list.sort()
    return json.dumps(normalized_list)

def compare_results(results_a: List[Dict], results_b: List[Dict]) -> bool:
    """
    Compares two sets of SPARQL results for semantic equivalence.
    """
    if not results_a and not results_b:
        return True
    
    if len(results_a) != len(results_b):
        return False
    
    # Normalize and compare
    norm_a = normalize_results(results_a)
    norm_b = normalize_results(results_b)
    
    return norm_a == norm_b

def get_endpoint_schema(endpoint: str) -> str:
    """
    Attempts to retrieve a basic schema summary from the endpoint.
    This helps the LLM understand the available data.
    """
    schema_info = []
    
    # Query to get a few classes
    class_query = """
    SELECT DISTINCT ?class WHERE {
      [] a ?class .
    } LIMIT 20
    """
    
    # Query to get a few properties
    prop_query = """
    SELECT DISTINCT ?prop WHERE {
      [] ?prop [] .
    } LIMIT 20
    """
    
    try:
        class_res = execute_query(class_query, endpoint, timeout=10)
        if class_res.get("success"):
            classes = [b.get("class", {}).get("value", "") for b in class_res.get("results", [])]
            schema_info.append(f"Sample Classes: {', '.join([c for c in classes if c])}")
            
        prop_res = execute_query(prop_query, endpoint, timeout=10)
        if prop_res.get("success"):
            props = [b.get("prop", {}).get("value", "") for b in prop_res.get("results", [])]
            schema_info.append(f"Sample Properties: {', '.join([p for p in props if p])}")
            
    except Exception as e:
        schema_info.append(f"Could not retrieve schema: {e}")
        
    return "\n".join(schema_info)
