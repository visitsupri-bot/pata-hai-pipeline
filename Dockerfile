FROM python:3.12-slim
WORKDIR /app
# Install system CA certificates so truststore can validate HTTPS RSS feeds in Cloud Run
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates && rm -rf /var/lib/apt/lists/*
COPY requirements.txt .
RUN pip install --no-cache-dir \
    --trusted-host pypi.org \
    --trusted-host pypi.python.org \
    --trusted-host files.pythonhosted.org \
    -r requirements.txt
COPY . .
CMD ["python", "generate.py"]
