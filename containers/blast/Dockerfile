FROM python:3.12-slim-bookworm

RUN apt-get update \
    && apt-get install -y --no-install-recommends wget libgomp1 \
    && wget -q https://ftp.ncbi.nlm.nih.gov/blast/executables/blast+/2.15.0/ncbi-blast-2.15.0+-x64-linux.tar.gz -O /tmp/blast.tar.gz \
    && tar -xzf /tmp/blast.tar.gz -C /tmp \
    && cp /tmp/ncbi-blast-2.15.0+/bin/blastn /tmp/ncbi-blast-2.15.0+/bin/makeblastdb /tmp/ncbi-blast-2.15.0+/bin/blast_formatter /usr/local/bin/ \
    && rm -rf /tmp/blast.tar.gz /tmp/ncbi-blast-2.15.0+ \
    && apt-get purge -y wget \
    && rm -rf /var/lib/apt/lists/*

RUN pip install --no-cache-dir "boto3>=1.35,<2"

COPY reference/references.fasta /opt/reference/references.fasta
RUN makeblastdb -in /opt/reference/references.fasta -dbtype nucl -parse_seqids \
    -title "Demo reference sequences" -out /opt/reference/references

COPY run_blast.py /app/run_blast.py
RUN useradd --create-home runner
USER runner
RUN blastn -version

ENTRYPOINT ["python", "-u", "/app/run_blast.py"]
