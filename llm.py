"""One chat call to any of the four providers used here, with the same shape of result from each.

Routing by model identifier:
  claude-*   Anthropic API. Adaptive thinking with a summary of the reasoning returned; `effort` from the model's
             params is sent as output_config.effort.
  gpt-*      OpenAI Responses API. `reasoning_effort` from params; OpenAI returns a summary of its reasoning.
  openrouter/*  OpenRouter chat completions, for a model none of the other three serve. The rest of the identifier
             is OpenRouter's own (openrouter/amazon/ergo-1.0 asks for amazon/ergo-1.0). OpenRouter passes a request
             to one of several hosting companies; `provider` in params names the only one allowed, and the one
             that answered is saved in usage as served_by. `reasoning_effort` is sent as reasoning.effort.
  otherwise  Together AI chat completions. Params are passed through as they are. `stream: true` in params makes
             the call a stream, which some models require.

Every call is one user message with no system prompt. No fallback model is ever used: a fallback would swap the
model under test. Keys are read from .env in this directory (see .env.example).

chat() returns: content (the reply), reasoning (reasoning text or summary, when the provider returns one),
finish_reason, response_model (the identifier the provider reports), request_id, and usage with prompt_tokens and
completion_tokens (reasoning tokens are counted in completion_tokens).
"""
from __future__ import annotations

import re
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parent
_clients: dict = {}
_lock = threading.Lock()


def provider_of(model: str) -> str:
    if model.startswith("claude-"):
        return "anthropic"
    if re.match(r"^gpt-", model):
        return "openai"
    if model.startswith("openrouter/"):
        return "openrouter"
    return "together"


def _client(provider: str):
    with _lock:
        if provider not in _clients:
            from dotenv import load_dotenv

            load_dotenv(ROOT / ".env")
            if provider == "anthropic":
                import anthropic

                _clients[provider] = anthropic.Anthropic(max_retries=6, timeout=900)
            elif provider == "openai":
                import openai

                _clients[provider] = openai.OpenAI(max_retries=6, timeout=900)
            elif provider == "openrouter":
                import os

                import openai

                _clients[provider] = openai.OpenAI(base_url="https://openrouter.ai/api/v1", api_key=os.environ["OPENROUTER_API_KEY"], max_retries=6, timeout=900)
            else:
                import together

                _clients[provider] = together.Together(max_retries=6, timeout=900)
        return _clients[provider]


def cut_off(finish_reason: str) -> bool:
    """True when the provider says the reply stopped because it reached the output limit."""
    return finish_reason in ("length", "max_tokens") or str(finish_reason).startswith("incomplete:max_output_tokens")


def chat(model: str, prompt: str, params: dict, max_tokens: int) -> dict:
    provider = provider_of(model)
    if provider == "anthropic":
        kwargs = dict(model=model, max_tokens=max_tokens, messages=[{"role": "user", "content": prompt}],
                      thinking={"type": "adaptive", "display": "summarized"})
        if params.get("effort"):
            kwargs["output_config"] = {"effort": params["effort"]}
        r = _client("anthropic").messages.create(**kwargs)
        return {
            "content": "".join(b.text for b in r.content if b.type == "text"),
            "reasoning": "\n".join(b.thinking for b in r.content if b.type == "thinking" and b.thinking),
            "finish_reason": r.stop_reason, "response_model": r.model, "request_id": r._request_id,
            "usage": {"prompt_tokens": r.usage.input_tokens, "completion_tokens": r.usage.output_tokens,
                      "anthropic": r.usage.to_dict()},
        }
    if provider == "openai":
        r = _client("openai").responses.create(model=model, input=prompt, max_output_tokens=max_tokens,
                                               reasoning={"effort": params.get("reasoning_effort", "low"), "summary": "auto"})
        summaries = [s.text for o in r.output if o.type == "reasoning" for s in (o.summary or [])]
        u = r.usage
        finish = r.status if r.status != "incomplete" else f"incomplete:{getattr(r.incomplete_details, 'reason', '')}"
        return {
            "content": r.output_text or "",
            "reasoning": "\n".join(summaries),
            "finish_reason": finish, "response_model": r.model, "request_id": r.id,
            "usage": {"prompt_tokens": u.input_tokens, "completion_tokens": u.output_tokens,
                      "reasoning_tokens": getattr(u.output_tokens_details, "reasoning_tokens", None),
                      "openai": u.model_dump()} if u else None,
        }
    if provider == "openrouter":
        extra = {"reasoning": {"effort": params.get("reasoning_effort", "low")}}
        if params.get("provider"):  # this hosting company only: if it cannot answer, the call fails and is retried
            extra["provider"] = {"order": [params["provider"]], "allow_fallbacks": False}
        r = _client("openrouter").chat.completions.create(model=model[len("openrouter/"):], max_tokens=max_tokens,
                                                          messages=[{"role": "user", "content": prompt}], extra_body=extra)
        msg = r.choices[0].message
        fr = r.choices[0].finish_reason
        usage = r.usage.model_dump() if r.usage else {}
        usage["served_by"] = getattr(r, "provider", None)
        return {
            "content": msg.content or "",
            "reasoning": getattr(msg, "reasoning", None) or getattr(msg, "reasoning_content", None) or "",
            "finish_reason": str(getattr(fr, "value", fr)), "response_model": r.model, "request_id": r.id, "usage": usage,
        }
    params = dict(params)
    stream = params.pop("stream", False)
    kwargs = dict(model=model, max_tokens=max_tokens, messages=[{"role": "user", "content": prompt}], **params)
    if stream:
        content, reasoning, finish, usage, rid, rmodel = [], [], None, None, None, model
        for ch in _client("together").chat.completions.create(stream=True, **kwargs):
            rid, rmodel = getattr(ch, "id", rid), getattr(ch, "model", None) or rmodel
            if getattr(ch, "usage", None):
                usage = ch.usage.model_dump()
            if ch.choices:
                dl = ch.choices[0].delta
                if getattr(dl, "content", None):
                    content.append(dl.content)
                rs = getattr(dl, "reasoning", None) or getattr(dl, "reasoning_content", None)
                if rs:
                    reasoning.append(rs)
                if ch.choices[0].finish_reason:
                    fr = ch.choices[0].finish_reason
                    finish = str(getattr(fr, "value", fr))
        return {"content": "".join(content), "reasoning": "".join(reasoning), "finish_reason": finish,
                "response_model": rmodel, "request_id": rid, "usage": usage}
    r = _client("together").chat.completions.create(**kwargs)
    msg = r.choices[0].message
    fr = r.choices[0].finish_reason
    return {
        "content": msg.content or "",
        "reasoning": getattr(msg, "reasoning", None) or getattr(msg, "reasoning_content", None) or "",
        "finish_reason": str(getattr(fr, "value", fr)), "response_model": r.model, "request_id": r.id,
        "usage": r.usage.model_dump() if r.usage else None,
    }
