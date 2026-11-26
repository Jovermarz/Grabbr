FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt gunicorn
COPY . .
ENV GRABBR_HOSTED=1
# one worker (jobs live in memory), several threads
CMD gunicorn -w 1 --threads 8 --timeout 0 -b 0.0.0.0:${PORT:-8765} app:app
