# 1단계: 화면 빌드
FROM node:22.11.0-alpine AS web
WORKDIR /app/web
COPY web/package.json web/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY web/ ./
RUN npm run build

# 2단계: API + 빌드된 화면
FROM python:3.11.11-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 IEUM_VAR_DIR=/app/var
COPY pyproject.toml ./
COPY src/ ./src/
RUN pip install --no-cache-dir .
COPY deployments/ ./deployments/
# 고객 데이터는 이미지에 넣지 않고 실행할 때 볼륨으로 연결합니다 (docker-compose.yml)
COPY --from=web /app/web/dist ./web/dist
# 설치된 패키지가 저장소 경로(설정 · 데이터 · 화면)를 찾도록 루트를 /app 으로 고정
ENV IEUM_CONFIG_DIR=/app/deployments/ieum/config IEUM_DATA_DIR=/app/data/customer \
    IEUM_REPORTS_DIR=/app/reports IEUM_WEB_DIST=/app/web/dist
EXPOSE 8600
CMD ["sh", "-c", "python -m ieum demo --reset --review-answers --simulate-sales 2026-09-30 && uvicorn ieum.api.app:app --host 0.0.0.0 --port 8600"]
