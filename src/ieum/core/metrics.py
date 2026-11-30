"""행사별 성과 집계와 개선 전후 비교."""

import pandas as pd

from ieum.storage import store
from ieum.core.pipeline import thanks_date
from ieum.core.records import Registry


def event_funnel(registry: Registry, conn=None) -> pd.DataFrame:
    survey_all = pd.concat([
        pd.DataFrame([{"event_id": s.event_id, "wants_contact": s.wants_contact}
                      for p in registry.people.values() for s in p.surveys]),
        registry.unidentified_survey[["event_id", "wants_contact"]],
    ])
    handoffs = pd.DataFrame(store.handoffs(conn)) if conn else pd.DataFrame(columns=["event_id"])
    rows = []
    for e in registry.events.itertuples():
        people = registry.participants(e.event_id)
        contacts = [c for p in people for c in p.contacts if c.event_id == e.event_id]
        ev_survey = survey_all[survey_all["event_id"] == e.event_id]
        rows.append({
            "행사": e.event_id, "행사명": e.event_name, "개최일": e.event_date,
            "신청": e.applied, "참석": e.attended,
            "설문 응답": len(ev_survey), "연락 희망": int(ev_survey["wants_contact"].sum()),
            "후속 연락(기존)": len(contacts),
            "영업 전달(기존)": sum(c.result == "영업팀에 전달" for c in contacts),
            "영업 전달(개선)": int((handoffs["event_id"] == e.event_id).sum()) if len(handoffs) else 0,
        })
    return pd.DataFrame(rows)


def before_after(registry: Registry, conn) -> pd.DataFrame:
    sent = pd.DataFrame(store.drafts(conn, status="sent"))
    rows = []
    for e in registry.events.itertuples():
        before = (e.thanks_sent_on - e.event_date).days if e.thanks_sent_on else None
        ev = sent[sent["event_id"] == e.event_id] if len(sent) else sent
        thanks = ev[ev["kind"].isin(["thanks", "thanks_ops_only"])] if len(ev) else ev
        attendees = sum(1 for p in registry.participants(e.event_id) if p.attendance_for(e.event_id).attended)
        personalized = thanks[thanks["tags"].map(len) > 0] if len(thanks) else thanks
        count = lambda kind: int((ev["kind"] == kind).sum()) if len(ev) else 0
        rows.append({
            "행사": e.event_id,
            "감사 메일(기존)": f"D+{before}" if before is not None else "미발송",
            "감사 메일(개선)": f"D+{(thanks_date(registry, e.event_id) - e.event_date).days}",
            "참석자": attendees,
            "감사 메일 발송": len(thanks),
            "그중 맞춤 요소 포함": len(personalized),
            "불참자 자료 전달": count("absent_materials"),
            "D+14 글 전달": count("content_followup"),
            "전달된 글(건)": int(ev["article_no"].notna().sum()) if len(ev) else 0,
        })
    return pd.DataFrame(rows)
