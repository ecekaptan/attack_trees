"""Fixed evidence corpus: ingest the documents in sources/ and retrieve passages for a node.

Put PDFs, .html, .txt or .md files in sources/ and list them in data/sources.json (title + url per file),
then:  python cli.py ingest
Writes results/chunks.jsonl (one passage per line) used by the evidence agent and the quote checker.
"""
import json
import os
import re
import subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "sources")
CHUNKS = os.path.join(HERE, "results", "chunks.jsonl")
META = os.path.join(HERE, "data", "sources.json")


def norm(s):
    """Normalisation shared by chunking and quote checking: unify quotes/dashes, de-hyphenate line breaks,
    collapse whitespace, lowercase."""
    s = s.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
    s = s.replace("–", "-").replace("—", "-").replace("­", "")
    s = re.sub(r"(\w)-\s*\n\s*(\w)", r"\1\2", s)
    return re.sub(r"\s+", " ", s).strip().lower()


def read_file(path, layout=False):
    """Extract text. For PDFs, default to pdftotext's reading-order output (no -layout): on multi-column
    documents -layout interleaves the columns on each physical line, which breaks verbatim quote matching.
    Set layout=True (per-source in sources.json) only when physical layout matters, e.g. table-heavy pages."""
    ext = os.path.splitext(path)[1].lower()
    if ext == ".pdf":
        try:
            cmd = ["pdftotext"] + (["-layout"] if layout else []) + [path, "-"]
            return subprocess.run(cmd, capture_output=True, text=True, check=True).stdout
        except Exception:
            import pdfplumber
            with pdfplumber.open(path) as pdf:
                return "\n".join(p.extract_text() or "" for p in pdf.pages)
    if ext in (".html", ".htm"):
        from bs4 import BeautifulSoup
        soup = BeautifulSoup(open(path, encoding="utf-8", errors="ignore").read(), "html.parser")
        for t in soup(["script", "style", "nav", "footer", "header"]):
            t.decompose()
        return soup.get_text("\n")
    return open(path, encoding="utf-8", errors="ignore").read()


def chunk(text, words=140, overlap=40):
    toks = re.sub(r"\s+", " ", text).split(" ")
    step = words - overlap
    return [" ".join(toks[i:i + words]) for i in range(0, max(1, len(toks) - overlap), step) if toks[i:i + words]]


def ingest():
    meta = json.load(open(META))["sources"] if os.path.exists(META) else []
    by_file = {m["file"]: m for m in meta}
    os.makedirs(os.path.dirname(CHUNKS), exist_ok=True)
    n = 0
    with open(CHUNKS, "w") as out:
        for f in sorted(os.listdir(SRC)):
            if f.startswith("."):
                continue
            m = by_file.get(f, {})
            if not m:
                print(f"  note: {f} is not listed in data/sources.json (no title/url for citations)")
            text = read_file(os.path.join(SRC, f), layout=m.get("layout", False))
            sid = m.get("id") or os.path.splitext(f)[0][:24]
            for i, c in enumerate(chunk(text)):
                out.write(json.dumps({"id": f"{sid}#{i}", "source": sid, "title": m.get("title", f),
                                      "url": m.get("url", ""), "text": c}) + "\n")
                n += 1
            print(f"  {f}: {len(text.split())} words")
    print(f"{n} passages -> {CHUNKS}")


_index = None


def load_chunks():
    return [json.loads(l) for l in open(CHUNKS)]


def search(query, k=4):
    """TF-IDF retrieval over the fixed corpus."""
    global _index
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.metrics.pairwise import linear_kernel
    if _index is None:
        ch = load_chunks()
        vec = TfidfVectorizer(stop_words="english", ngram_range=(1, 2), sublinear_tf=True, min_df=1)
        _index = (ch, vec, vec.fit_transform([c["text"] for c in ch]))
    ch, vec, X = _index
    sims = linear_kernel(vec.transform([query]), X).ravel()
    return [ch[i] for i in sims.argsort()[::-1][:k] if sims[i] > 0]


def quote_ok(quote, chunk_text, min_words=6):
    """A quote counts as verified only if, after normalisation, it appears verbatim in the passage and is
    long enough to carry meaning."""
    q = norm(quote).strip(' ".')
    return len(q.split()) >= min_words and q in norm(chunk_text)
