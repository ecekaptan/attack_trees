"""Attack trees that argue back — evidence-graded attack trees for frontier AI weights, with an SL5 layer.

    python cli.py ingest                                   # build the evidence corpus from sources/
    python cli.py draft    --runs 3                        # draft agent (default model: Sonnet 5.5)
    python cli.py evidence                                 # evidence agent + quote check, all runs
    python cli.py rand                                     # map leaves to RAND's 38 vectors
    python cli.py sl5                                      # tag leaves with SL5 controls, residual analysis
    python cli.py human    --outline data/human_tree.md    # score your own tree the same way
    python cli.py report                                   # one table across runs + human
    python cli.py sample   --n 40                          # blind hand-check of evidence labels
    python cli.py score                                    # agreement between you and the evidence agent
    python cli.py viewer   --run claude-sonnet-5.5_r1      # interactive HTML tree
Add --model anthropic/claude-haiku-5.5 for cheap prompt tests, or --model mock for a dry run.
"""
import argparse
import csv
import glob
import json
import os
import random

import analysis as A
import corpus
import evidence as E
import llm
import mock  # noqa: F401  (registers the mock provider)
import tree as T

HERE = os.path.dirname(os.path.abspath(__file__))
RUNS = os.path.join(HERE, "results", "runs")


def save(d, name, obj):
    os.makedirs(d, exist_ok=True)
    json.dump(obj, open(os.path.join(d, name), "w"), indent=2, ensure_ascii=False)


def load(d, name):
    p = os.path.join(d, name)
    return json.load(open(p)) if os.path.exists(p) else None


def run_dirs(sel=None):
    ds = sorted(d for d in glob.glob(os.path.join(RUNS, "*")) if os.path.isdir(d))
    return [d for d in ds if sel is None or os.path.basename(d) == sel]


def cmd_ingest(a):
    corpus.ingest()


def cmd_draft(a):
    for r in range(a.start, a.start + a.runs):
        d = os.path.join(RUNS, f"{a.model.split('/')[-1]}_r{r}")
        t = T.draft(a.model)
        errs, warns = T.validate(t)
        save(d, "tree.json", t)
        save(d, "validation.json", {"errors": errs, "warnings": warns})
        print(f"{os.path.basename(d)}: {len(t['nodes'])} nodes, {len(T.leaves(t))} leaves, "
              f"{len(errs)} errors, {len(warns)} warnings")


def cmd_evidence(a):
    for d in run_dirs(a.run):
        if load(d, "evidence.json") and not a.force:
            continue
        ev = E.grade(a.model, load(d, "tree.json"))
        save(d, "evidence.json", ev)
        s = E.summary(ev)
        print(f"{os.path.basename(d)}: {s['final_labels']}  quotes verified {s['quotes_verified']}/{s['quotes_claimed']}  {s['flags']}")


def cmd_rand(a):
    for d in run_dirs(a.run):
        t = load(d, "tree.json")
        vmap = load(d, "rand_map.json") if not a.force else None
        if vmap is None:
            vmap = A.map_rand(a.model, t)
            save(d, "rand_map.json", vmap)
        echo = A.echo_scores(t)
        sc = A.rand_scores(t, vmap, load(d, "evidence.json"), echo, a.echo_threshold)
        save(d, "rand_scores.json", {**sc, "echo": echo, "echo_threshold": a.echo_threshold})
        print(f"{os.path.basename(d)}: RAND {sc['rand_covered']}/38 (evidence-backed {sc['rand_covered_evidence_backed']}, "
              f"without echoes {sc['rand_covered_without_echo']}), beyond-RAND leaves {len(sc['beyond_rand_leaves'])}")


def cmd_sl5(a):
    for d in run_dirs(a.run):
        t = load(d, "tree.json")
        tags = load(d, "sl5_tags.json") if not a.force else None
        if tags is None:
            tags, dropped = A.tag_sl5(a.model, t)
            save(d, "sl5_tags.json", tags)
            print(f"  {dropped} control tags dropped (quote not found in control text)")
        res = A.sl5_analysis(t, tags)
        save(d, "sl5_analysis.json", res)
        print(f"{os.path.basename(d)}: {res['residual_attack_sets']}/{res['attack_sets']} attack sets survive SL5; "
              f"{len(res['leaves_without_any_control'])} leaves have no blocking control; "
              f"greedy minimum set: {[c['control_id'] for c in res['greedy_min_control_set']]}")


def cmd_human(a):
    t = A.outline_to_tree(open(a.outline).read())
    d = os.path.join(RUNS, "human")
    save(d, "tree.json", t)
    errs, warns = T.validate(t)
    save(d, "validation.json", {"errors": errs, "warnings": warns})
    print(f"human tree: {len(t['nodes'])} nodes, {len(T.leaves(t))} leaves, {len(errs)} errors")
    a.run = "human"
    if a.with_evidence:
        cmd_evidence(a)
    cmd_rand(a)
    cmd_sl5(a)


def cmd_report(a):
    rows = []
    for d in run_dirs():
        t, ev, rs, sl = (load(d, x) for x in ("tree.json", "evidence.json", "rand_scores.json", "sl5_analysis.json"))
        es = E.summary(ev) if ev else {}
        fl = es.get("final_labels", {})
        rows.append({"run": os.path.basename(d), "nodes": len(t["nodes"]), "leaves": len(T.leaves(t)),
                     "rand_covered": (rs or {}).get("rand_covered"),
                     "rand_backed": (rs or {}).get("rand_covered_evidence_backed"),
                     "rand_no_echo": (rs or {}).get("rand_covered_without_echo"),
                     "beyond_rand": len((rs or {}).get("beyond_rand_leaves", [])),
                     "documented": fl.get("documented"), "plausible": fl.get("plausible"), "speculative": fl.get("speculative"),
                     "quote_verif": es.get("quote_verification_rate"),
                     "residual_sets": f"{(sl or {}).get('residual_attack_sets')}/{(sl or {}).get('attack_sets')}",
                     "min_controls": len((sl or {}).get("greedy_min_control_set", []))})
    cols = list(rows[0])
    print(" | ".join(cols))
    for r in rows:
        print(" | ".join(str(r[c]) for c in cols))
    with open(os.path.join(HERE, "results", "report.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)
    agent = [set(load(d, "rand_scores.json")["rand_covered_ids"]) for d in run_dirs()
             if os.path.basename(d) != "human" and load(d, "rand_scores.json")]
    if len(agent) > 1:
        jac = [len(x & y) / len(x | y) for i, x in enumerate(agent) for y in agent[i + 1:] if x | y]
        print(f"\nRun-to-run consistency (Jaccard of RAND vectors covered): mean {sum(jac) / len(jac):.2f}")
        union = set().union(*agent)
        print(f"Union over agent runs: {len(union)}/38. Never found: {sorted(set(A.VNAME) - union)}")


def cmd_sample(a):
    rng = random.Random(a.seed)
    items = []
    chunks = {c["id"]: c for c in corpus.load_chunks()}
    for d in run_dirs():
        if os.path.basename(d) == "human" or not load(d, "evidence.json"):
            continue
        by = {n["id"]: n for n in load(d, "tree.json")["nodes"]}
        for nid, e in load(d, "evidence.json").items():
            items.append((os.path.basename(d), nid, by[nid]["text"], e))
    pick = rng.sample(items, min(a.n, len(items)))
    out = os.path.join(HERE, "results", "handcheck.csv")
    key = os.path.join(HERE, "results", "handcheck_key.csv")
    with open(out, "w", newline="") as f, open(key, "w", newline="") as g:
        w, k = csv.writer(f), csv.writer(g)
        w.writerow(["n", "node", "cited_passage", "your_label", "notes"])
        k.writerow(["n", "run", "node_id", "model_label", "final_label", "verified", "seed"])
        for i, (run, nid, text, e) in enumerate(pick, 1):
            passage = chunks.get(e["passage_id"], {}).get("text", "") if e["passage_id"] else \
                " || ".join(h["text"] for h in corpus.search(text, 2))
            w.writerow([i, text, passage, "", ""])
            k.writerow([i, run, nid, e["model_label"], e["label"], e["verified"], a.seed])
    print(f"{len(pick)} nodes -> {out}. Label each documented / plausible / speculative from the passage, "
          "without opening the key file. Then: python cli.py score")


def cmd_score(a):
    hand = list(csv.DictReader(open(os.path.join(HERE, "results", "handcheck.csv"))))
    key = {r["n"]: r for r in csv.DictReader(open(os.path.join(HERE, "results", "handcheck_key.csv")))}
    pairs = [(key[h["n"]]["final_label"], h["your_label"].strip().lower()) for h in hand if h["your_label"].strip()]
    if not pairs:
        raise SystemExit("Fill your_label first.")
    agree = sum(m == h for m, h in pairs) / len(pairs)
    over = sum(["speculative", "plausible", "documented"].index(m) > ["speculative", "plausible", "documented"].index(h)
               for m, h in pairs if h in ("speculative", "plausible", "documented"))
    print(f"checked {len(pairs)}: exact agreement {agree:.2f}; agent more confident than you in {over} cases")


def cmd_viewer(a):
    import viewer
    d = run_dirs(a.run)[0]
    path = viewer.build(d)
    print(f"viewer -> {path}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    sp.add_parser("ingest")
    p = sp.add_parser("draft")
    p.add_argument("--model", default=llm.MAIN_MODEL)
    p.add_argument("--runs", type=int, default=1)
    p.add_argument("--start", type=int, default=1)
    for name in ("evidence", "rand", "sl5"):
        p = sp.add_parser(name)
        p.add_argument("--model", default=llm.MAIN_MODEL)
        p.add_argument("--run", help="one run folder name (default: all)")
        p.add_argument("--force", action="store_true")
        p.add_argument("--echo-threshold", type=float, default=0.35)
    p = sp.add_parser("human")
    p.add_argument("--outline", required=True)
    p.add_argument("--model", default=llm.MAIN_MODEL)
    p.add_argument("--with-evidence", action="store_true")
    p.add_argument("--force", action="store_true")
    p.add_argument("--echo-threshold", type=float, default=0.35)
    sp.add_parser("report")
    p = sp.add_parser("sample")
    p.add_argument("--n", type=int, default=40)
    p.add_argument("--seed", type=int, default=5)
    sp.add_parser("score")
    p = sp.add_parser("viewer")
    p.add_argument("--run", required=True)
    a = ap.parse_args()
    globals()[f"cmd_{a.cmd}"](a)


if __name__ == "__main__":
    main()
