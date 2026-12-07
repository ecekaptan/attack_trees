"""Evidence agent: grades every node against the fixed corpus, never deletes it.

documented  : a passage describes this attack step as having happened, or as an established technique
plausible   : passages support the ingredients (capability, access, precedent) but not this exact step
speculative : no passage in the corpus supports it

The agent must quote the passage it relies on. quote_check then verifies, mechanically, that the quote
appears verbatim in that passage. A 'documented' or 'plausible' label whose quote fails is downgraded and
flagged, so the final label never rests on the model's word alone.
"""
import json
from concurrent.futures import ThreadPoolExecutor

import corpus
import llm
import tree as T

SYSTEM = (
    "You grade nodes of a defensive attack tree (theft of frontier AI model weights) against evidence "
    "passages from a FIXED set of public sources. For each node, decide:\n"
    "- documented: a passage describes this attack step happening in reality, or presents it as an established "
    "technique;\n- plausible: passages support its ingredients (capability, access, precedent) but not the exact step;\n"
    "- speculative: none of the passages supports it.\n"
    "Never drop a node. For documented or plausible, copy ONE verbatim quote (8-40 words, exact characters) from the "
    "passage you rely on and give that passage's ID. For speculative, leave quote and passage_id empty. "
    "Judge only from the passages given, not from memory."
)
TOOL = {"name": "submit_evidence", "description": "Evidence grade per node.",
        "schema": {"type": "object", "required": ["grades"], "properties": {"grades": {"type": "array", "items": {
            "type": "object", "required": ["node_id", "label", "passage_id", "quote", "reason"],
            "properties": {"node_id": {"type": "string"},
                           "label": {"type": "string", "enum": ["documented", "plausible", "speculative"]},
                           "passage_id": {"type": "string"}, "quote": {"type": "string"},
                           "reason": {"type": "string"}}}}}}}
DOWN = {"documented": "plausible", "plausible": "speculative", "speculative": "speculative"}


def grade(model, tree, k=4, batch=8, workers=4):
    by, kids = T.index(tree)
    targets = [n for n in tree["nodes"] if n["parent"] is not None]
    passages = {}
    items = []
    for n in targets:
        q = f"{n['text']} {n.get('category') or ''}"
        if n["parent"] in by and by[n["parent"]]["parent"] is not None:
            q += " " + by[n["parent"]]["text"]
        hits = corpus.search(q, k)
        for h in hits:
            passages[h["id"]] = h
        items.append((n, hits))

    def run(chunk):
        msg = "\n\n".join(
            f"NODE {n['id']} ({n['gate']}; branch: {n.get('category')}): {n['text']}\nPASSAGES:\n"
            + ("\n".join(f"  [{h['id']}] {h['title']} :: {h['text']}" for h in hits) or "  (none retrieved)")
            for n, hits in chunk)
        return llm.call(model, SYSTEM, msg, TOOL, tag="evidence")["grades"]

    offered = {n["id"]: {h["id"] for h in hits} for n, hits in items}
    out = {}

    def record(g):
        nid = g["node_id"]
        if nid not in offered or nid in out:
            return
        rec = {"model_label": g["label"], "label": g["label"], "passage_id": g["passage_id"], "quote": g["quote"],
               "reason": g["reason"], "verified": False, "flag": ""}
        if g["label"] != "speculative":
            # Accept any passage that was actually retrieved: the model only ever sees passages from its own
            # chunk, so a cited id that exists was shown to it. The verbatim quote check below is the real guard,
            # so don't reject a genuine quote just because that passage was retrieved for a sibling node.
            p = passages.get(g["passage_id"])
            if p is None:
                rec["flag"] = "passage_not_offered"  # cited an id that was never retrieved for any node
            elif not corpus.quote_ok(g["quote"], p["text"]):
                rec["flag"] = "quote_not_found"
            else:
                rec["verified"] = True
                rec.update(source_title=p["title"], source_url=p["url"])
            if not rec["verified"]:
                rec["label"] = DOWN[g["label"]]
        out[nid] = rec

    def grade_chunks(chunk_items, size):
        chunks = [chunk_items[i:i + size] for i in range(0, len(chunk_items), size)]
        with ThreadPoolExecutor(workers) as ex:
            for res in ex.map(run, chunks):
                for g in res:
                    record(g)

    grade_chunks(items, batch)
    # Second pass: re-grade nodes the model skipped, in small chunks. Verbose trees make some models omit
    # a few nodes per long batch; a tighter retry recovers them before they are written off as "missing".
    missing = [(n, hits) for n, hits in items if n["id"] not in out]
    if missing:
        grade_chunks(missing, 2)

    for n in targets:  # anything still ungraded after the retry pass
        out.setdefault(n["id"], {"model_label": "", "label": "speculative", "passage_id": "", "quote": "",
                                 "reason": "not graded by the model", "verified": False, "flag": "missing"})
    return out


def summary(ev):
    from collections import Counter
    m = Counter(e["model_label"] for e in ev.values())
    f = Counter(e["label"] for e in ev.values())
    claimed = sum(1 for e in ev.values() if e["model_label"] in ("documented", "plausible"))
    ok = sum(1 for e in ev.values() if e["verified"])
    return {"nodes": len(ev), "model_labels": dict(m), "final_labels": dict(f),
            "quotes_claimed": claimed, "quotes_verified": ok,
            "quote_verification_rate": round(ok / claimed, 3) if claimed else None,
            "flags": dict(Counter(e["flag"] for e in ev.values() if e["flag"]))}
