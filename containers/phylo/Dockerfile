FROM python:3.12-slim-bookworm

RUN apt-get update \
    && apt-get install -y --no-install-recommends mafft fasttree \
    && rm -rf /var/lib/apt/lists/*

RUN pip install --no-cache-dir "boto3>=1.35,<2"

COPY run_phylo.py /app/run_phylo.py
RUN useradd --create-home runner
USER runner
RUN mafft --version && command -v fasttree

ENTRYPOINT ["python", "-u", "/app/run_phylo.py"]
