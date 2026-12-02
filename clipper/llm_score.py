from __future__ import annotations

import json
import os
import re

import requests

DEFAULT_MODELS = {
    "groq": "openai/gpt-oss-20b",
    "gemini": "gemini-2.5-flash-lite",
    "openrouter": "meta-llama/llama-3.3-70b-instruct:free",
    "cloudflare": "@cf/meta/llama-3.3-70b-instruct-fp8-fast",
    "cloudflare_worker": "",
}


def configured() -> bool:
    provider = (os.environ.get("LLM_PROVIDER") or "").strip().lower()
    if provider == "cloudflare_worker":
        return bool(os.environ.get("LLM_ENDPOINT"))
    key = (os.environ.get("LLM_API_KEY") or "").strip()
    return bool(provider and key and provider in DEFAULT_MODELS)


def chat(messages: list[dict], provider: str | None = None, model: str | None = None) -> str:
    """Minimal multi-provider chat wrapper. No API keys are ever printed."""
    provider = (provider or os.environ.get("LLM_PROVIDER") or "").strip().lower()
    key = (os.environ.get("LLM_API_KEY") or "").strip()
    if not provider or (provider != "cloudflare_worker" and not key):
        raise RuntimeError("LLM_PROVIDER/LLM_API_KEY not set")
    if provider not in DEFAULT_MODELS:
        raise RuntimeError(f"unknown LLM provider: {provider}")
    model = model or os.environ.get("LLM_MODEL") or DEFAULT_MODELS[provider]

    if provider == "cloudflare_worker":
        endpoint = (os.environ.get("LLM_ENDPOINT") or "").strip()
        if not endpoint:
            raise RuntimeError("LLM_ENDPOINT not set")
        headers = {"Content-Type": "application/json"}
        if key:
            headers["X-API-Key"] = key
        response = requests.post(
            endpoint.rstrip("/") + "/chat",
            headers=headers,
            json={"messages": messages, "model": model},
            timeout=60,
        )
        response.raise_for_status()
        return response.json().get("text", "")

    headers = {"Content-Type": "application/json"}

    if provider in ("groq", "openrouter"):
        if provider == "groq":
            url = "https://api.groq.com/openai/v1/chat/completions"
            headers["Authorization"] = f"Bearer {key}"
        else:
            url = "https://openrouter.ai/api/v1/chat/completions"
            headers["Authorization"] = f"Bearer {key}"
            headers["HTTP-Referer"] = "https://localhost/stream-clipper"
        payload = {
            "model": model,
            "messages": messages,
            "temperature": 0.2,
            "max_tokens": 900,
        }
        response = requests.post(url, headers=headers, json=payload, timeout=60)
        response.raise_for_status()
        return response.json()["choices"][0]["message"]["content"]

    if provider == "gemini":
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/{model}"
            f":generateContent?key={key}"
        )
        contents = []
        for message in messages:
            role = "model" if message.get("role") == "assistant" else "user"
            contents.append(
                {"role": role, "parts": [{"text": message.get("content", "")}]}
            )
        response = requests.post(
            url,
            headers=headers,
            json={"contents": contents, "generationConfig": {"temperature": 0.2}},
            timeout=60,
        )
        response.raise_for_status()
        candidates = response.json().get("candidates") or []
        if not candidates:
            return ""
        return "".join(
            part.get("text", "")
            for part in candidates[0].get("content", {}).get("parts", [])
        )

    # Cloudflare Workers AI
    account = (os.environ.get("CF_ACCOUNT_ID") or "").strip()
    if not account:
        raise RuntimeError("CF_ACCOUNT_ID not set")
    url = (
        f"https://api.cloudflare.com/client/v4/accounts/{account}/ai/run/{model}"
    )
    headers["Authorization"] = f"Bearer {key}"
    response = requests.post(
        url,
        headers=headers,
        json={"messages": messages, "max_tokens": 900, "temperature": 0.2},
        timeout=60,
    )
    response.raise_for_status()
    return response.json().get("result", {}).get("response", "")


def _parse_scores(text: str) -> dict[int, float]:
    cleaned = re.sub(r"^```(?:json)?|```$", "", (text or "").strip(), flags=re.M)
    match = re.search(r"\[[\s\S]*?\]|\{[\s\S]*?\}", cleaned)
    if not match:
        return {}
    try:
        data = json.loads(match.group(0))
    except ValueError:
        return {}
    if isinstance(data, dict):
        data = data.get("scores") or data.get("items") or []
    result: dict[int, float] = {}
    for item in data if isinstance(data, list) else []:
        if not isinstance(item, dict):
            continue
        try:
            result[int(item.get("index"))] = float(item.get("score"))
        except (TypeError, ValueError, KeyError):
            continue
    return result


def rerank(
    windows: list[tuple[float, float, float]],
    words: list[tuple[float, float, str]],
    top_n: int = 3,
) -> list[tuple[float, float, float]]:
    """Use an LLM to re-order candidate windows. Falls back to input on error."""
    if not windows or not configured():
        return windows

    candidates = []
    for index, (start, end, value) in enumerate(windows):
        transcript = " ".join(
            text for w_start, _, text in words if start <= w_start < end
        )[:700]
        candidates.append(
            {
                "index": index,
                "start": start,
                "end": end,
                "heuristic": round(value, 2),
                "transcript": transcript,
            }
        )

    prompt = (
        "Ты монтажёр коротких вертикальных клипов. Оцени каждый кандидат от 0 до 10 "
        "по вероятности стать вирусным: смех, реакция, конфликт, резкая фраза, "
        "завершённый сюжет. Верни ТОЛЬКО JSON-массив вида "
        '[{"index":0,"score":8.5},...] без пояснений.\n\n'
        + json.dumps(candidates, ensure_ascii=False)
    )
    try:
        answer = chat(
            [
                {"role": "system", "content": "Отвечай только валидным JSON."},
                {"role": "user", "content": prompt},
            ]
        )
        scores = _parse_scores(answer)
    except Exception:
        return windows

    if not scores:
        return windows

    ranked = sorted(
        enumerate(windows),
        key=lambda pair: scores.get(pair[0], pair[1][2]),
        reverse=True,
    )[:top_n]
    result = [item for _, item in ranked]
    result.sort(key=lambda item: item[0])
    return result
