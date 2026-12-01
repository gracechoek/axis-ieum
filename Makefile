# 이음러닝 행사 후속 관리 — 자주 쓰는 명령
PY      ?= .venv/bin/python
AS_OF   ?= 2026-09-30
PORT    ?= 8600

.PHONY: help setup demo reports run dev web test e2e diagram docker-build docker-up clean agents-eval

help:            ## 명령 목록
	@grep -E '^[a-z0-9-]+:.*##' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  %-14s %s\n", $$1, $$2}'

setup:           ## 가상환경 · 의존성 · 화면 빌드
	python3 -m venv .venv && $(PY) -m pip install -q -e ".[dev]"
	cd web && npm install --no-audit --no-fund && npm run build

demo:            ## 데모 상태 초기화 (3분기 6개 행사 + 예정 행사 E07)
	$(PY) -m ieum demo --reset --review-answers --simulate-sales $(AS_OF)

reports:         ## 산출물 생성 → reports/
	$(PY) -m ieum records && $(PY) -m ieum samples E05 && $(PY) -m ieum newsletter 2026-09 && $(PY) -m ieum report

run:             ## API + 빌드된 화면 (http://localhost:$(PORT))
	$(PY) -m uvicorn ieum.api.app:app --port $(PORT)

dev:             ## API 개발 모드 (자동 재시작). 화면은 `make web`
	$(PY) -m uvicorn ieum.api.app:app --port $(PORT) --reload

web:             ## 화면 개발 서버 (http://localhost:5173, /api는 $(PORT)로 프록시)
	cd web && npm run dev

test:            ## 단위·통합 테스트
	$(PY) -m pytest -q

e2e:             ## 브라우저 시연 흐름 점검 (서버가 떠 있어야 함, playwright 필요)
	$(PY) tests/e2e/demo_flow.py --base http://localhost:$(PORT)

agents-eval:     ## 에이전트(현장 메모, 사전 질문 분류) 보류 세트 평가. LLM 키가 없으면 규칙으로
	$(PY) -m ieum agents-eval

diagram:         ## 아키텍처 그림 다시 렌더링 → docs/architecture/architecture.png
	$(PY) scripts/render_architecture.py

docker-build:    ## 배포 이미지 빌드
	docker build -f deploy/Dockerfile -t ieum-followup:local .

docker-up:       ## 컨테이너 실행 (상태는 var/ 볼륨에 유지)
	docker compose -f deploy/docker-compose.yml up

clean:           ## 실행 상태와 생성 산출물 지우기
	rm -rf var reports/*.xlsx reports/*.md reports/newsletter
