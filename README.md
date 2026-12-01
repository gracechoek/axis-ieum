# 이음러닝 행사 후속 관리

FF 프로젝트 RFP 문제 04 (오토메이션 트랙). 기업 대상 AI 교육 행사를 여는 회사(가명 '이음러닝')의 기존 신청 시스템에 붙어, 현장 체크인부터 맞춤 후속 연락 · 리드 전달 · 다음 행사 초대까지 정책에 따라 진행합니다. 사람은 승인과 대화만 맡습니다.

![아키텍처](docs/architecture/architecture.png)

## 빠른 시작

```bash
# 0. 고객 데이터(업체 제공, 저장소에 없음)를 팀 공유 채널에서 받아 data/customer/에 넣기
make setup     # 가상환경 · 패키지 설치 · 화면 빌드
make demo      # 데모 상태 (2026년 3분기 행사 6건 + 예정 행사 E07)
make run       # http://localhost:8600
make test      # 단위·통합 테스트 40개
make e2e       # 브라우저로 시연 흐름 점검 (서버 실행 중)
make agents-eval  # AI 에이전트(현장 메모, 사전 질문 분류) 평가. .env에 LLM 키가 없으면 규칙으로
```

`make help`로 전체 명령을 봅니다. Vercel + Supabase 배포: [docs/deploy-vercel-supabase.md](docs/deploy-vercel-supabase.md). 컨테이너: `make docker-build && make docker-up`.

## 디렉토리

FDE 방식으로 **고객 이해 · 재사용 코어 · 고객별 설정 · 고객 시스템 커넥터 · 배포/운영**을 나눴습니다.

```
engagement/                 고객 이해 (왜 이렇게 만들었는지)
  rfp/                        RFP 요약 (원문은 프로그램 자료라 공개하지 않음)
  discovery/                  고객 통화 요약과 설계 영향
  data-audit.md               제공 데이터 진단
  requirements-traceability.md 요구사항 → 구현 → 테스트 추적표
data/customer/              고객 데이터 — 팀 채널에서 받아 넣기
deployments/ieum/config/    고객별 설정 — 답변 · 우선순위 · 정책 · 온톨로지 · 예정 행사
src/ieum/
  core/                       재사용 도메인 로직
    records · content · drafts · style       통합 기록 · 개인화 · 글쓰기 검사
    scoring · ontology · sales               판단: 우선순위 P1~P5 · 근거 경로 · 리드 카드
    policy · pipeline                        승인 정책 · 여정 실행 · 발송 간격 · 리드 재평가
    analytics · metrics · newsletter         목표 대비 지표 · 효과 리포트 · 뉴스레터
  agents/                     AI 에이전트 (자유 서술만 맡음, 키가 없으면 규칙으로 동작)
    note_triage, question_triage            현장 메모 속 요청, 새 사전 질문 분류
    llm, runtime, evaluate                 Anthropic, OpenAI, Gemini, 실행 기록, 보류 세트 평가
  connectors/                 고객 시스템 연결
    customer_files.py                        명단 · 설문 · 글 · 연락 기록 (엑셀)
    registration_admin.py                    기존 신청 어드민 트리거 → 입장 코드 · QR
  storage/store.py            상태 저장 (SQLite)
  api/app.py                  HTTP API + 빌드된 화면
  settings.py · cli.py        경로(환경 변수로 변경 가능) · 명령줄
web/                        화면 (React 18 · TypeScript · Vite · Tailwind)
deploy/                     Dockerfile · docker-compose
scripts/                    아키텍처 그림 렌더링
tests/unit/ · tests/e2e/    도메인·API 테스트 · 브라우저 시연 흐름
docs/
  architecture/               설계서 · 아키텍처 그림(원본 HTML · PNG)
  operations/runbook.md       운영 런북 · 운영 전환 체크리스트
  decisions.md                설계 결정 기록 (ADR)
reports/                    생성 산출물 (make reports, git 제외)
var/                        실행 상태 · 발송 기록 (git 제외)
```

## 화면


| 영역   | 화면                                             | 내용                                                           |
| ---- | ---------------------------------------------- | ------------------------------------------------------------ |
| 운영   | 개요                                             | 목표 대비 지표, 행사별 진행, 확인이 필요한 항목, 생애주기, 데이터 상태                   |
|      | 행사 여정                                          | 표준 후속 여정, 행사별 단계와 종료 처리                                      |
|      | 현장 운영                                          | 신청 시스템 연동 상태, 입장 · 현장 메모, 초대 추천                              |
|      | 검토함                                            | 정책 평가(자동 · 검토 · 수정 필요), 받는 사람이 볼 메일, 이렇게 쓴 이유, 단축키 J/K/A/E/S |
|      | 리드                                             | 우선순위 P1~P5, 점수 근거, 온톨로지 추론, 영업이 답해야 할 질문, SLA                |
| 데이터  | 연락처 · 계정                                       | 활동 이력, 구매 위원회                                                |
|      | 콘텐츠                                            | 답변 라이브러리 검수(영업 질문 표시), 수요와 공급                                |
| 인사이트 | 분석                                             | 지표 체계, 업종군 · 구매 단계, 행사별 성과                                   |
|      | 온톨로지 그래프                                       | 인스턴스(연락처 · 계정 ↔ 구매 역할 · 단계 · 주제 · 제품)와 스키마, 미리 정한 조회, 노드별 트리플 |
| 설정   | 정책                                             | 승인 정책, 점수 모델, 신청 시스템 연동 항목, 온톨로지                             |
| 단독   | 입장권 `/ticket/{token}` · 입구 체크인 `/checkin/{행사}` | 참가 확정 메일의 QR · 직원 태블릿                                        |


## 문서

- 설계서: [docs/architecture/architecture.md](docs/architecture/architecture.md)
- 설계 결정 기록: [docs/decisions.md](docs/decisions.md)
- 운영 런북: [docs/operations/runbook.md](docs/operations/runbook.md)
- 고객 이해: [engagement/](engagement/)

## 데이터와 이름에 대해

회사명(이음러닝) · 인명 · 수치는 과제용 가명 · 가상 데이터입니다. 데이터 파일은 업체 제공 자료라 저장소에 포함하지 않습니다(`data/customer/README.md`). 메일은 실제로 보내지 않고 기록만 남깁니다.
