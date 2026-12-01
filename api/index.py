"""Vercel 진입점. FastAPI 앱을 그대로 내보냅니다.

화면(web/dist)은 Vercel이 정적 파일로 내보내고, /api/* 요청만 이 함수로 옵니다 (vercel.json).
상태는 Supabase Postgres(IEUM_DATABASE_URL), 고객 데이터는 Supabase Storage 비공개 버킷에서 받습니다.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from ieum.api.app import app  # noqa: E402
