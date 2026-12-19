"""Download nucleotide sequences from NCBI E-utilities (efetch)."""
import os
import re
import urllib.error
import urllib.parse
import urllib.request

EFETCH_URL = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi"
ACCESSION = re.compile(r"^[A-Z]{1,6}_?\d{5,12}(\.\d{1,3})?$")
READ_RUN = re.compile(r"^[SED]R[RXSP]\d+$")


class NcbiError(Exception):
    """A problem the user can understand. `status` is the HTTP code to return."""

    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


def normalise_accession(raw):
    accession = str(raw or "").strip().upper()
    if READ_RUN.match(accession):
        raise NcbiError(
            "SRR/ERR/DRR numbers are raw sequencing runs. Use a nucleotide accession such as NM_000518.5."
        )
    if not ACCESSION.match(accession):
        raise NcbiError("That does not look like an NCBI nucleotide accession. Example: NM_000518.5")
    return accession


def fetch_fasta(accession, max_bytes, timeout=15):
    """Return the FASTA record as bytes, or raise NcbiError."""
    params = {
        "db": "nuccore",
        "id": accession,
        "rettype": "fasta",
        "retmode": "text",
        "tool": "bioinformatics-platform",
    }
    if os.environ.get("NCBI_EMAIL"):
        params["email"] = os.environ["NCBI_EMAIL"]
    url = f"{EFETCH_URL}?{urllib.parse.urlencode(params)}"

    try:
        with urllib.request.urlopen(url, timeout=timeout) as response:
            data = response.read(max_bytes + 1)
    except urllib.error.HTTPError as error:
        if error.code == 400:
            raise NcbiError(f"NCBI has no nucleotide record for {accession}.", 404) from error
        raise NcbiError("NCBI is busy right now. Please try again in a minute.", 502) from error
    except OSError as error:
        raise NcbiError("NCBI did not answer in time. Please try again in a minute.", 502) from error

    if len(data) > max_bytes:
        raise NcbiError(f"{accession} is larger than the {max_bytes // 1_000_000} MB demo limit.", 413)
    # NCBI can answer "200 OK" with an error text, so check that this really is FASTA.
    data = data.strip()
    if not data.startswith(b">") or b"\n" not in data:
        raise NcbiError(f"NCBI has no nucleotide record for {accession}.", 404)
    return data + b"\n"
