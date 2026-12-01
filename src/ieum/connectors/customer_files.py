"""가상데이터 폴더의 원본 파일을 표준 컬럼의 DataFrame으로 읽습니다.

행사마다 명단의 열 이름과 값 표기가 다르므로(참석/O/출석, 동의/Y/예) 여기서 한 형식으로 맞춥니다.
처음 보는 열 이름이나 값이 나오면 조용히 넘어가지 않고 오류를 냅니다.
"""

import re
import unicodedata
from datetime import date, datetime
from functools import lru_cache
from pathlib import Path

import pandas as pd

from ieum.settings import DATA_DIR

ROSTER_COLUMNS = {
    "name": ["이름", "성함", "신청자명"],
    "company": ["회사", "소속", "회사명"],
    "title": ["직함", "직책", "직급/직책"],
    "email": ["이메일", "메일 주소", "E-mail"],
    "question": ["사전 질문", "궁금한 점", "질문사항"],
    "attended": ["참석", "출석여부", "출석"],
    "consent": ["마케팅 수신 동의", "뉴스레터 수신", "수신동의 여부"],
}
YES_ATTENDED, NO_ATTENDED = {"참석", "O", "출석"}, {"불참", "X", "결석"}
YES_CONSENT, NO_CONSENT = {"동의", "Y", "예"}, {"미동의", "N", "아니오"}

_COMPANY_NOISE = re.compile(r"\(주\)|㈜|주식회사|\s")


def company_key(name: str) -> str:
    """'(주)가나다', '가나다㈜', '주식회사 가나다'를 같은 회사로 묶는 키."""
    return _COMPANY_NOISE.sub("", name or "")


def _blank_to_none(value):
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return None
    text = str(value).strip()
    return text or None


def _to_bool(value: str, yes: set, no: set, column: str, source: str) -> bool:
    if value in yes:
        return True
    if value in no:
        return False
    raise ValueError(f"{source}: '{column}' 열에 처음 보는 값 '{value}'")


def _to_date(value) -> date | None:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value).strip())
    except ValueError:
        return None


class CustomerDataMissing(FileNotFoundError):
    """고객 데이터는 업체 제공 자료라 저장소에 없습니다. 팀 공유 채널에서 받아 data/customer/에 둡니다."""


def require_data(data_dir: Path) -> None:
    if not (data_dir / "00_행사목록_2026년3분기.xlsx").exists():
        from ieum.connectors import supabase_storage
        if supabase_storage.ensure_customer_data(data_dir):   # 서버리스 배포: 비공개 버킷에서 받기
            return
        raise CustomerDataMissing(
            f"고객 데이터가 없습니다: {data_dir}\n"
            "업체 제공 자료라 저장소에 포함하지 않습니다. 팀 공유 채널에서 받아 이 폴더에 두거나 "
            "IEUM_DATA_DIR로 위치를 지정하세요 (data/customer/README.md 참고).")


@lru_cache
def _load_events(data_dir: Path) -> pd.DataFrame:
    require_data(data_dir)
    raw = pd.read_excel(data_dir / "00_행사목록_2026년3분기.xlsx", dtype=str)
    return pd.DataFrame({
        "event_id": raw["행사 ID"],
        "event_name": raw["행사명"],
        "event_date": raw["개최일"].map(_to_date),
        "event_type": raw["유형"],
        "applied": raw["신청 인원"].astype(int),
        "attended": raw["참석 인원"].astype(int),
        # '발송하지 못함'처럼 날짜가 아닌 값은 미발송(None)으로 둡니다.
        "thanks_sent_on": raw["감사 메일 발송일"].map(_to_date),
        "survey_count": raw["설문 응답 수"].astype(int),
        "note": raw["비고"].map(_blank_to_none),
    })


def _roster_files(data_dir: Path) -> list[Path]:
    require_data(data_dir)
    # macOS는 한글 파일명을 NFD로 돌려주므로 glob 대신 정규화한 이름으로 고릅니다.
    return sorted(p for p in data_dir.iterdir()
                  if unicodedata.normalize("NFC", p.name).startswith("01_참가자명단_E")
                  and p.suffix == ".xlsx")


def load_roster(path: Path) -> pd.DataFrame:
    event_id = unicodedata.normalize("NFC", path.stem).split("_")[2]
    raw = pd.read_excel(path, dtype=str)
    rename = {}
    for std, candidates in ROSTER_COLUMNS.items():
        found = [c for c in raw.columns if c in candidates]
        if len(found) != 1:
            raise ValueError(f"{path.name}: '{std}'에 해당하는 열을 찾지 못함 (열: {list(raw.columns)})")
        rename[found[0]] = std
    df = raw.rename(columns=rename)[list(ROSTER_COLUMNS)]
    df = df.apply(lambda col: col.map(_blank_to_none))
    df = df.astype(object).where(df.notna(), None)  # pandas가 None을 NaN으로 바꾸지 않도록
    df = df[df["email"].notna()].copy()
    df["attended"] = df["attended"].map(
        lambda v: _to_bool(v, YES_ATTENDED, NO_ATTENDED, "참석", path.name))
    df["consent"] = df["consent"].map(
        lambda v: _to_bool(v, YES_CONSENT, NO_CONSENT, "수신 동의", path.name))
    df["email"] = df["email"].str.lower()
    df["company_key"] = df["company"].map(company_key)
    df.insert(0, "event_id", event_id)
    return df.reset_index(drop=True)


@lru_cache
def _load_rosters(data_dir: Path) -> pd.DataFrame:
    return pd.concat([load_roster(p) for p in _roster_files(data_dir)], ignore_index=True)


@lru_cache
def _load_survey(data_dir: Path) -> pd.DataFrame:
    raw = pd.read_excel(data_dir / "02_만족도설문_문항과응답.xlsx", sheet_name="응답", dtype=str)
    return pd.DataFrame({
        "event_id": raw["행사 ID"],
        "responded_on": raw["응답일"].map(_to_date),
        "satisfaction": raw["Q1 만족도"].astype(int),
        "usefulness": raw["Q2 도움 정도"].astype(int),
        "recommend": raw["Q3 추천 의향"].astype(int),
        "helpful_part": raw["Q4 도움이 된 내용"].map(_blank_to_none),
        "wanted_topic": raw["Q5 듣고 싶은 주제"].map(_blank_to_none),
        "adoption": raw["Q6 도입 검토"].map(_blank_to_none),
        "wants_contact": raw["Q7 연락 희망"].eq("예"),
        "email": raw["Q8 이메일"].map(_blank_to_none).str.lower(),
    })


@lru_cache
def _load_articles(data_dir: Path) -> pd.DataFrame:
    raw = pd.read_excel(data_dir / "03_발행글목록_2026년3분기.xlsx", dtype=str)
    return pd.DataFrame({
        "article_no": raw["번호"].astype(int),
        "published_on": raw["발행일"].map(_to_date),
        "channel": raw["채널"],
        "title": raw["제목"],
        "topic": raw["주제"],
        "audience": raw["대상 독자"],
        "url": raw["링크"],
    })


@lru_cache
def _load_contacts(data_dir: Path) -> pd.DataFrame:
    raw = pd.read_excel(data_dir / "04_후속연락기록_담당자메모.xlsx", dtype=str)
    return pd.DataFrame({
        "event_id": raw["행사 ID"],
        "name": raw["이름"],
        "company": raw["회사"],
        "company_key": raw["회사"].map(company_key),
        "contacted_on": raw["연락일"].map(_to_date),
        "method": raw["방법"],
        "memo": raw["메모"],
        "result": raw["결과"],
    })


def load_events(data_dir: Path = DATA_DIR) -> pd.DataFrame:
    """엑셀 파싱 결과를 캐시하고 사본을 돌려줍니다 (신청·체크인 때마다 통합 기록을 다시 만들기 때문)."""
    return _load_events(Path(data_dir)).copy()

def load_rosters(data_dir: Path = DATA_DIR) -> pd.DataFrame:
    """엑셀 파싱 결과를 캐시하고 사본을 돌려줍니다 (신청·체크인 때마다 통합 기록을 다시 만들기 때문)."""
    return _load_rosters(Path(data_dir)).copy()

def load_survey(data_dir: Path = DATA_DIR) -> pd.DataFrame:
    """엑셀 파싱 결과를 캐시하고 사본을 돌려줍니다 (신청·체크인 때마다 통합 기록을 다시 만들기 때문)."""
    return _load_survey(Path(data_dir)).copy()

def load_articles(data_dir: Path = DATA_DIR) -> pd.DataFrame:
    """엑셀 파싱 결과를 캐시하고 사본을 돌려줍니다 (신청·체크인 때마다 통합 기록을 다시 만들기 때문)."""
    return _load_articles(Path(data_dir)).copy()

def load_contacts(data_dir: Path = DATA_DIR) -> pd.DataFrame:
    """엑셀 파싱 결과를 캐시하고 사본을 돌려줍니다 (신청·체크인 때마다 통합 기록을 다시 만들기 때문)."""
    return _load_contacts(Path(data_dir)).copy()