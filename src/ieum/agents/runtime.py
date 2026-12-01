"""에이전트 실행기.

한 에이전트 = 시스템 프롬프트 + 도구 + 출력 검증 + 규칙 기반 대체 동작.
LLM 키가 있으면 도구 호출 루프를 돌고, 결과가 검증을 통과하지 못하거나 키가 없으면 규칙으로 처리합니다.
LLM은 제안만 하고, 무엇을 할지는 정책과 사람이 정합니다 (ADR D11, D30).
모든 실행은 agent_runs에 남겨 "왜 이렇게 됐는지"를 바로 보여 줄 수 있게 합니다.
"""

import json
import re
import time
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Callable

from ieum.agents.llm import LLMError, get_client
from ieum.storage import store


@dataclass
class Tool:
    name: str
    description: str
    input_schema: dict
    fn: Callable[..., Any]

    def spec(self) -> dict:
        return {"name": self.name, "description": self.description, "input_schema": self.input_schema}


@dataclass
class Result:
    output: Any
    mode: str            # llm | rule
    status: str          # ok | rejected | fallback | error
    run_id: int | None = None
    note: str | None = None
    trace: list = field(default_factory=list)


def extract_json(text: str) -> dict:
    m = re.search(r"\{.*\}", text or "", re.S)
    if not m:
        raise ValueError("JSON 출력이 없습니다")
    return json.loads(m.group())


class Agent:
    name = "agent"
    system = ""
    max_steps = 4

    def tools(self, ctx: dict) -> list[Tool]:
        return []

    def prompt(self, ctx: dict) -> str:
        raise NotImplementedError

    def fallback(self, ctx: dict) -> dict:
        raise NotImplementedError

    def validate(self, ctx: dict, output: dict) -> list[str]:
        """문제 목록. 비어 있으면 통과. LLM 출력에만 적용합니다."""
        return []

    def run(self, ctx: dict, conn=None, subject: str | None = None, client="auto") -> Result:
        client = get_client() if client == "auto" else client
        started = time.time()
        res = Result(self.fallback(ctx), "rule", "ok") if client is None else self._run_llm(ctx, client)
        if conn is not None:
            res.run_id = store.save_agent_run(
                conn, self.name, res.mode, res.status, subject, res.output, res.trace, res.note,
                datetime.fromtimestamp(started).isoformat(timespec="seconds"), int((time.time() - started) * 1000))
        return res

    def _run_llm(self, ctx: dict, client) -> Result:
        tools = {t.name: t for t in self.tools(ctx)}
        messages = [{"role": "user", "content": self.prompt(ctx)}]
        trace: list = []
        try:
            for _ in range(self.max_steps):
                resp = client.create(self.system, messages, [t.spec() for t in tools.values()])
                blocks = resp.get("content", [])
                trace.append({"role": "assistant", "content": [b for b in blocks if b.get("type") != "provider_raw"]})
                calls = [b for b in blocks if b.get("type") == "tool_use"]
                if resp.get("stop_reason") == "tool_use" and calls:
                    results = []
                    for c in calls:
                        tool = tools.get(c["name"])
                        try:
                            value = tool.fn(**c.get("input", {})) if tool else {"error": f"없는 도구: {c['name']}"}
                        except Exception as e:  # 도구 오류는 모델에게 돌려주고 계속합니다
                            value = {"error": str(e)}
                        results.append({"type": "tool_result", "tool_use_id": c["id"],
                                        "content": json.dumps(value, ensure_ascii=False, default=str)})
                    messages += [{"role": "assistant", "content": blocks}, {"role": "user", "content": results}]
                    trace.append({"role": "tool", "content": results})
                    continue
                output = extract_json("".join(b.get("text", "") for b in blocks if b.get("type") == "text"))
                problems = self.validate(ctx, output)
                if problems:
                    return Result(self.fallback(ctx), "llm", "rejected", note="; ".join(problems), trace=trace)
                return Result(output, "llm", "ok", trace=trace)
            return Result(self.fallback(ctx), "llm", "fallback", note="최대 단계 초과", trace=trace)
        except (LLMError, ValueError, KeyError, TypeError) as e:
            return Result(self.fallback(ctx), "llm", "error", note=str(e), trace=trace)
