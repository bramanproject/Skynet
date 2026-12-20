FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt /app/
RUN pip install --no-cache-dir -r requirements.txt
COPY . /app
RUN useradd --create-home --uid 10001 skynet && mkdir -p /data && chown skynet:skynet /data
# Mounted volumes replace image permissions; initialize only /data, then drop root.
ENTRYPOINT ["python", "/app/container_entrypoint.py"]
