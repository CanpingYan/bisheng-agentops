FROM python:3.12-slim-bookworm

WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt \
    && mkdir /state \
    && chown 10001:10001 /state

COPY run.py retail_source.py retail_metrics.py retail_visual.py returns_api.py word_report.py oa_read.py ./
COPY fixtures/ fixtures/

USER 10001:10001
EXPOSE 18770 18781 18784
CMD ["python", "run.py", "--host", "0.0.0.0", "--data-dir", "/state"]
