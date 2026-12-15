FROM python:3.11-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    COOKIE_HOST=0.0.0.0 \
    PORT=3000 \
    DISABLE_LOCAL_AI=1 \
    COOKIE_DATA_DIR=/app/cookie_ia/data
COPY . .
RUN pip install --no-cache-dir -r requirements-hosting.txt \
    && mkdir -p /app/cookie_ia/data/gerados
EXPOSE 3000
CMD ["python", "cookie.py", "run", "cookie_ia/cookie_ia.cookie"]
