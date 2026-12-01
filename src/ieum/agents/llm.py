"""LLM 클라이언트. Anthropic, OpenAI, Gemini를 같은 인터페이스로 쓴다 (표준 라이브러리 urllib만 사용).

모든 클라이언트의 create()는 Anthropic Messages 형식의 응답을 돌려준다:
    {"stop_reason": "tool_use" | "end_turn", "content": [text | tool_use 블록 ...]}
그래서 에이전트 실행기(runtime.py)는 제공자를 몰라도 된다.

OpenAI와 Gemini는 모델이 돌려준 원본 응답 조각(OpenAI reasoning 항목, Gemini thought signature)을
다음 요청에 그대로 다시 보내야 도구 호출이 이어진다. 그래서 응답에 provider_raw 블록으로 원본을 붙여 두고,
다음 요청을 만들 때 그 원본을 그대로 넣는다.

제공자 선택: LLM_PROVIDER (anthropic | openai | gemini). 비우면 키가 있는 순서(Anthropic, OpenAI, Gemini)로 고른다.
AGENT_MODE=rule이면 키가 있어도 쓰지 않는다.

주의: 실제 API 호출은 네트워크가 막힌 개발 환경에서 검증하지 못했다. 요청과 응답 변환은
tests/unit/test_agents.py에서 각 API 문서의 형식대로 만든 가짜 응답으로 검증한다.
"""
import json
import os
import urllib.error
import urllib.request

DEFAULT_MODELS = {
    "anthropic": "claude-sonnet-5-5",
    "openai": "gpt-6.2-sol",           # 2026-11 OpenAI 안내: 일상 코딩과 에이전트 작업용
    "gemini": "gemini-3.8-flash",      # 2026-09 GA, 에이전트 작업용 Flash
}
KEY_ENV = {
    "anthropic": ["ANTHROPIC_API_KEY"],
    "openai": ["OPENAI_API_KEY"],
    "gemini": ["GEMINI_API_KEY", "GOOGLE_API_KEY"],
}


class LLMError(Exception):
    pass


def _post(url, payload, headers, timeout):
    req = urllib.request.Request(url, data=json.dumps(payload).encode(), headers={"content-type": "application/json", **headers})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace")[:500]
        raise LLMError(f"HTTP {e.code}: {body}") from e
    except (urllib.error.URLError, TimeoutError) as e:
        raise LLMError(str(e)) from e


def _store_disabled(env_name):
    """참가자 정보가 제공자 쪽에 저장되지 않게 기본으로 store=false를 보낸다. 'omit'이면 필드를 보내지 않는다."""
    return os.environ.get(env_name, "false").lower()


class BaseClient:
    provider = "base"

    def __init__(self, api_key, model=None, timeout=60):
        self.api_key = api_key
        self.model = model or os.environ.get("AGENT_MODEL") or os.environ.get(f"{self.provider.upper()}_MODEL") \
            or DEFAULT_MODELS[self.provider]
        self.timeout = timeout

    def _post(self, url, payload, headers):
        return _post(url, payload, headers, self.timeout)


# ---------------- Anthropic ----------------
class AnthropicClient(BaseClient):
    provider = "anthropic"
    url = "https://api.anthropic.com/v1/messages"

    def create(self, system, messages, tools, max_tokens=1500):
        payload = {"model": self.model, "max_tokens": max_tokens, "system": system, "messages": messages}
        if tools:
            payload["tools"] = tools
        return self._post(self.url, payload, {"x-api-key": self.api_key, "anthropic-version": "2023-06-01"})


# ---------------- OpenAI (Responses API) ----------------
class OpenAIClient(BaseClient):
    """OpenAI는 GPT-6.2 계열에서 도구 호출에 Responses API를 쓰도록 안내한다 (2026-11 changelog)."""
    provider = "openai"
    url = "https://api.openai.com/v1/responses"

    @staticmethod
    def to_input(messages):
        items = []
        for m in messages:
            content = m["content"]
            if m["role"] == "user" and isinstance(content, str):
                items.append({"role": "user", "content": content})
            elif m["role"] == "assistant":
                raw = next((b for b in content if b.get("type") == "provider_raw"), None)
                if raw:
                    items.extend(raw["items"])            # reasoning 항목까지 그대로
                else:
                    text = "".join(b.get("text", "") for b in content if b.get("type") == "text")
                    items.append({"role": "assistant", "content": text})
            else:
                for b in content:
                    if b.get("type") == "tool_result":
                        items.append({"type": "function_call_output", "call_id": b["tool_use_id"], "output": b["content"]})
        return items

    @staticmethod
    def from_response(resp):
        blocks = []
        for item in resp.get("output", []):
            if item.get("type") == "message":
                for part in item.get("content", []):
                    if part.get("type") in ("output_text", "text"):
                        blocks.append({"type": "text", "text": part.get("text", "")})
            elif item.get("type") == "function_call":
                args = item.get("arguments") or "{}"
                blocks.append({"type": "tool_use", "id": item["call_id"], "name": item["name"],
                               "input": json.loads(args) if isinstance(args, str) else args})
        has_call = any(b["type"] == "tool_use" for b in blocks)
        blocks.append({"type": "provider_raw", "provider": "openai", "items": resp.get("output", [])})
        return {"stop_reason": "tool_use" if has_call else "end_turn", "content": blocks}

    def create(self, system, messages, tools, max_tokens=1500):
        payload = {"model": self.model, "instructions": system, "input": self.to_input(messages),
                   "max_output_tokens": max_tokens}
        if tools:
            payload["tools"] = [{"type": "function", "name": t["name"], "description": t["description"],
                                 "parameters": t["input_schema"]} for t in tools]
        if _store_disabled("OPENAI_STORE") == "false":
            payload["store"] = False
            payload["include"] = ["reasoning.encrypted_content"]   # store=false일 때 reasoning을 이어 보내기 위함
        return self.from_response(self._post(self.url, payload, {"Authorization": f"Bearer {self.api_key}"}))


# ---------------- Gemini (generateContent) ----------------
class GeminiClient(BaseClient):
    provider = "gemini"
    base = "https://generativelanguage.googleapis.com/v1beta/models"

    @staticmethod
    def _schema(schema):
        # 인자가 없는 도구는 parameters를 생략한다
        return schema if schema.get("properties") else None

    @staticmethod
    def to_contents(messages):
        contents, names = [], {}
        for m in messages:
            content = m["content"]
            if m["role"] == "user" and isinstance(content, str):
                contents.append({"role": "user", "parts": [{"text": content}]})
            elif m["role"] == "assistant":
                for b in content:
                    if b.get("type") == "tool_use":
                        names[b["id"]] = b["name"]
                raw = next((b for b in content if b.get("type") == "provider_raw"), None)
                if raw:
                    contents.append(raw["content"])           # thoughtSignature 포함 원본 그대로
                else:
                    contents.append({"role": "model", "parts": [{"text": "".join(b.get("text", "") for b in content
                                                                              if b.get("type") == "text")}]})
            else:
                parts = []
                for b in content:
                    if b.get("type") != "tool_result":
                        continue
                    try:
                        result = json.loads(b["content"])
                    except (TypeError, ValueError):
                        result = b["content"]
                    fr = {"name": names.get(b["tool_use_id"], ""), "response": {"result": result}}
                    if not b["tool_use_id"].startswith("gemini-call-"):
                        fr["id"] = b["tool_use_id"]
                    parts.append({"functionResponse": fr})
                contents.append({"role": "user", "parts": parts})
        return contents

    @staticmethod
    def from_response(resp):
        cands = resp.get("candidates") or []
        if not cands:
            raise LLMError(f"Gemini 응답에 후보가 없습니다: {json.dumps(resp, ensure_ascii=False)[:300]}")
        content = cands[0].get("content", {"role": "model", "parts": []})
        blocks = []
        for i, part in enumerate(content.get("parts", [])):
            if "functionCall" in part:
                fc = part["functionCall"]
                blocks.append({"type": "tool_use", "id": fc.get("id") or f"gemini-call-{i}", "name": fc["name"],
                               "input": fc.get("args", {})})
            elif "text" in part and not part.get("thought"):
                blocks.append({"type": "text", "text": part["text"]})
        has_call = any(b["type"] == "tool_use" for b in blocks)
        blocks.append({"type": "provider_raw", "provider": "gemini", "content": content})
        return {"stop_reason": "tool_use" if has_call else "end_turn", "content": blocks}

    def create(self, system, messages, tools, max_tokens=1500):
        payload = {"systemInstruction": {"parts": [{"text": system}]}, "contents": self.to_contents(messages),
                   "generationConfig": {"maxOutputTokens": max_tokens}}
        if tools:
            decls = []
            for t in tools:
                d = {"name": t["name"], "description": t["description"]}
                params = self._schema(t["input_schema"])
                if params:
                    d["parameters"] = params
                decls.append(d)
            payload["tools"] = [{"functionDeclarations": decls}]
        if _store_disabled("GEMINI_STORE") == "false":
            payload["store"] = False
        url = f"{self.base}/{self.model}:generateContent"
        return self.from_response(self._post(url, payload, {"x-goog-api-key": self.api_key}))


CLIENTS = {"anthropic": AnthropicClient, "openai": OpenAIClient, "gemini": GeminiClient}


def _key(provider):
    return next((os.environ[k] for k in KEY_ENV[provider] if os.environ.get(k)), None)


def get_client():
    """설정에 맞는 클라이언트. 쓸 수 있는 키가 없으면 None (규칙 모드)."""
    if os.environ.get("AGENT_MODE") == "rule":
        return None
    provider = (os.environ.get("LLM_PROVIDER") or "").strip().lower()
    if provider:
        if provider not in CLIENTS:
            return None          # 잘못된 값이면 규칙 모드. 운영 화면(describe)에 오류로 표시된다
        key = _key(provider)
        return CLIENTS[provider](key) if key else None
    for name in ("anthropic", "openai", "gemini"):
        key = _key(name)
        if key:
            return CLIENTS[name](key)
    return None


def describe():
    """운영 화면과 healthz에 보여줄 현재 모드."""
    provider = (os.environ.get("LLM_PROVIDER") or "").strip().lower()
    if provider and provider not in CLIENTS:
        return {"mode": "rule", "detail": f"LLM_PROVIDER 값 오류({provider}). anthropic, openai, gemini 중 하나. 규칙 모드로 동작 중"}
    if provider and os.environ.get("AGENT_MODE") != "rule" and not _key(provider):
        return {"mode": "rule", "detail": f"LLM_PROVIDER={provider}인데 키가 없음 ({' 또는 '.join(KEY_ENV[provider])}). 규칙 모드로 동작 중"}
    c = get_client()
    if c is None:
        return {"mode": "rule", "detail": "규칙 기반 (사용할 LLM 키 없음 또는 AGENT_MODE=rule)"}
    return {"mode": "llm", "provider": c.provider, "model": c.model, "detail": f"LLM ({c.provider} / {c.model})"}
