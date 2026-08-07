FROM python:3.13-slim

WORKDIR /app

# System deps kept minimal on purpose (keep image small)
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

RUN mkdir -p /app/data
ENV DATA_DIR=/app/data
ENV PORT=3004

EXPOSE 3004

CMD ["sh", "-c", "uvicorn app:app --host 0.0.0.0 --port ${PORT}"]
