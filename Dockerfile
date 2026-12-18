FROM python:3.12-slim
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg && rm -rf /var/lib/apt/lists/*
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY scripts/prefetch_voice.py /app/scripts/prefetch_voice.py
RUN python /app/scripts/prefetch_voice.py /opt/relay-whisper
ENV RELAY_WHISPER_MODEL=/opt/relay-whisper
COPY relay relay
COPY policies policies
COPY tests tests
RUN useradd --create-home relay
USER relay
EXPOSE 8000
CMD ["uvicorn", "relay.app:app", "--host", "0.0.0.0", "--port", "8000"]
