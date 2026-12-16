FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg
COPY --from=denoland/deno:bin /deno /usr/local/bin/deno
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
CMD gunicorn -w 1 --threads 8 --timeout 600 -b 0.0.0.0:${PORT:-5000} app:app
