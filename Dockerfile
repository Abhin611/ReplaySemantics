# The backend, for a hosting service. The website itself is static and goes to Firebase Hosting.
FROM python:3.10-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY src src
COPY data data
ENV PYTHONPATH=src PYTHONUNBUFFERED=1
# Set on the host: FIREBASE_PROJECT_ID, REPLAY_CORS_ORIGINS, and REPLAY_DATA_DIR if it has a permanent disk
CMD ["sh", "-c", "exec uvicorn api.app:app --host 0.0.0.0 --port ${PORT:-8000}"]
