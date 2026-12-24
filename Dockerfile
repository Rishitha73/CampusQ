FROM python:3.12-slim
WORKDIR /opt/campusq
RUN apt-get update && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-eng libgomp1 && rm -rf /var/lib/apt/lists/*
COPY requirements.txt .
RUN python -m pip install --no-cache-dir -r requirements.txt && useradd --create-home app && mkdir -p /data && chown app:app /data
COPY campusq/ campusq/
COPY model/ model/
COPY frontend/ frontend/
COPY run.py .
ENV HOST=0.0.0.0 PORT=5000 CAMPUSQ_DATA=/data PYTHONUNBUFFERED=1
USER app
EXPOSE 5000
CMD ["python","run.py","serve"]
