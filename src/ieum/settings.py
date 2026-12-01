"""경로와 고객별 설정.

FDE 원칙: 코드는 고객과 무관하게 두고, 고객마다 다른 것은 deployments/<고객>/config 에 둡니다.
모든 경로는 환경 변수로 바꿀 수 있습니다 (.env.example 참고).
"""

import os
from functools import lru_cache
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]


def _load_env(path: Path) -> None:
    """.env를 읽어 환경 변수로 둡니다. 이미 있는 값(배포 환경 변수)이 우선합니다. 표준 라이브러리만 씁니다."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.split(" #")[0].strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


_load_env(ROOT / ".env")
# Vercel 같은 서버리스에서는 /tmp만 쓸 수 있습니다. 상태는 Postgres(IEUM_DATABASE_URL)에 둡니다.
_WRITABLE = Path("/tmp/ieum") if os.environ.get("VERCEL") else None
DEPLOYMENT = os.environ.get("IEUM_DEPLOYMENT", "ieum")                                  # 고객 배포 이름
CONFIG_DIR = Path(os.environ.get("IEUM_CONFIG_DIR", ROOT / "deployments" / DEPLOYMENT / "config"))
DATA_DIR = Path(os.environ.get("IEUM_DATA_DIR", (_WRITABLE or ROOT / "data") / "customer"))            # 고객 원본 데이터 (읽기 전용)
VAR_DIR = Path(os.environ.get("IEUM_VAR_DIR", (_WRITABLE or ROOT) / "var"))                           # 실행 상태 (git 제외)
STATE_DIR = VAR_DIR / "state"                                                          # SQLite
OUTBOX_DIR = VAR_DIR / "outbox"                                                        # 발송 기록 (메일 도구 연동 전)
REPORTS_DIR = Path(os.environ.get("IEUM_REPORTS_DIR", (_WRITABLE or ROOT) / "reports"))               # 생성 산출물 (엑셀 · 샘플 메일 · 뉴스레터)
WEB_DIST = Path(os.environ.get("IEUM_WEB_DIST", ROOT / "web" / "dist"))                # 빌드된 화면


@lru_cache
def rules() -> dict:
    return yaml.safe_load((CONFIG_DIR / "rules.yaml").read_text(encoding="utf-8"))


@lru_cache
def question_map() -> list[dict]:
    return yaml.safe_load((CONFIG_DIR / "question_map.yaml").read_text(encoding="utf-8"))["questions"]
