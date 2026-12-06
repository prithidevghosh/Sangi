FROM python:3.11-slim
WORKDIR /srv
COPY requirements.txt requirements-pilot.txt ./
RUN pip install --no-cache-dir -r requirements-pilot.txt
COPY trusted_check.html trusted_check.js *.py *.json *.pcm.gz ./backend/
CMD ["sh", "-c", "exec uvicorn backend.pilot:app --host 0.0.0.0 --port ${PORT:-8080} --ws-max-size 262144 --no-access-log"]
