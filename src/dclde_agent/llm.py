"""Chat client for any OpenAI-compatible server. Default: local Ollama (no paid API)."""
import json
import re
from functools import lru_cache

from openai import OpenAI

from dclde_agent import config

THINK_RE = re.compile(r"<think>.*?</think>", re.S)


@lru_cache(maxsize=1)
def client() -> OpenAI:
    return OpenAI(base_url=config.LLM_BASE_URL, api_key=config.LLM_API_KEY, timeout=900)


def chat(messages: list[dict], *, tools: list[dict] | None = None, json_schema: dict | None = None,
         temperature: float = 0.0, max_tokens: int | None = None):
    """One chat completion. Greedy decoding and a fixed seed so that runs can be repeated."""
    kwargs = {"model": config.LLM_MODEL, "messages": messages, "temperature": temperature, "seed": config.LLM_SEED}
    if config.LLM_REASONING:
        kwargs["reasoning_effort"] = config.LLM_REASONING
    if tools:
        kwargs["tools"] = tools
    if json_schema:
        kwargs["response_format"] = {"type": "json_schema",
                                     "json_schema": {"name": "output", "schema": json_schema, "strict": True}}
    if max_tokens:
        kwargs["max_tokens"] = max_tokens
    return client().chat.completions.create(**kwargs)


def text_of(message) -> str:
    """Message content without any <think> block."""
    return THINK_RE.sub("", message.content or "").strip()


def parse_json(text: str):
    """Parse a JSON answer, tolerating a ```json fence around it."""
    text = text.strip()
    fence = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    return json.loads(fence.group(1) if fence else text)
