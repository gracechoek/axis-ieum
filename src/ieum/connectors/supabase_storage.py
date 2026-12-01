"""고객 데이터를 Supabase Storage 비공개 버킷에서 받습니다 (ADR D35).

고객 데이터는 업체 제공 자료라 공개 저장소에 두지 않습니다. 서버리스 배포(Vercel)에는 볼륨이 없으므로,
서버가 처음 뜰 때 비공개 버킷에서 data 폴더로 받아 둡니다. 로컬에 파일이 이미 있으면 아무것도 하지 않습니다.

필요한 환경 변수 (서버에만 두고 화면 코드에는 절대 넣지 않음):
  SUPABASE_URL                 https://<프로젝트>.supabase.co
  SUPABASE_SERVICE_ROLE_KEY    서비스 키. 버킷이 비공개라 이 키로만 읽힙니다
  IEUM_DATA_BUCKET             버킷 이름 (예: ieum-customer)

올리기: python -m ieum upload-data   (로컬 data/customer의 파일 14개를 버킷에 올림)
표준 라이브러리 urllib만 씁니다.
"""

import json
import os
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

MARKER = "00_행사목록_2026년3분기.xlsx"


class StorageError(RuntimeError):
    pass


def configured() -> bool:
    return all(os.environ.get(k) for k in ("SUPABASE_URL", "SUPABASE_SERVICE_ROLE_KEY", "IEUM_DATA_BUCKET"))


def _request(method: str, path: str, body: bytes | None = None, headers: dict | None = None, timeout: int = 60) -> bytes:
    base = os.environ["SUPABASE_URL"].rstrip("/")
    key = os.environ["SUPABASE_SERVICE_ROLE_KEY"]
    req = urllib.request.Request(f"{base}/storage/v1/{path}", data=body, method=method,
                                 headers={"Authorization": f"Bearer {key}", "apikey": key, **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.read()
    except urllib.error.HTTPError as e:
        raise StorageError(f"Supabase Storage {method} {path}: HTTP {e.code} {e.read()[:200]!r}") from e
    except urllib.error.URLError as e:
        raise StorageError(f"Supabase Storage에 연결할 수 없습니다: {e.reason}") from e


def _object_path(name: str) -> str:
    return urllib.parse.quote(f"{os.environ['IEUM_DATA_BUCKET']}/{name}")


def list_files() -> list[str]:
    body = json.dumps({"prefix": "", "limit": 100, "sortBy": {"column": "name", "order": "asc"}}).encode()
    out = _request("POST", f"object/list/{urllib.parse.quote(os.environ['IEUM_DATA_BUCKET'])}", body,
                   {"Content-Type": "application/json"})
    return [o["name"] for o in json.loads(out) if o.get("id")]       # 폴더 항목은 id가 없음


def ensure_customer_data(data_dir: Path) -> bool:
    """data_dir에 고객 데이터가 없고 Supabase가 설정되어 있으면 받습니다. 받았으면 True."""
    if (data_dir / MARKER).exists() or not configured():
        return False
    data_dir.mkdir(parents=True, exist_ok=True)
    names = list_files()
    if MARKER not in names:
        raise StorageError(f"버킷 {os.environ['IEUM_DATA_BUCKET']}에 {MARKER}가 없습니다. python -m ieum upload-data로 올리세요.")
    for name in names:
        (data_dir / name).write_bytes(_request("GET", f"object/{_object_path(name)}"))
    return True


def upload(data_dir: Path) -> list[str]:
    """로컬 고객 데이터를 비공개 버킷에 올립니다. 같은 이름은 덮어씁니다."""
    if not configured():
        raise StorageError("SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY, IEUM_DATA_BUCKET을 .env에 넣으세요.")
    files = sorted(p for p in data_dir.iterdir() if p.suffix in (".xlsx", ".docx"))
    if not files:
        raise StorageError(f"{data_dir}에 올릴 파일이 없습니다.")
    for p in files:
        kind = ("application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" if p.suffix == ".xlsx"
                else "application/vnd.openxmlformats-officedocument.wordprocessingml.document")
        _request("POST", f"object/{_object_path(p.name)}", p.read_bytes(),
                 {"Content-Type": kind, "x-upsert": "true"}, timeout=120)
    return [p.name for p in files]
