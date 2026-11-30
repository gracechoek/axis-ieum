"""도메인 온톨로지와 추론.

통합 기록(연락처, 계정, 질문, 관심 주제, 글)을 config/ontology.yaml의 개념과 관계로 해석해서
구매 역할, 업종, 구매 단계, 제안 제품, 구매 위원회 구성, 다음 행동을 추론합니다.
모든 추론은 근거 경로(누가 → 무엇을 → 그래서 무엇)를 함께 돌려줍니다.

이 추론은 설명과 다음 행동에만 씁니다. 리드 점수에는 넣지 않습니다(검증 전).
"""

from collections import Counter, defaultdict
from datetime import date
from functools import lru_cache

import yaml

from ieum.settings import CONFIG_DIR
from ieum.core.records import Person, Registry

REL = {"asked": "질문", "indicates": "구매 단계", "about": "주제", "addressedBy": "해결 제품",
       "interestedIn": "관심", "hasRole": "역할", "worksFor": "소속", "inIndustry": "업종", "caseOf": "사례 업종",
       "lacks": "빠진 역할", "suitedFor": "맞는 행사"}


@lru_cache
def ontology() -> dict:
    return yaml.safe_load((CONFIG_DIR / "ontology.yaml").read_text(encoding="utf-8"))


def _node(label: str, concept: str) -> dict:
    return {"node": label, "type": concept}


def _rel(name: str) -> dict:
    return {"rel": name, "label": REL[name]}


def industry_of(company: str) -> tuple[str | None, str | None]:
    for rule in ontology()["industries"]:
        if any(m in company for m in rule["match"]):
            return rule["industry"], rule["sector"]
    return None, None


def buying_role(audience: str | None) -> str | None:
    entry = ontology()["buying_roles"].get(audience or "")
    return entry["role"] if entry else None


def _questions_by(person: Person, registry: Registry, as_of: date) -> list[tuple[date, str, str]]:
    """기준일까지 신청한 행사에서 남긴 질문: (행사일, 질문 id, 질문 원문)."""
    out = []
    for a in person.attendances:
        when = registry.event(a.event_id)["event_date"]
        if a.question_id and when <= as_of:
            out.append((when, a.question_id, a.question))
    return sorted(out)


def _short(text: str, n: int = 22) -> str:
    return text if len(text) <= n else text[: n - 1] + "…"


def person_insight(person: Person, registry: Registry, as_of: date) -> dict:
    from ieum.core.content import question
    o = ontology()
    order = o["stage_order"]
    industry, sector = industry_of(person.company)
    role = buying_role(person.audience)

    # 구매 단계: 질문 → indicates → 단계. 가장 앞선 단계를 그 사람의 단계로 봅니다.
    asked = _questions_by(person, registry, as_of)
    stage_paths, stages = [], []
    for when, qid, text in asked:
        st = o["question_stages"].get(qid)
        if st:
            stages.append((when, st))
            stage_paths.append([_node(person.name, "Contact"), _rel("asked"), _node(_short(text), "Question"),
                                _rel("indicates"), _node(st, "BuyingStage")])
    stage = max((s for _, s in stages), key=order.index, default=None)
    trend = None
    if len(stages) >= 2 and order.index(stages[-1][1]) > order.index(stages[0][1]):
        trend = f"{stages[0][1]} → {stages[-1][1]}"

    # 제안 제품: 질문 주제(가중 2), 신청 양식 관심 주제(1.5), 설문 관심 주제(1) → 주제 → 제품
    weights, paths = Counter(), defaultdict(list)
    def add(topic: str, w: float, path_head: list[dict]):
        for prod in o["topic_products"].get(topic, []):
            weights[prod] += w
            paths[prod].append(path_head + [_node(topic, "Topic"), _rel("addressedBy"), _node(prod, "Product")])
    for _, qid, text in asked:
        add(question(qid)["topic"], 2, [_node(person.name, "Contact"), _rel("asked"), _node(_short(text), "Question"), _rel("about")])
    for t in person.declared_interests:
        add(t, 1.5, [_node(person.name, "Contact"), _rel("interestedIn")])
    for s in person.surveys:
        if s.wanted_topic and s.responded_on and s.responded_on <= as_of:
            add(s.wanted_topic, 1, [_node(person.name, "Contact"), _rel("interestedIn")])
    products = [{"product": p, "weight": w, "paths": paths[p][:3]} for p, w in weights.most_common()]

    top = f"{products[0]['product']} " if products else ""   # 맞는 제품이 없으면 제품 이름 없이 씁니다
    stage_text = o["next_actions"][stage or "없음"].format(product=top)
    # 명시적 요청(현장 요청 · 약속 · 연락 희망 · 영업 질문)이 있으면 그 요청에서 시작합니다.
    from ieum.core.scoring import model as scoring_model, score
    trig = {v: k for k, v in scoring_model()["triggers"].items()}
    requests = [trig[t] for t in score(person, registry, as_of).triggers if t in trig]
    parts = []
    for key in ("onsite_request", "staff_follow_up", "contact_request", "sales_question"):
        if key in requests:
            sales_q = next((text for _, qid, text in asked if question(qid).get("needs_sales")), "")
            parts.append(o["request_actions"][key].format(question=sales_q))
    if parts:
        action = " ".join(parts[:2]) + ("" if not stage else " " + o["stage_hints"][stage].format(product=top))
    else:
        action = stage_text

    cases = [registry.article(n) for n, sec in o["article_industries"].items()
             if sec == sector and registry.article(n)["published_on"] <= as_of]
    return {
        "buying_role": role, "role_desc": o["buying_roles"].get(person.audience or "", {}).get("desc"),
        "industry": industry, "sector": sector,
        "stage": stage, "stage_trend": trend, "stage_paths": stage_paths,
        "products": products, "next_action": action,
        "case_articles": [{"no": int(a["article_no"]), "title": a["title"], "url": a["url"]} for a in cases],
        "role_path": [_node(person.name, "Contact"), _rel("hasRole"), _node(role, "BuyingRole")] if role else None,
        "industry_path": [_node(person.company, "Account"), _rel("inIndustry"), _node(f"{industry} · {sector}", "Industry")]
                         if industry else None,
    }


def account_insight(company_key: str, registry: Registry, as_of: date) -> dict:
    o = ontology()
    members = [p for p in registry.accounts.get(company_key, [])
               if any(registry.event(a.event_id)["event_date"] <= as_of for a in p.attendances)]
    by_role = defaultdict(list)
    for p in members:
        r = buying_role(p.audience)
        if r:
            by_role[r].append({"email": p.email, "name": p.name, "title": p.title})
    core = o["committee"]["core"]
    missing = [r for r in core if r not in by_role]
    insights = [person_insight(p, registry, as_of) for p in members]
    stage = max((i["stage"] for i in insights if i["stage"]), key=o["stage_order"].index, default=None)
    prods = Counter()
    for i in insights:
        for pr in i["products"]:
            prods[pr["product"]] += pr["weight"]
    company = members[0].company if members else company_key
    industry, sector = industry_of(company)
    return {
        "account": company, "key": company_key, "industry": industry, "sector": sector,
        "roles": {r: by_role[r] for r in by_role}, "missing_core": missing,
        "committee_complete": not missing, "stage": stage,
        "products": [p for p, _ in prods.most_common(2)],
        "action": o["committee_actions"][missing[0]] if missing and members else None,
    }


def invite_recommendations(registry: Registry, as_of: date, event: dict, lead_emails: set[str],
                           registered: set[str]) -> dict:
    """구매 위원회에서 빠진 역할을 그 역할에 맞는 예정 행사로 채우도록, 이미 만난 사람에게 동반 참석을 요청할 대상.

    빠진 역할의 동료 연락처는 우리에게 없으므로(데이터 확인 결과 0건) 직접 초대가 아니라 '동료와 함께 오시도록 요청'입니다.
    한 회사에는 한 명에게만 요청합니다.
    """
    from ieum.core.scoring import _attended_by
    o = ontology()
    rules, order = o["invite"], o["stage_order"]
    roles_for_event = [r for r, types in o["role_event_types"].items() if event["type"] in types]
    items, pool = [], Counter()
    for key, members in registry.accounts.items():
        acc = account_insight(key, registry, as_of)
        if not acc["roles"] or acc["committee_complete"]:
            continue
        for role in acc["missing_core"]:
            candidates = []
            for p in members:
                if not p.consent or not _attended_by(p, registry, as_of) or p.email in registered:
                    continue
                ins = person_insight(p, registry, as_of)
                qualified = p.email in lead_emails
                if not (qualified or ins["stage"] in rules["stages"]):
                    continue
                candidates.append((p, ins, qualified))
            if not candidates:
                continue
            if role not in roles_for_event:
                pool[role] += 1
                continue
            p, ins, qualified = max(candidates, key=lambda c: (c[2], order.index(c[1]["stage"]) if c[1]["stage"] else -1, c[0].email))
            priority = qualified or ins["stage"] in rules["priority_stages"]
            topic = ins["products"][0]["paths"][0][-3]["node"] if ins["products"] else (p.interests[0] if p.interests else None)
            last = max((a for a in p.attendances if a.attended and registry.event(a.event_id)["event_date"] <= as_of),
                       key=lambda a: registry.event(a.event_id)["event_date"])
            items.append({
                "account": acc["account"], "key": key, "missing_role": role, "priority": "우선" if priority else "검토",
                "contact": {"email": p.email, "name": p.name, "title": p.title, "buying_role": ins["buying_role"]},
                "stage": ins["stage"], "qualified": qualified, "topic": topic,
                "last_event": registry.event(last.event_id)["event_name"],
                "paths": [
                    [_node(acc["account"], "Account"), _rel("lacks"), _node(role, "BuyingRole"), _rel("suitedFor"),
                     _node(event["name"], "Event")],
                    *([ins["role_path"]] if ins["role_path"] else []),
                    *ins["stage_paths"][:1],
                ],
            })
    items.sort(key=lambda i: (i["priority"] != "우선", not i["qualified"], i["stage"] != "결정", i["account"]))
    return {
        "event": event, "roles": roles_for_event, "items": items,
        "pool": [{"role": r, "accounts": n, "event_types": o["role_event_types"][r]} for r, n in pool.items()],
    }


def segments(registry: Registry, as_of: date, lead_emails: set[str]) -> dict:
    """업종군별 · 구매 단계별 분포 (참석자 기준)."""
    sec, stage = defaultdict(lambda: {"contacts": 0, "leads": 0}), Counter()
    for p in registry.people.values():
        if not any(a.attended and registry.event(a.event_id)["event_date"] <= as_of for a in p.attendances):
            continue
        s = industry_of(p.company)[1] or "미분류"
        sec[s]["contacts"] += 1
        sec[s]["leads"] += p.email in lead_emails
        stage[person_insight(p, registry, as_of)["stage"] or "판단 근거 없음"] += 1
    order = ontology()["stage_order"] + ["판단 근거 없음"]
    return {
        "sectors": sorted(({"sector": k, **v} for k, v in sec.items()), key=lambda r: -r["contacts"]),
        "stages": [{"stage": s, "contacts": stage[s]} for s in order],
    }


def schema() -> dict:
    """정책 화면에 보여 줄 스키마와 매핑."""
    from ieum.settings import question_map
    o = ontology()
    return {
        "version": o["version"], "reviewed": o["reviewed"],
        "concepts": [{"name": k, **v} for k, v in o["concepts"].items()],
        "relations": o["relations"],
        "buying_roles": [{"audience": k, **v} for k, v in o["buying_roles"].items()],
        "topic_products": [{"topic": k, "products": v} for k, v in o["topic_products"].items()],
        "question_stages": [{"id": q["id"], "question": q["text"], "stage": o["question_stages"].get(q["id"])}
                            for q in question_map()],
        "industries": o["industries"],
    }


# ── 그래프 (화면의 온톨로지 그래프용) ─────────────────────────────────────

CLASS_LABEL = {"Contact": "연락처", "Account": "계정", "Industry": "업종군", "BuyingRole": "구매 역할",
               "BuyingStage": "구매 단계", "Topic": "관심 주제", "Product": "제품", "Event": "행사", "Question": "질문", "Article": "발행 글"}
EDGE_LABEL = REL | {"inStage": "구매 단계(추론)", "attended": "참석"}


def graph(registry: Registry, as_of: date, scores: dict) -> dict:
    """인스턴스 그래프(ABox): 기준일까지 참석한 연락처와 그 계정, 그리고 이들을 해석하는 통제 어휘 노드.

    scores는 {email: LeadScore}. 리드 여부 · 우선순위는 리드 기준(점수 · 명시적 요청)에서 가져오며,
    온톨로지는 관계와 근거만 더합니다. 행사 · 질문은 노드가 아니라 연락처의 속성(트리플)으로만 둡니다.
    """
    from ieum.core.content import question
    o = ontology()
    nodes, edges, seen = {}, [], set()

    def node(nid: str, cls: str, label: str, **props):
        nodes.setdefault(nid, {"id": nid, "cls": cls, "label": label, "props": props})
        return nid

    def edge(s: str, rel: str, t: str):
        if (s, rel, t) not in seen:
            seen.add((s, rel, t))
            edges.append({"s": s, "rel": rel, "t": t})

    for p in o["topic_products"]:
        for prod in o["topic_products"][p]:
            edge(node(f"topic:{p}", "Topic", p), "addressedBy", node(f"product:{prod}", "Product", prod))

    for p in registry.people.values():
        past = [a for a in p.attendances if a.attended and registry.event(a.event_id)["event_date"] <= as_of]
        if not past:
            continue
        ins = person_insight(p, registry, as_of)
        s = scores.get(p.email)
        lead = bool(s and s.qualified)
        sales_q = [text for _, qid, text in _questions_by(p, registry, as_of) if question(qid).get("needs_sales")]
        cid = node(f"contact:{p.email}", "Contact", p.name, email=p.email, title=p.title, company=p.company,
                   audience=p.audience, consent=p.consent, lead=lead, tier=s.tier if lead else None,
                   tier_label=s.tier_label if lead else None, score=s.total if s else 0, stage=ins["stage"],
                   events=[registry.event(a.event_id)["event_name"] for a in past],
                   questions=[text for _, _, text in _questions_by(p, registry, as_of)],
                   sales_question=bool(sales_q), next_action=ins["next_action"])
        acc = node(f"account:{p.company_key}", "Account", p.company)
        edge(cid, "worksFor", acc)
        if ins["buying_role"]:
            edge(cid, "hasRole", node(f"role:{ins['buying_role']}", "BuyingRole", ins["buying_role"]))
        if ins["stage"]:
            edge(cid, "inStage", node(f"stage:{ins['stage']}", "BuyingStage", ins["stage"]))
        topics = {path[-3]["node"] for pr in ins["products"] for path in pr["paths"]}
        topics |= {t for t in p.declared_interests}
        for t in sorted(topics):
            edge(cid, "interestedIn", node(f"topic:{t}", "Topic", t))

    for nid in [n for n in nodes if n.startswith("account:")]:
        key = nid.split(":", 1)[1]
        a = account_insight(key, registry, as_of)
        nodes[nid]["props"] = {"sector": a["sector"], "industry": a["industry"], "stage": a["stage"],
                               "missing_core": a["missing_core"], "action": a["action"],
                               "members": sum(len(v) for v in a["roles"].values())}
        if a["sector"]:
            edge(nid, "inIndustry", node(f"sector:{a['sector']}", "Industry", a["sector"]))
        for role in a["missing_core"]:
            edge(nid, "lacks", node(f"role:{role}", "BuyingRole", role))

    leads = {n["id"] for n in nodes.values() if n["cls"] == "Contact" and n["props"]["lead"]}
    return {
        "nodes": list(nodes.values()), "edges": edges,
        "classes": [{"name": k, "label": CLASS_LABEL.get(k, k), "desc": v["desc"]} for k, v in o["concepts"].items()],
        "relations": [r | {"label": EDGE_LABEL.get(r["name"], r["name"])} for r in o["relations"]]
                     + [{"name": "inStage", "from": "Contact", "to": "BuyingStage", "label": EDGE_LABEL["inStage"],
                         "derived": "asked ∘ indicates (가장 앞선 단계)"}],
        "edge_labels": EDGE_LABEL, "class_labels": CLASS_LABEL,
        "stats": {"leads": len(leads)}, "reviewed": o["reviewed"],
    }
