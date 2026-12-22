FROM python:3.13-slim
WORKDIR /srv
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
# Modell, das Fotos von Sachwerten freistellt (IS-Net, 170 MB). Die Prüfsumme stellt sicher, dass es genau diese Datei ist.
RUN python -c "import hashlib, urllib.request as u; d = u.urlopen('https://github.com/danielgatis/rembg/releases/download/v0.0.0/isnet-general-use.onnx').read(); assert hashlib.sha256(d).hexdigest() == '60920e99c45464f2ba57bee2ad08c919a52bbf852739e96947fbb4358c0d964a'; open('cutout.onnx', 'wb').write(d)" && chmod 644 cutout.onnx
COPY app app
RUN chmod -R a+rX app
RUN useradd --uid 10001 --no-create-home app && mkdir /data && chown app /data
# Zum Schluss, damit ein neuer Stand nicht alles neu installiert.
ARG VERSION=
ENV VERSION=$VERSION
USER app
ENV DATA_DIR=/data CUTOUT_MODEL=/srv/cutout.onnx PYTHONUNBUFFERED=1 HOME=/tmp
EXPOSE 8000
HEALTHCHECK --interval=60s --timeout=5s CMD ["python", "-c", "import urllib.request as u; u.urlopen('http://127.0.0.1:8000/healthz', timeout=4)"]
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log", "--no-server-header"]
