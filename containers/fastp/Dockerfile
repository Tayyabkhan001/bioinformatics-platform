FROM python:3.12-slim-bookworm

RUN apt-get update \
    && apt-get install -y --no-install-recommends fastp \
    && rm -rf /var/lib/apt/lists/*

RUN pip install --no-cache-dir "boto3>=1.35,<2"

COPY run_fastp.py adapters.fasta /app/
RUN useradd --create-home runner
USER runner
RUN fastp --version

ENTRYPOINT ["python", "-u", "/app/run_fastp.py"]
