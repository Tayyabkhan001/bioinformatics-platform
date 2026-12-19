import io
import urllib.error

import ncbi
import pytest


def answer(monkeypatch, data):
    monkeypatch.setattr(ncbi.urllib.request, "urlopen", lambda url, timeout: io.BytesIO(data))


def test_accessions_are_cleaned_and_checked():
    assert ncbi.normalise_accession(" nc_045512.2 ") == "NC_045512.2"
    for bad in ("", None, "SRR123456", "NM_000518.5&db=protein", "hello world"):
        with pytest.raises(ncbi.NcbiError):
            ncbi.normalise_accession(bad)


def test_fasta_is_returned(monkeypatch):
    answer(monkeypatch, b">NM_1 test\nACGT\n\n")
    assert ncbi.fetch_fasta("NM_000518.5", 100) == b">NM_1 test\nACGT\n"


def test_error_text_with_status_200_becomes_404(monkeypatch):
    answer(monkeypatch, b"Error: F a i l e d  t o  u n d e r s t a n d  i d\n")
    with pytest.raises(ncbi.NcbiError) as error:
        ncbi.fetch_fasta("NM_999999999", 100)
    assert error.value.status == 404


def test_large_records_are_refused(monkeypatch):
    answer(monkeypatch, b">big\n" + b"A" * 200)
    with pytest.raises(ncbi.NcbiError) as error:
        ncbi.fetch_fasta("NC_000001.11", 100)
    assert error.value.status == 413


@pytest.mark.parametrize("problem, status", [
    (urllib.error.HTTPError("u", 400, "bad", {}, None), 404),
    (urllib.error.HTTPError("u", 429, "busy", {}, None), 502),
    (TimeoutError(), 502),
])
def test_network_problems(monkeypatch, problem, status):
    def fail(url, timeout):
        raise problem

    monkeypatch.setattr(ncbi.urllib.request, "urlopen", fail)
    with pytest.raises(ncbi.NcbiError) as error:
        ncbi.fetch_fasta("NM_000518.5", 100)
    assert error.value.status == status
