# Attack trees that argue back

An LLM drafts an AND/OR attack tree for stealing frontier-model weights, starting from only the names of RAND's nine attack-vector categories. A second agent grades every node against a **fixed set of public sources** as *documented*, *plausible* or *speculative*, without deleting anything. Every quote it relies on is **checked by a script** against the source passage, and any label whose quote fails is downgraded. Each leaf is then tagged with the **SL5 Standard controls** that would block it, also with quotes checked by script. That shows which attack paths survive SL5, which controls hold the most paths shut, and the smallest set of controls that blocks everything blockable. The tree is scored against RAND's full list of 38 vectors and against a tree you build yourself. Everything ends in an interactive page.

Apart Research × SL5 Threat Modelling Hackathon, Track 2 (Dec 2026).

**Results from the latest run are summarised in [`REPORT.md`](REPORT.md).**

## Setup
    pip install openai scikit-learn beautifulsoup4 pdfplumber playwright   # playwright only for screenshots
    export OPENROUTER_API_KEY=sk-or-...

Models are set in `llm.py`: Sonnet 5.5 by default; use `--model anthropic/claude-haiku-5.5` for cheap tests and `--model mock` for a dry run with no API key. Every call is logged with its cost to `results/usage.csv`.

## 1. Build the evidence corpus
The source documents are copyrighted by their respective owners and are **not** committed to this repo (`sources/` is git-ignored). Each source's real URL is in `data/sources.json`, so anyone can rebuild the corpus: download the sources into `sources/` under the file names listed there, add 3–8 more public documents with their real URLs (joint government advisories, vendor security reports, court records, reputable journalism on insider theft or hardware supply-chain compromise), then:

    python cli.py ingest

## 2. Build your own tree first (the human baseline)
Before you look at any agent output, write your tree in `data/human_tree.md` in a fixed time box, starting from the same nine category names. Note the time you took.

## 3. Run the pipeline
    python cli.py draft --runs 3        # three independent agent trees
    python cli.py evidence              # grade every node, check every quote
    python cli.py rand                  # map leaves to RAND's 38 vectors + memorisation check
    python cli.py sl5                   # SL5 control tags, surviving paths, control ranking
    python cli.py human --outline data/human_tree.md --with-evidence
    python cli.py report                # one table: all runs + human
    python cli.py viewer --run claude-sonnet-5.5_r1

## 4. Hand-check (blind)
    python cli.py sample --n 40         # fill your_label in results/handcheck.csv without opening the key
    python cli.py score

Also spot-check ~20 RAND mappings (`rand_map.json`) and ~20 SL5 tags (`sl5_tags.json`), and report the error rates.

## What each number means
| Measure | Where | Meaning |
| --- | --- | --- |
| RAND vectors rediscovered | `rand_scores.json` | Coverage of the 38 vectors, from 9 category names only |
| …evidence-backed | same | Counting only leaves graded documented or plausible |
| …without echoes | same | Excluding leaves whose wording closely echoes RAND (TF-IDF ≥ 0.35), a memorisation check |
| Leaves beyond RAND | same | Leaves that match no RAND vector. Read them: some are noise, some are the interesting finding |
| Quote verification rate | `evidence.json` | Share of the agent's quotes found verbatim in the cited passage |
| Hand-check agreement | `cli.py score` | How often your blind label matches the final label; how often the agent is overconfident |
| Surviving attack paths | `sl5_analysis.json` | Minimal leaf sets reaching the root that no SL5 control blocks |
| Control importance | same | Paths that open if only that control is removed |
| Greedy minimum control set | same | A small set of controls that blocks every blockable path (greedy, not guaranteed minimal) |
| Run-to-run consistency | `cli.py report` | Jaccard overlap of RAND vectors covered across runs |

## Suggested report structure (8 pages)
1. Problem: can an LLM build a threat model you can trust, and what does it say about SL5?
2. Method: the draft agent, evidence agent with quote checks, RAND scoring, SL5 layer, human baseline.
3. Results: coverage vs. the human tree; evidence quality and agreement; leaves beyond RAND; surviving paths and control ranking.
4. Discussion: what the tree finds that RAND lists; what SL5 leaves open (separate real gaps from things the Standard leaves to baseline controls or keeps out of scope).
5. Limitations: one model family; a small fixed corpus (absence of evidence ≠ speculative in reality); one human baseline, built by the author before seeing agent output; LLM-made RAND and SL5 mappings, spot-checked.
6. Dual-use appendix: the tree stays at the level of detail RAND publishes; prompts forbid operational detail; nothing here adds attacker capability beyond public policy literature.

## Files
`cli.py` commands · `tree.py` draft agent and AND/OR logic · `evidence.py` evidence agent and quote checks · `analysis.py` RAND scoring, SL5 layer, outline import · `corpus.py` ingestion and retrieval · `viewer.py` interactive page · `mock.py` dry-run model · `llm.py` OpenRouter client.
