FROM node:22-alpine AS dashboard
WORKDIR /site
COPY dashboard/package*.json ./
RUN npm ci
COPY dashboard/ ./
RUN npm run build

FROM python:3.11-slim
WORKDIR /srv
COPY requirements.txt requirements-pilot.txt ./
RUN pip install --no-cache-dir -r requirements-pilot.txt
COPY *.py *.json *.pcm.gz ./backend/
COPY --from=dashboard /site/dist ./backend/dashboard/dist
CMD ["sh", "-c", "exec uvicorn backend.pilot:app --host 0.0.0.0 --port ${PORT:-8080} --ws-max-size 262144 --no-access-log"]
