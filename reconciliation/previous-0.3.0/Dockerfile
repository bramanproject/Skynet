FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 SKYNET_WORKSPACE=/app/workspace SKYNET_DB=/data/skynet.sqlite3
COPY . /app/workspace
WORKDIR /app/workspace
RUN mkdir -p /data
EXPOSE 8080
CMD ["python", "-m", "autonomy.supervisor"]
