FROM python:3.11-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY probe_server ./probe_server
EXPOSE 8100
CMD ["sh", "-c", "uvicorn probe_server.main:app --host 0.0.0.0 --port ${PORT:-8100}"]
