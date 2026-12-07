"""LLM access through OpenRouter (OpenAI-compatible API), plus a mock provider for dry runs.

Env: OPENROUTER_API_KEY. Every call asks for a JSON tool call so output is structured.
Usage is appended to results/usage.csv.
"""
import csv
import json
import os
import random
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
USAGE = os.path.join(HERE, "results", "usage.csv")

# Defaults: test prompts on a cheap model, do final runs on Sonnet 5.5. Override with --model.
MAIN_MODEL = "anthropic/claude-sonnet-5.5"
TEST_MODEL = "anthropic/claude-haiku-5.5"

# $ per million tokens (in, out). Check openrouter.ai model pages before reporting cost.
PRICES = {
    "anthropic/claude-sonnet-5.5": (2.0, 10.0),
    "anthropic/claude-haiku-5.5": (0.10, 0.50),
    "anthropic/claude-opus-5.5": (4.0, 20.0),
    # TODO: fill (in, out) $/M-tok from openrouter.ai/openai/gpt-5.1 so GPT calls get a logged cost.
    # "openai/gpt-5.1": (IN, OUT),
}


def _log(model, tag, u):
    os.makedirs(os.path.dirname(USAGE), exist_ok=True)
    new = not os.path.exists(USAGE)
    with open(USAGE, "a", newline="") as f:
        w = csv.writer(f)
        if new:
            w.writerow(["time", "model", "tag", "in", "out", "cached", "usd"])
        p = PRICES.get(model)
        usd = round((u["in"] * p[0] + u["out"] * p[1]) / 1e6, 4) if p else ""
        w.writerow([time.strftime("%H:%M:%S"), model, tag, u["in"], u["out"], u["cached"], usd])


def _openrouter(model, system, user, tool, max_tokens):
    from openai import OpenAI

    client = OpenAI(base_url="https://openrouter.ai/api/v1", api_key=os.environ["OPENROUTER_API_KEY"])
    resp = client.chat.completions.create(
        model=model,
        max_tokens=max_tokens,
        temperature=1.0,
        messages=[
            # cache_control lets Anthropic models cache the long, repeated system block
            {"role": "system", "content": [{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}]},
            # Ask for the tool rather than forcing it: Sonnet 5.5 returns a 400 for a forced (named-function)
            # tool_choice, while "auto" works on both Sonnet 5.5 and Haiku 5.5.
            {"role": "user", "content": f"{user}\n\nReturn your answer only by calling the `{tool['name']}` function."},
        ],
        tools=[{"type": "function", "function": {"name": tool["name"], "description": tool["description"],
                                                  "parameters": tool["schema"]}}],
        tool_choice="auto",
    )
    msg = resp.choices[0].message
    if msg.tool_calls:
        out = json.loads(msg.tool_calls[0].function.arguments)
    else:  # no tool call (or a route that returns JSON as text / thinking blocks): recover the JSON
        txt = msg.content or ""
        if isinstance(txt, list):  # some providers return content as a list of blocks
            txt = " ".join(b.get("text", "") for b in txt if isinstance(b, dict))
        out = json.loads(txt[txt.find("{"): txt.rfind("}") + 1])
    u = resp.usage
    cached = getattr(getattr(u, "prompt_tokens_details", None), "cached_tokens", 0) or 0
    return out, {"in": getattr(u, "prompt_tokens", 0) or 0, "out": getattr(u, "completion_tokens", 0) or 0, "cached": cached}

MOCK = None  # set by mock.py


def _detail(e):
    """The provider's actual error text, not just 'Provider returned error'. OpenRouter nests the real
    reason under error.message / error.metadata.raw; surface it so failures are debuggable."""
    r = getattr(e, "response", None)
    if r is not None:
        try:
            err = r.json().get("error", {})
            meta = err.get("metadata") or {}
            raw = meta.get("raw") or meta.get("provider_name") or ""
            return (f"{err.get('message', '')} | {raw}".strip(" |")) or r.text[:600]
        except Exception:
            try:
                return r.text[:600]
            except Exception:
                pass
    return str(getattr(e, "body", None) or e)[:600]


def call(model, system, user, tool, tag="", max_tokens=16000, tries=4):
    for i in range(tries):
        try:
            if model.startswith("mock"):
                out, u = MOCK(model, system, user, tool)
            else:
                out, u = _openrouter(model, system, user, tool, max_tokens)
            _log(model, tag or tool["name"], u)
            return out
        except Exception as e:
            detail = _detail(e)
            if i == tries - 1:
                print(f"  FAILED ({model}) after {tries} tries: {detail}", file=sys.stderr)
                raise
            wait = 2 ** i + random.random()
            print(f"  retry {i + 1}: {detail[:200]} (sleep {wait:.0f}s)", file=sys.stderr)
            time.sleep(wait)
