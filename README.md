# Bioinformatics Analysis Platform

[![CI](https://github.com/Tayyabkhan001/bioinformatics-platform/actions/workflows/ci.yml/badge.svg)](https://github.com/Tayyabkhan001/bioinformatics-platform/actions/workflows/ci.yml)
[![Infrastructure checks](https://github.com/Tayyabkhan001/bioinformatics-platform/actions/workflows/infrastructure.yml/badge.svg?branch=master)](https://github.com/Tayyabkhan001/bioinformatics-platform/actions/workflows/infrastructure.yml)
[![Deploy](https://github.com/Tayyabkhan001/bioinformatics-platform/actions/workflows/deploy.yml/badge.svg)](https://github.com/Tayyabkhan001/bioinformatics-platform/actions/workflows/deploy.yml)

Check and trim sequencing reads, search sequences with BLAST+ and build phylogenetic trees from a web browser,
with no software to install. The platform is fully
serverless on AWS, defined in Terraform, and deployed by GitHub Actions without stored AWS keys.

**Live demo:** https://d3by1gx37gno62.cloudfront.net (press **Use a sample file** to try it)

The same site also runs at https://bioinformatics-platform.vercel.app

**How it works:** https://d3by1gx37gno62.cloudfront.net/architecture.html

## What it does

| Analysis | Input | Result |
|---|---|---|
| FastQC 0.12.1 | FASTQ, optionally gzipped, up to 10 MB | Quality checks on the page, full HTML report, raw data |
| fastp | FASTQ, optionally gzipped, up to 10 MB | Trimmed reads, with quality before and after on a chart |
| BLAST+ 2.15.0 (`blastn`) | Nucleotide FASTA, up to 10 MB | Best matches on the page, alignments, hit table |
| Phylogenetic tree (MAFFT, then FastTree) | 3 to 50 nucleotide sequences, up to 35,000 bases each | Tree drawn on the page, Newick file, alignment |
| NCBI fetch | A nucleotide accession such as `NM_000518.5` | Downloads the real record with E-utilities, then runs BLAST |

BLAST searches [14 reference sequences](containers/blast/reference/references.fasta) (viruses, bacterial
16S rRNA and human genes), not the full NCBI database. That keeps each search fast and cheap.

The sample tree compares the spike gene of [8 coronaviruses](frontend/public/samples/sample_tree.fasta), downloaded
from NCBI. Trees are rooted at their midpoint.

## Screenshots

| Start an analysis | Results |
|---|---|
| ![Upload form and NCBI fetch](docs/screenshots/home.jpg) | ![BLAST matches and FastQC checks](docs/screenshots/results.jpg) |

| Phylogenetic tree | Read trimming |
|---|---|
| ![Spike gene tree of 8 coronaviruses](docs/screenshots/tree.jpg) | ![Read quality before and after trimming](docs/screenshots/trimming.jpg) |

## Architecture

```mermaid
flowchart LR
    User([Browser])
    Web[Website<br/>React + TypeScript]
    subgraph AWS [AWS, Sydney region]
        API[API Gateway<br/>throttled HTTP API]
        L1[Lambda: api]
        Up[(S3 uploads)]
        L2[Lambda: dispatcher]
        Batch[AWS Batch on Fargate<br/>FastQC, fastp, BLAST+<br/>and tree containers]
        ECR[ECR images]
        Res[(S3 results)]
        EB[EventBridge]
        L3[Lambda: status-updater]
        DB[(DynamoDB jobs)]
        CW[CloudWatch dashboard]
    end
    NCBI[NCBI E-utilities]

    User --> Web
    User -->|1 create job| API --> L1 --> DB
    L1 -->|efetch| NCBI
    User -->|2 upload with a signed form| Up
    Up -->|3 file created| L2 -->|submit job| Batch
    ECR --> Batch
    Batch -->|4 report| Res
    Batch -->|5 state change| EB --> L3 --> DB
    User -->|6 signed download| Res
    L1 & L2 & L3 & Batch --> CW
```

1. The API checks the request, records a job and returns a signed upload form.
2. The browser uploads straight to S3. S3 itself enforces the size limit.
3. The new file triggers a Lambda function that submits a Batch job. Only the job ID and the storage key
   reach the container, so a file name can never run as a command.
4. The container validates the file, runs the tool and stores the report.
5. EventBridge reports each state change, and a Lambda function saves it. Nothing polls AWS Batch.
6. Downloads use links that expire after 15 minutes.

## Design decisions

| Decision | Reason |
|---|---|
| Fargate in public subnets, with no inbound access | Avoids a NAT Gateway, which would cost far more than everything else here |
| Batch instead of running the tools in Lambda | Full Docker images, longer jobs and a queue that limits cost |
| Events instead of polling | Status stays correct even if the visitor closes the page |
| One IAM role per component, with a permissions boundary | A bug in one part cannot reach the rest of the account |
| GitHub OIDC for deployment | No long-lived AWS keys exist in GitHub |

## Load test

A [script](scripts/load-test.js) sent 50 BLAST jobs through the public API on 19 December 2026. The queue absorbed the burst and the 2 vCPU limit held, so a rush of visitors makes people wait longer instead of raising the bill. The test also found a limit to fix next: this new AWS account may run only 10 Lambda
functions at once. The website retries those requests by itself.

| Measure | Result |
|---|---|
| Jobs sent at the same moment | 50 |
| Jobs finished successfully | 50 |
| Most jobs running at once | 2, the cost limit |
| Requests refused by the API rate limit, then accepted on retry | 84 |
| Requests refused because 10 Lambda functions were already running, then accepted on retry | 57 |
| Typical time to run one job | 27 seconds |
| Wait for a container: first job / last job | 17 seconds / 19 minutes |
| Time to finish all 50 | 20 minutes |
| Estimated cost | about $0.06 |

![Jobs per minute during the load test](frontend/public/architecture/jobs.png)

More charts are on the [architecture page](https://d3by1gx37gno62.cloudfront.net/architecture.html).

## Security

| Threat | Protection |
|---|---|
| Stolen deployment keys | There are none. GitHub gets a short-lived login through OIDC, and AWS accepts it only from this repository's `production` environment |
| A compromised pipeline gives itself more access | It can only create roles that carry a fixed permissions boundary |
| A bug in one component | Each Lambda function and container has its own IAM role, with exact actions on its own data |
| A visitor runs up the bill | API throttling, 10 MB uploads, 100 jobs a day, 2 vCPUs in total, a 10-minute timeout and a budget alert |
| A harmful file name or file | File names never reach a command line. Containers check the file first, run as a normal user and accept no incoming connections |
| Someone reads another visitor's results | Job IDs are random UUIDs, buckets are private, and links expire after 15 minutes |
| A later change removes a limit | [Terraform tests](infrastructure/main/tests/guardrails.tftest.hcl) fail the build |

CI also runs a [Checkov](https://www.checkov.io) security scan. Each check that is skipped has its reason in
[.checkov.yaml](.checkov.yaml).

**Known limits:** there is no login, so anyone with a job ID can see that job. One visitor could also use up the
daily job limit for everyone. A version for real patient data would need user accounts and limits per user.

## Limits for a public demo

- API: 10 requests per second, bursts of 20
- Uploads: 10 MB. NCBI records: 2 MB
- Jobs: 100 a day, 2 at a time, 10 minutes each
- Files, results, job records and logs expire after 7 days
- A budget alert emails at 50% and 100% of $3 a month

Please do not upload private or patient data.

## Cost to run

Estimates use AWS list prices for Sydney in December 2026 and assume 5-minute jobs.
The sample jobs ran for under 30 seconds each, so small files cost less than this.

| Item | Cost |
|---|---|
| One job (1 vCPU, 2 GB, public IP) | about $0.005 |
| 100 jobs a month | about $0.55 |
| Container images (about 0.3 GB per version, two kept) | about $0.05 a month |
| S3, DynamoDB, Lambda, API Gateway, CloudWatch | a few cents, mostly inside free allowances |
| **Nobody uses it** | **storage only** |

## Project structure

```
backend/lambda/        Three Lambda functions (Python)
backend/tests/         Unit tests for the Lambda functions and containers
scripts/               Load test
containers/            One Docker image per tool
frontend/              React website and sample files
infrastructure/        Terraform: bootstrap (run once) and main (deployed by CI)
.github/workflows/     CI and deployment
```

## Develop and deploy

```powershell
# Website, using the live API
cd frontend
npm ci
Copy-Item .env.production .env.local
npm start

# Backend tests
pip install -r backend/requirements-dev.txt
pytest backend/tests
```

Every push runs the tests, builds all images, runs each tool on the sample files, tests the Terraform limits and runs a security scan.
When CI passes on `master`, the [deploy workflow](.github/workflows/deploy.yml) builds the images and
applies Terraform. See [infrastructure/README.md](infrastructure/README.md) for the first-time setup.

## API

| Method | Path | Purpose |
|---|---|---|
| `POST` | `/jobs` | Create a job and get an upload form: `{"fileName": "reads.fastq", "analysisType": "fastqc"}`. Types: `fastqc`, `fastp`, `blast`, `phylo` |
| `POST` | `/jobs/ncbi` | Fetch from NCBI and run BLAST: `{"accessionId": "NM_000518.5"}` |
| `GET` | `/jobs/{jobId}` | Status, summary and file list |
| `GET` | `/jobs/{jobId}/files/{name}` | Short-lived download link |
| `GET` | `/health` | Health check |

## Author

Tayyab ur Rahman Khan, BS Bioinformatics. Released under the [MIT License](LICENSE).
