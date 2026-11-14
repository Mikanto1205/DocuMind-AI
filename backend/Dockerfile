FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends \
    tesseract-ocr tesseract-ocr-fra tesseract-ocr-eng tesseract-ocr-ara \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
# Exécution sans privilèges root (principe du moindre privilège)
RUN useradd --system --uid 10001 --home /app documind \
    && mkdir -p /app/storage/uploads /app/storage/inbox /app/models \
    && chown -R documind /app/storage /app/models
USER documind
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers"]
