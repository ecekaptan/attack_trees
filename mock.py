"""Fake model for dry runs (--model mock). Builds a plausible tree from RAND category names, grades it with
quotes from the offered passages (some deliberately mangled so the quote check has work to do), and tags
controls. Never report mock numbers."""
import hashlib
import json
import random
import re

import llm

_n = [0]
BANK = {
    "Running unauthorized code": ["Exploit an unpatched flaw in host software", "Use a zero-day in the orchestration layer",
                                  "Chain flaws to reach enclave hosts"],
    "Compromising existing credentials": ["Phish an operations engineer", "Crack weak service passwords",
                                          "Reuse leaked administrator credentials", "Escalate privileges from a foothold"],
    "Undermining the access control system itself": ["Break the authentication protocol", "Exploit a backdoor in the access system",
                                                     "Steal signing keys that the protocol trusts"],
    "Bypassing primary security system altogether": ["Find an unprotected backup copy of weights",
                                                     "Use a weaker alternative login path", "Exploit a misconfigured policy"],
    "Nontrivial access to data or networks": ["Bridge into an air-gapped network", "Read keys through electromagnetic emanations",
                                              "Tap an inter-facility link"],
    "Unauthorized physical access to systems": ["Plant a device during escorted maintenance", "Tailgate through a vestibule",
                                                "Defeat tamper protection on an accelerator", "Seize the facility by force"],
    "Supply chain attacks": ["Implant a hardware backdoor during manufacturing", "Compromise a software dependency",
                             "Abuse a vendor's maintenance access"],
    "Human intelligence": ["Bribe a custodian with weight access", "Extort an employee", "Place an operative as a new hire",
                           "Recruit two custodians to defeat dual authorization"],
    "AI-specific attack vectors": ["Trigger code execution through crafted model inputs", "Poison training data via the staging area",
                                   "Extract the model through its outputs"],
}
OTHER = ["Obtain weights legally compelled from a foreign subsidiary", "Acquire weights from a decommissioned storage device"]


def _r(s):
    _n[0] += 1
    return random.Random(int(hashlib.md5(f"{s}{_n[0] // 15}".encode()).hexdigest(), 16))


def mock(model, system, user, tool):
    name = tool["name"]
    r = _r(user)
    if name == "submit_subtree":
        m = re.search(r'category: "([^"]+)"', user)
        if not m:
            leaves = OTHER[: r.choice([0, 1, 2])]
            out = {"nodes": [{"id": f"a{i}", "parent": "CAT", "gate": "LEAF", "text": t} for i, t in enumerate(leaves, 1)]}
        else:
            items = BANK[m.group(1)][:]
            r.shuffle(items)
            items = items[: r.randint(2, len(items))]
            nodes = [{"id": "a1", "parent": "CAT", "gate": "AND", "text": f"Gain a foothold and exfiltrate ({m.group(1).lower()})"},
                     {"id": "a2", "parent": "a1", "gate": "OR", "text": "Gain a foothold"},
                     {"id": "a3", "parent": "a1", "gate": "LEAF", "text": "Get the data out past the bandwidth limiter"}]
            for i, t in enumerate(items, 4):
                nodes.append({"id": f"a{i}", "parent": "a2" if i % 2 else "CAT", "gate": "LEAF", "text": t})
            out = {"nodes": nodes}
    elif name == "submit_evidence":
        grades = []
        for block in user.split("\n\nNODE ")[0:]:
            nid = re.search(r"(N\d+|H\d+)", block).group(1)
            ps = re.findall(r"\[([^\]]+#\d+)\] .*? :: (.+)", block)
            lab = r.choice(["documented", "plausible", "plausible", "speculative"]) if ps else "speculative"
            if lab == "speculative":
                grades.append({"node_id": nid, "label": lab, "passage_id": "", "quote": "", "reason": "mock"})
                continue
            pid, txt = r.choice(ps)
            w = txt.split()
            s = r.randrange(max(1, len(w) - 12))
            q = " ".join(w[s:s + 12])
            if r.random() < 0.15:
                q = q.replace(" the ", " a ", 1) + " (paraphrased)"  # a bad quote for the checker to catch
            grades.append({"node_id": nid, "label": lab, "passage_id": pid, "quote": q, "reason": "mock"})
        out = {"grades": grades}
    elif name == "submit_vector_map":
        import tree as T
        leaves = json.loads(user[user.find("["):])
        out = {"mappings": []}
        for lf in leaves:
            words = set(re.findall(r"[a-z]{5,}", lf["text"].lower()))
            best = max(T.VECTORS, key=lambda v: len(words & set(re.findall(r"[a-z]{5,}", (v["name"] + " " + v["description"]).lower()))))
            hit = len(words & set(re.findall(r"[a-z]{5,}", (best["name"] + " " + best["description"]).lower())))
            out["mappings"].append({"node_id": lf["node_id"], "vector_ids": [best["id"]] if hit else []})
    elif name == "submit_control_tags":
        import analysis as A
        leaves = json.loads(user[user.find("["):])
        tags = []
        for lf in leaves:
            cs = []
            for cid in r.sample(list(A.CTEXT), r.choice([0, 0, 1, 2])):
                w = A.CTEXT[cid].split()
                cs.append({"control_id": cid, "quote": " ".join(w[:8])})
            tags.append({"node_id": lf["node_id"], "controls": cs})
        out = {"tags": tags}
    else:
        raise ValueError(name)
    return out, {"in": (len(system) + len(user)) // 4, "out": len(json.dumps(out)) // 4, "cached": len(system) // 4}


llm.MOCK = mock
