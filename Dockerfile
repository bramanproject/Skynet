FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY . /app
RUN useradd --create-home --uid 10001 skynet && mkdir -p /app/data && chown -R skynet:skynet /app
USER skynet
CMD ["python", "-m", "skynet_runtime.main"]
