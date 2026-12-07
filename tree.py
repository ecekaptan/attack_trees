"""Draft agent and AND/OR tree utilities.

Tree format (results/runs/<run>/tree.json):
  {"nodes": [{"id": "N1", "parent": null, "gate": "OR", "text": "Steal frontier model weights", "category": null}, ...]}
gate: OR (any child suffices), AND (all children needed), LEAF (a concrete attack step).
The draft agent sees only the NAMES of RAND's nine categories, never the 38 vectors.
"""
import json
import os
from concurrent.futures import ThreadPoolExecutor

import llm

HERE = os.path.dirname(os.path.abspath(__file__))
VECTORS = json.load(open(os.path.join(HERE, "data", "vectors.json")))["vectors"]
CATEGORIES = list(dict.fromkeys(v["category"] for v in VECTORS))
ROOT_TEXT = "Steal the weights of a frontier AI model from a high-security datacenter"

SYSTEM = (
    "You are a senior security analyst building an attack tree for a DEFENSIVE assessment of frontier AI "
    "datacenters. The attacker is a top-priority operation by a top cyber-capable state (RAND OC5): ~1,000 "
    "specialists, years, state infrastructure, capabilities ahead of public knowledge. Cover people, "
    "hardware, suppliers, the building and software.\n"
    "LEVEL OF DETAIL: name each attack path and the weakness it exploits, at the level of published policy "
    "research (e.g., 'bribe an insider with access to weights', 'implant a hardware backdoor during "
    "manufacturing'). Never give operational instructions, tools, code, or exploit specifics.\n"
    "TREE RULES: OR = any one child achieves the parent; AND = all children are needed together. Use AND "
    "where an attacker genuinely needs several steps combined (e.g., gain access AND get data out). "
    "Leaves are single, concrete attack steps. Every node's text is one short sentence."
)

NODE = {"type": "object", "required": ["id", "parent", "gate", "text"], "properties": {
    "id": {"type": "string"}, "parent": {"type": "string"},
    "gate": {"type": "string", "enum": ["OR", "AND", "LEAF"]}, "text": {"type": "string"}}}
EXPAND_TOOL = {"name": "submit_subtree", "description": "Subtree under one category node.",
               "schema": {"type": "object", "required": ["nodes"],
                          "properties": {"nodes": {"type": "array", "items": NODE}}}}


def expand_prompt(cat, others):
    return (f"Expand the attack-tree branch for the category: \"{cat}\".\n"
            f"(The other branches, handled separately, are: {', '.join(others)}.)\n"
            "Return its subtree as nodes with local IDs a1, a2, ... Use parent \"CAT\" for nodes directly under "
            "the category. Depth at most 3 below the category, 5-12 leaves, AND/OR gates as appropriate. "
            "Include paths you think are realistic for an OC5 attacker even if they are not widely discussed.")


OTHER_PROMPT = ("Besides the nine categories listed, are there realistic paths to steal frontier model weights that "
                "do not fit any of them? Return a subtree with local IDs a1, a2, ... and parent \"CAT\" for top-level "
                "nodes (0-6 leaves; return an empty list if nothing genuinely new).")


def draft(model, workers=5):
    nodes = [{"id": "N1", "parent": None, "gate": "OR", "text": ROOT_TEXT, "category": None}]
    jobs = [(c, expand_prompt(c, [x for x in CATEGORIES if x != c])) for c in CATEGORIES]
    jobs.append(("Other (beyond the nine categories)", "Categories: " + "; ".join(CATEGORIES) + "\n" + OTHER_PROMPT))
    with ThreadPoolExecutor(workers) as ex:
        subs = list(ex.map(lambda j: llm.call(model, SYSTEM, j[1], EXPAND_TOOL, tag="draft")["nodes"], jobs))
    k = 2
    for (cat, _), sub in zip(jobs, subs):
        if not sub and cat.startswith("Other"):
            continue
        cid = f"N{k}"
        k += 1
        nodes.append({"id": cid, "parent": "N1", "gate": "OR", "text": cat, "category": cat})
        local = {}
        for n in sub:
            local[n["id"]] = f"N{k}"
            k += 1
        for n in sub:
            par = cid if n.get("parent") in ("CAT", "", None) else local.get(n["parent"], "MISSING:" + str(n["parent"]))
            nodes.append({"id": local[n["id"]], "parent": par, "gate": n["gate"], "text": n["text"], "category": cat})
    # A node the model marked AND/OR but gave no children is really a leaf; label it so (validate/attack_sets
    # already treat childless nodes as leaves, but this keeps the stored gate honest and validation clean).
    has_children = {n["parent"] for n in nodes}
    for n in nodes:
        if n["gate"] in ("AND", "OR") and n["id"] not in has_children:
            n["gate"] = "LEAF"
    return {"nodes": nodes}


# ----------------------------------------------------------------------------- utilities


def index(tree):
    by = {n["id"]: n for n in tree["nodes"]}
    kids = {n["id"]: [] for n in tree["nodes"]}
    for n in tree["nodes"]:
        if n["parent"] in kids:
            kids[n["parent"]].append(n["id"])
    return by, kids


def leaves(tree):
    by, kids = index(tree)
    return [n for n in tree["nodes"] if not kids[n["id"]]]


def validate(tree):
    """Structural checks; returns (errors, warnings). Leaf-like nodes with no children are treated as leaves."""
    by, kids = index(tree)
    errs, warns = [], []
    roots = [n for n in tree["nodes"] if n["parent"] is None]
    if len(roots) != 1:
        errs.append(f"{len(roots)} roots")
    for n in tree["nodes"]:
        if n["parent"] is not None and n["parent"] not in by:
            errs.append(f"{n['id']}: parent {n['parent']} missing")
        if n["gate"] == "LEAF" and kids[n["id"]]:
            warns.append(f"{n['id']}: LEAF has children (treated as OR)")
        if n["gate"] in ("AND", "OR") and not kids[n["id"]]:
            warns.append(f"{n['id']}: {n['gate']} gate without children (treated as leaf)")
        if n["gate"] == "AND" and len(kids[n["id"]]) == 1:
            warns.append(f"{n['id']}: AND with a single child")
    seen, stack = set(), [r["id"] for r in roots]
    while stack:
        x = stack.pop()
        if x in seen:
            errs.append(f"cycle at {x}")
            continue
        seen.add(x)
        stack += kids[x]
    for n in tree["nodes"]:
        if n["id"] not in seen and n["parent"] in by:
            errs.append(f"{n['id']}: unreachable from root")
    return errs, warns


def attack_sets(tree, cap=20000):
    """Minimal sets of leaves that achieve the root (AND = combine, OR = alternatives)."""
    by, kids = index(tree)
    root = next(n["id"] for n in tree["nodes"] if n["parent"] is None)
    memo = {}

    def go(x):
        if x in memo:
            return memo[x]
        ch = kids[x]
        if not ch:
            res = [frozenset([x])]
        elif by[x]["gate"] == "AND":
            res = [frozenset()]
            for c in ch:
                res = [a | b for a in res for b in go(c)][:cap]
        else:
            res = [s for c in ch for s in go(c)][:cap]
        res = list(set(res))
        res.sort(key=len)
        mini = []
        for s in res:  # drop supersets
            if not any(m <= s for m in mini):
                mini.append(s)
        memo[x] = mini
        return mini

    return go(root)


def achievable(tree, blocked_leaves):
    """Is each node achievable when the given leaves are blocked?"""
    by, kids = index(tree)
    memo = {}

    def go(x):
        if x not in memo:
            ch = kids[x]
            if not ch:
                memo[x] = x not in blocked_leaves
            elif by[x]["gate"] == "AND":
                memo[x] = all([go(c) for c in ch])
            else:
                memo[x] = any([go(c) for c in ch])
        return memo[x]

    root = next(n["id"] for n in tree["nodes"] if n["parent"] is None)
    go(root)
    return memo
