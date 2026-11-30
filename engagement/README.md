# Engagement — 고객 이해

FDE 작업은 고객의 문제와 제약을 먼저 기록하고, 모든 구현을 그 기록에 연결합니다. 이 폴더는 코드가 아니라 **왜 이렇게 만들었는지**의 근거입니다.

| 파일 | 내용 |
|---|---|
| [rfp/](rfp/) | RFP 요약 (원문은 프로그램 자료라 공개하지 않음) |
| [discovery/2026-11-29-client-call.md](discovery/2026-11-29-client-call.md) | 고객 담당자 통화 요약과 설계에 준 영향 |
| [data-audit.md](data-audit.md) | 제공 데이터 진단: 무엇이 끊겨 있었고 어떤 신호가 숨어 있었는지 |
| [requirements-traceability.md](requirements-traceability.md) | 요구사항 → 구현 위치 → 테스트 추적표 |

데이터는 `data/customer/`(업체 제공이라 저장소에 없음, 팀 채널에서 받아 넣기), 고객별 설정은 `deployments/ieum/config/`에 있습니다.
