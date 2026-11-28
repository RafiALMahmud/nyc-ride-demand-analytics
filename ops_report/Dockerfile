FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app
COPY ops_report/requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r /app/requirements.txt \
    && useradd --create-home --uid 10001 appuser
COPY ops_report /app/ops_report
COPY data/sample /app/data/sample
COPY data/taxi_zone_lookup.csv /app/data/taxi_zone_lookup.csv
USER appuser

EXPOSE 8000
CMD ["uvicorn", "ops_report.api:app", "--host", "0.0.0.0", "--port", "8000"]
