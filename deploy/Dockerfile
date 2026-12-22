FROM python:3.13-slim
WORKDIR /srv
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app app
RUN chmod -R a+rX app
RUN useradd --uid 10001 --no-create-home app && mkdir /data && chown app /data
# Zum Schluss, damit ein neuer Stand nicht alles neu installiert.
ARG VERSION=
ENV VERSION=$VERSION
USER app
ENV DATA_DIR=/data PYTHONUNBUFFERED=1 HOME=/tmp
EXPOSE 8000
HEALTHCHECK --interval=60s --timeout=5s CMD ["python", "-c", "import urllib.request as u; u.urlopen('http://127.0.0.1:8000/healthz', timeout=4)"]
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log", "--no-server-header"]
