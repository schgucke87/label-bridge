FROM python:3.12-slim

LABEL org.opencontainers.image.title="label-bridge" \
      org.opencontainers.image.description="Virtueller IPP-Drucker: A4-Versandetikett (DHL) zuschneiden und auf Labeldrucker ausgeben" \
      org.opencontainers.image.licenses="MIT"

# cups-client nur für LB_OUTPUT_BACKEND=cups (lp gegen einen CUPS-Server)
RUN apt-get update && apt-get install -y --no-install-recommends cups-client \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY labelbridge ./labelbridge
COPY config.example.toml ./

ENV PYTHONUNBUFFERED=1 \
    LB_CONFIG=/config/config.toml \
    LB_ARCHIVE_DIR=/config/jobs

VOLUME ["/config"]
EXPOSE 8631
HEALTHCHECK --interval=60s --timeout=5s CMD python -c "import urllib.request,os;urllib.request.urlopen('http://127.0.0.1:'+os.environ.get('LB_SERVER_PORT','8631')+'/',timeout=4)" || exit 1
CMD ["python", "-m", "labelbridge.server"]
