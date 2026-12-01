# Vercel + Supabase 배포

화면(React)은 Vercel 정적 파일, API(FastAPI)는 Vercel Python 함수, 상태는 Supabase Postgres, 고객 데이터는
Supabase Storage 비공개 버킷에 둡니다. 로컬과 Docker는 지금처럼 SQLite와 `data/customer/`를 씁니다 (ADR D34~D36).

```
브라우저 ──> Vercel  ├─ web/dist (정적)
                     └─ /api/* → api/index.py (FastAPI)
                                   ├─ Supabase Postgres   승인, 체크인, 메모, 리드, 감사 기록
                                   └─ Supabase Storage    고객 데이터 14개 (비공개 버킷, 첫 요청 때 /tmp로 받음)
```

## 1. Supabase 준비 (한 번)

1. 프로젝트를 만듭니다. 지역은 `Northeast Asia (Seoul)`.
2. Storage에서 버킷 `ieum-customer`를 **Private**으로 만듭니다.
3. 값 세 개를 적어 둡니다.
   - Project Settings > API: `Project URL`, `service_role` 키
   - Connect > Transaction pooler: 연결 주소 (포트 6543). 비밀번호를 넣어 완성합니다.
4. 로컬 `.env`에 넣습니다 (`.env`는 git에 올라가지 않음).

```bash
IEUM_DATABASE_URL=postgresql://postgres.<프로젝트>:<비밀번호>@aws-0-ap-northeast-2.pooler.supabase.com:6543/postgres
SUPABASE_URL=https://<프로젝트>.supabase.co
SUPABASE_SERVICE_ROLE_KEY=<service_role 키>
IEUM_DATA_BUCKET=ieum-customer
```

5. 로컬에서 데이터 올리기와 데모 상태 만들기:

```bash
.venv/bin/pip install -e ".[dev,supabase]"
.venv/bin/python -m ieum upload-data      # data/customer 14개 → 비공개 버킷
make demo                                 # 테이블 생성 + 데모 상태를 Supabase에 기록
```

`make demo`가 끝나면 Supabase의 Table Editor에 테이블 10개가 보이고, 모두 RLS가 켜져 있어야 합니다.
마지막 줄 숫자가 SQLite로 돌렸을 때와 같아야 합니다 (승인 대기 46통, 발송 기록 313통, 영업 전달 41건).

## 2. Vercel 배포

1. Vercel에서 `gracechoek/axis-ieum` 저장소를 가져옵니다. Framework Preset은 `Other`. 나머지는 `vercel.json`이 정합니다.
2. Environment Variables에 위 네 값을 넣습니다. LLM을 쓰려면 `ANTHROPIC_API_KEY` 등도 넣습니다.
3. Deploy.
4. **Settings > Deployment Protection > Vercel Authentication을 켭니다.** 화면에 가상 참가자 이름과 이메일이 보이므로 팀원만 보게 합니다.

CLI로 올릴 때는 `.vercelignore`가 `data/customer/`와 `.env`를 빼 줍니다.

```bash
npm i -g vercel
vercel link
vercel env add IEUM_DATABASE_URL production     # 네 값 모두
vercel --prod
```

## 3. 확인

- `https://<배포 주소>/api/meta`가 JSON을 돌려줍니다. 첫 요청은 데이터를 받고 엑셀을 읽어 10초 넘게 걸릴 수 있습니다.
- `/api/agents`의 `llm.mode`가 키를 넣었으면 `llm`, 아니면 `rule`.
- 화면에서 승인을 누르고 새로 고침해도 남아 있으면 Postgres에 저장되는 것입니다.

## 주의

| 항목 | 내용 |
|---|---|
| 첫 요청 지연 | 서버리스는 새로 뜰 때마다 고객 데이터를 받고 엑셀 14개를 다시 읽습니다. 데모 직전에 한 번 열어 데워 둡니다. |
| 연결 | 서버리스는 Transaction pooler(6543)를 씁니다. 코드에서 준비된 문장을 꺼 두었습니다(`prepare_threshold=None`). |
| 키 | `service_role` 키는 RLS를 건너뜁니다. Vercel 환경 변수에만 두고 화면 코드(`web/`)에는 절대 넣지 않습니다. |
| 데모 날짜 | 화면 기준일은 2026-09-30(데모)입니다. 초기화는 로컬에서 `make demo`를 다시 돌리면 됩니다. |
| 검증 범위 | Postgres 문법은 로컬 PostgreSQL 16으로, Storage는 같은 경로를 흉내 낸 서버로 확인했습니다. 실제 Supabase와 Vercel에서는 위 3번으로 확인해야 합니다. |
