# One image for the dashboard service (F1) and the neighbor stubs; the compose command picks which runs.
FROM python:3.11-slim
WORKDIR /srv
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY pyproject.toml ./
RUN pip install --no-cache-dir "fastapi==0.115.6" "uvicorn[standard]==0.32.1" "pydantic==2.10.3" "httpx==0.28.1" \
    "redis==5.2.1" "fakeredis==2.26.2" "sqlalchemy==2.0.36" "psycopg[binary]==3.2.3" "pyjwt==2.10.1" "bcrypt==4.2.1" \
    "reportlab==4.2.5" "boto3==1.35.81"
COPY app ./app
COPY stubs ./stubs
COPY scripts ./scripts
RUN mkdir -p /data/files /data/media /data/seed && useradd -r -u 1001 safenest && chown -R safenest /data /srv
USER safenest
EXPOSE 8000 9000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
