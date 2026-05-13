import json
from typing import Any

from rdflib.plugins.sparql.algebra import translateQuery
from rdflib.plugins.sparql.parser import parseQuery
from rdflib.plugins.sparql.sparql import CompValue

# Attributes that are rdflib internals — removed before sending to UI
_INTERNAL_ATTRS = {"_vars", "datasetClause"}

# Keys in CompValue that represent child patterns, not attributes
_CHILD_KEYS = {"p", "p1", "p2"}


def parse_to_algebra(query_str: str) -> dict:
    """Parse a SPARQL query and return its algebra tree."""
    try:
        parse_tree = parseQuery(query_str)
        algebra_tree = translateQuery(parse_tree)
        algebra_root = getattr(algebra_tree, "algebra", algebra_tree)

        tree_dict = algebra_to_tree(algebra_root)

        # Skip the outer SelectQuery wrapper — the interesting tree starts at Project
        if tree_dict.get("name") == "SelectQuery" and tree_dict.get("children"):
            tree_dict = tree_dict["children"][0]

        # Fix variable prefixes and remove internal attrs
        _clean_tree(tree_dict)

        return {
            "success": True,
            "tree": tree_dict,
            "algebra_text": str(algebra_root),
        }
    except Exception as e:
        return {"success": False, "error": str(e)}


def _clean_tree(node: dict) -> None:
    """Fix SPARQL variable ? prefixes and remove internal/debug attributes."""
    attrs = node.get("attributes", {})

    # Fix variable names in triples
    if "triples" in attrs:
        triples = attrs["triples"]
        fixed = []
        for t in triples:
            fixed.append([_ensure_var_prefix(v) for v in t])
        attrs["triples"] = fixed

    # Fix PV (projected variables)
    if "PV" in attrs:
        pv = attrs["PV"]
        if isinstance(pv, list):
            attrs["PV"] = [_ensure_var_prefix(v) for v in pv]
        elif isinstance(pv, str):
            attrs["PV"] = _ensure_var_prefix(pv)

    # Regenerate description with fixed attributes (before we delete them)
    node["description"] = _generate_description(node.get("name", ""), attrs)

    # Remove internal/debug attributes AFTER description is generated
    for key in list(attrs.keys()):
        if key in _INTERNAL_ATTRS or key.startswith("_"):
            del attrs[key]
    # Remove PV from attributes (shown in description only)
    if "PV" in attrs:
        del attrs["PV"]
    # Remove trivial TrueFilter expr ("true") from Join/LeftJoin — it's an rdflib internal
    if "expr" in attrs and str(attrs.get("expr", "")).strip() == "true":
        del attrs["expr"]
    if not attrs:
        node.pop("attributes", None)

    for child in node.get("children", []):
        _clean_tree(child)


def _ensure_var_prefix(val: str) -> str:
    """Ensure SPARQL variables have the '?' prefix.
    rdflib strips it internally but we need it for display."""
    if not isinstance(val, str):
        return str(val)
    if val.startswith("?"):
        return val
    if val.startswith("http") or val.startswith("urn") or val.startswith("<"):
        return val
    if len(val) <= 30 and not val.startswith('"') and "/" not in val and "#" not in val:
        return f"?{val}"
    return val


def algebra_to_tree(node: Any) -> dict:
    """Recursively convert an rdflib SPARQL Algebra structure into a UI-friendly dict."""
    if isinstance(node, CompValue):
        return _compvalue_to_tree(node)
    elif isinstance(node, list):
        items = [algebra_to_tree(c) for c in node if c is not None]
        return {
            "name": "Sequence",
            "type": "collection",
            "children": items,
            "description": f"Sequence of {len(items)} operations",
        }
    elif isinstance(node, dict) and not isinstance(node, CompValue):
        result = {
            "name": node.get("name", "Object"),
            "type": "object",
            "children": [],
        }
        for k, v in node.items():
            if isinstance(v, CompValue):
                result["children"].append(algebra_to_tree(v))
        return result
    else:
        name = str(node)
        return {
            "name": name,
            "type": "leaf",
            "description": name[:40],
            "children": [],
        }


def _compvalue_to_tree(node: CompValue) -> dict:
    """Convert a CompValue node to a tree dict with proper children handling."""
    op_name = node.name

    result = {
        "name": op_name,
        "type": "operator",
        "children": [],
    }

    # --- Collect child patterns by operator type ---

    if op_name == "BGP":
        if "p" in node and node["p"] is not None:
            result["children"].append(algebra_to_tree(node["p"]))

    elif op_name in ("Join", "LeftJoin", "Minus"):
        if "p1" in node and node["p1"] is not None:
            result["children"].append(algebra_to_tree(node["p1"]))
        if "p2" in node and node["p2"] is not None:
            result["children"].append(algebra_to_tree(node["p2"]))

    elif op_name == "Union":
        if "p1" in node and node["p1"] is not None:
            result["children"].append(algebra_to_tree(node["p1"]))
        if "p2" in node and node["p2"] is not None:
            result["children"].append(algebra_to_tree(node["p2"]))

    elif op_name in ("Project", "Distinct", "Reduced", "ToMultiSet"):
        if "p" in node and node["p"] is not None:
            result["children"].append(algebra_to_tree(node["p"]))

    elif op_name in ("Filter", "Having"):
        if "p" in node and node["p"] is not None:
            result["children"].append(algebra_to_tree(node["p"]))

    elif op_name in ("OrderBy", "Group"):
        if "p" in node and node["p"] is not None:
            result["children"].append(algebra_to_tree(node["p"]))

    elif op_name == "Slice":
        if "p" in node and node["p"] is not None:
            result["children"].append(algebra_to_tree(node["p"]))

    elif op_name == "Extend":
        if "p" in node and node["p"] is not None:
            result["children"].append(algebra_to_tree(node["p"]))

    elif op_name == "SelectQuery":
        if "p" in node and node["p"] is not None:
            result["children"].append(algebra_to_tree(node["p"]))

    else:
        # Fallback: scan all keys for CompValue children
        for key, value in node.items():
            if key in _CHILD_KEYS or key in _INTERNAL_ATTRS or key == "triples":
                continue
            if isinstance(value, CompValue):
                result["children"].append(algebra_to_tree(value))
        # Also check standard child keys
        for key in ("p", "p1", "p2"):
            if key in node and isinstance(node[key], CompValue):
                child = algebra_to_tree(node[key])
                if not any(
                    c.get("name") == child.get("name")
                    and c.get("description") == child.get("description")
                    for c in result["children"]
                ):
                    result["children"].append(child)

    # --- Extract attributes ---
    attrs = _extract_attrs(node, op_name)
    if attrs:
        result["attributes"] = attrs

    # --- BGP triples ---
    if op_name == "BGP" and "triples" in node:
        triples = []
        for t in node["triples"]:
            if isinstance(t, tuple) and len(t) == 3:
                triples.append([str(t[0]), str(t[1]), str(t[2])])
        if triples:
            if "attributes" not in result:
                result["attributes"] = {}
            result["attributes"]["triples"] = triples

    # --- QLever-style name and description ---
    result["op_name"] = _map_op_name(op_name)
    result["description"] = _generate_description(op_name, result.get("attributes", {}))

    return result


def _extract_attrs(node: CompValue, op_name: str) -> dict:
    """Extract display-worthy attributes from a CompValue node.
    PV is kept for description generation but removed later by _clean_tree."""
    attrs = {}

    for key, value in node.items():
        # Skip child pattern keys
        if key in _CHILD_KEYS:
            continue
        # Skip internal/debug keys (but keep PV for description)
        if key.startswith("_") or key == "datasetClause":
            continue
        # Skip triples (handled separately in BGP)
        if key == "triples":
            continue

        # Format expressions as readable strings
        if key == "expr" and isinstance(value, CompValue):
            attrs["expr"] = _format_expr(value)
            continue
        if key == "expr" and not isinstance(value, (CompValue, dict, list)):
            attrs["expr"] = _ensure_var_prefix(str(value))[:60]
            continue

        # Skip other CompValue children (they become tree nodes)
        if isinstance(value, CompValue):
            continue

        # Handle lists of simple values (like PV)
        if isinstance(value, list):
            if all(not isinstance(v, (CompValue, dict, list)) for v in value):
                attrs[key] = [str(v) for v in value]
        elif not isinstance(value, (dict, list)):
            attrs[key] = str(value)

    return attrs


def _format_expr(expr: Any) -> str:
    """Recursively format an rdflib expression CompValue for display.
    Adds ? prefix to SPARQL variables."""
    if isinstance(expr, CompValue):
        name = expr.name
        if name == "RelationalExpression":
            left = _format_expr(expr.get("expr", ""))
            op = expr.get("op", "?")
            right = _format_expr(expr.get("other", ""))
            result = f"{left} {op} {right}"
            return result[:60] if len(result) > 60 else result
        if name == "ConditionalOrExpression":
            parts = [_format_expr(expr.get("expr", ""))]
            other = expr.get("other")
            if other:
                parts.append(_format_expr(other))
            return " || ".join(p for p in parts if p)
        if name == "ConditionalAndExpression":
            parts = [_format_expr(expr.get("expr", ""))]
            other = expr.get("other")
            if other:
                parts.append(_format_expr(other))
            return " && ".join(p for p in parts if p)
        if name == "Function":
            func_name = expr.get("name", "")
            args = []
            for k in expr:
                if k not in ("name", "_vars") and not isinstance(expr[k], CompValue):
                    args.append(_ensure_var_prefix(str(expr[k])))
            if args:
                return f"{func_name}({', '.join(args)})"[:60]
            return str(func_name)
        if name == "BuiltInCall":
            func = expr.get("name", "?")
            args = []
            for k, v in expr.items():
                if k in ("name", "_vars"):
                    continue
                if isinstance(v, CompValue):
                    args.append(_format_expr(v))
                else:
                    args.append(_ensure_var_prefix(str(v)))
            return f"{func}({', '.join(args)})"[:60]
        if name == "TrueFilter":
            return "true"
        # Fallback
        inner = {k: v for k, v in expr.items() if k not in ("name", "_vars")}
        if inner:
            return f"{name}({inner})"[:60]
        return name
    s = str(expr)
    return _ensure_var_prefix(s[:60])


def _local_name(uri: str) -> str:
    """Extract local name from URI, add ? prefix for variables."""
    if not isinstance(uri, str):
        s = str(uri)
        return s if s.startswith("?") else f"?{s}"
    if uri.startswith("?"):
        return uri
    if "#" in uri:
        local = uri.split("#")[-1]
    elif "/" in uri:
        local = uri.split("/")[-1]
    else:
        return uri
    return local if local else uri


def _format_triple(triple: list) -> str:
    """Format a triple pattern for display with ? prefix on variables."""
    if not triple or len(triple) != 3:
        return "?"
    s, p, o = triple
    s_str = _local_name(s) if "http" in s else _ensure_var_prefix(s)
    p_str = _local_name(p) if "http" in p else _ensure_var_prefix(p)
    o_str = _local_name(o) if "http" in o else _ensure_var_prefix(o)
    if len(s_str) > 25:
        s_str = s_str[:22] + "..."
    if len(p_str) > 25:
        p_str = p_str[:22] + "..."
    if len(o_str) > 25:
        o_str = o_str[:22] + "..."
    return f"{s_str} {p_str} {o_str}"


def _map_op_name(rdflib_name: str) -> str:
    """Map rdflib names to QLever-style execution names."""
    mapping = {
        "BGP": "SCAN",
        "Project": "SELECT",
        "Filter": "FILTER",
        "Join": "INNER JOIN",
        "LeftJoin": "OPTIONAL JOIN",
        "Union": "UNION",
        "OrderBy": "SORT",
        "Slice": "LIMIT/OFFSET",
        "Extend": "BIND",
        "Distinct": "DISTINCT",
        "Group": "GROUP BY",
        "ToMultiSet": "TO MULTISET",
        "Reduced": "REDUCED",
        "Having": "HAVING",
        "Minus": "MINUS",
        "SelectQuery": "QUERY",
    }
    return mapping.get(rdflib_name, rdflib_name.upper())


def _generate_description(name: str, attrs: dict) -> str:
    """Generate a concise description for an operator."""
    if name == "BGP":
        triples = attrs.get("triples", [])
        count = len(triples)
        if count == 0:
            return "Empty pattern"
        if count == 1:
            return _format_triple(triples[0])
        return f"{count} triple patterns"

    if name == "Project":
        pv = attrs.get("PV", [])
        if isinstance(pv, list) and pv:
            clean = [v if str(v).startswith("?") else f"?{v}" for v in pv]
            if len(clean) <= 4:
                return ", ".join(clean)
            return f"{len(clean)} variables"
        return "Project"

    if name == "Filter":
        expr = attrs.get("expr", "")
        if expr:
            expr_str = str(expr)
            if len(expr_str) > 45:
                expr_str = expr_str[:42] + "..."
            return f"FILTER({expr_str})"
        return "FILTER"

    if name == "Join":
        return "⨝ Inner Join"

    if name == "LeftJoin":
        return "⟕ Optional"

    if name == "Union":
        return "⊎ Union"

    if name == "OrderBy":
        return "⇅ Sort"

    if name == "Slice":
        length = attrs.get("length")
        start = attrs.get("start", "0")
        if length:
            return (
                f"LIMIT {length}"
                if str(start) == "0"
                else f"OFFSET {start}, LIMIT {length}"
            )
        return "Slice"

    if name == "Extend":
        var = attrs.get("var", "?")
        return f"BIND {var}"

    if name == "Distinct":
        return "◇ DISTINCT"

    if name == "Group":
        return "⌗ GROUP BY"

    if name == "Having":
        return "HAVING"

    if name == "Reduced":
        return "REDUCED"

    if name == "Minus":
        return "⊖ MINUS"

    if name == "ToMultiSet":
        return "VALUES"

    return name
