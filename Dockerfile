FROM python:3.11-slim
WORKDIR /app
COPY . .
RUN pip install --no-cache-dir -r requirements-hosting.txt
ENV PORT=3000
ENV COOKIE_HOST=0.0.0.0
ENV DISABLE_LOCAL_AI=1
EXPOSE 3000
CMD ["python", "cookie.py", "run", "apps/jertruge/jertruge.cookie"]
