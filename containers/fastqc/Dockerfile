FROM python:3.12-slim-bookworm

RUN apt-get update \
    && apt-get install -y --no-install-recommends default-jre-headless perl fontconfig fonts-dejavu-core unzip wget \
    && wget -q https://www.bioinformatics.babraham.ac.uk/projects/fastqc/fastqc_v0.12.1.zip -O /tmp/fastqc.zip \
    && unzip -q /tmp/fastqc.zip -d /opt \
    && chmod 755 /opt/FastQC/fastqc \
    && ln -s /opt/FastQC/fastqc /usr/local/bin/fastqc \
    && rm /tmp/fastqc.zip \
    && apt-get purge -y unzip wget \
    && rm -rf /var/lib/apt/lists/*

RUN pip install --no-cache-dir "boto3>=1.35,<2"

COPY run_fastqc.py /app/run_fastqc.py
RUN useradd --create-home runner
USER runner
RUN fastqc --version

ENTRYPOINT ["python", "-u", "/app/run_fastqc.py"]
