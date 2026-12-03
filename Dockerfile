FROM python:3.12-slim
WORKDIR /app
COPY . .
ENV PORT=8080 DB_PATH=/data/tracker.db
RUN mkdir -p /data && useradd -m app && chown app /data
USER app
EXPOSE 8080
CMD ["python","server.py"]
