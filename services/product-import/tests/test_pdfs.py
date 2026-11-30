import random
import shutil
import socket
import subprocess
from pathlib import Path
from unittest.mock import Mock

import pytest
import requests
from PIL import Image

from app.config import Settings
from app.models import ProductPDF
from app.services import downloads, pdfs as pdf_service
from app.services.pdfs import build_pdf_plan, prepare_product_pdfs


def make_response(content=b"%PDF-1.7\nPDF content", content_type="application/pdf", content_length=None):
    response = Mock(is_redirect=False)
    response.headers = {"content-type": content_type}
    if content_length is not None:
        response.headers["content-length"] = str(content_length)
    response.iter_content.return_value = iter([content])
    return response


@pytest.fixture
def public_dns(monkeypatch):
    monkeypatch.setattr(
        downloads.socket,
        "getaddrinfo",
        lambda *args, **kwargs: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("8.8.8.8", 443))],
    )


def test_build_pdf_plan_limits_files_and_uses_product_specific_names():
    pdfs = [ProductPDF(source_url=f"https://example.com/{index}.pdf", label=f"Manual {index}") for index in range(4)]

    plans = build_pdf_plan(pdfs, "DF-240", "/files/")

    assert [plan.filename for plan in plans] == ["df-240-pdf-1.pdf", "df-240-pdf-2.pdf", "df-240-pdf-3.pdf"]
    assert [plan.label for plan in plans] == ["Manual 0", "Manual 1", "Manual 2"]
    assert plans[0].public_url == "/files/df-240-pdf-1.pdf"
    assert all(plan.local_path is None for plan in plans)


def test_prepare_product_pdfs_downloads_only_first_three(monkeypatch, tmp_path, public_dns):
    responses = [make_response() for _ in range(3)]
    get = Mock(side_effect=responses)
    monkeypatch.setattr(downloads.requests, "get", get)
    compress = Mock()
    monkeypatch.setattr(pdf_service, "compress_pdf", compress)
    settings = Settings(_env_file=None, data_dir=tmp_path, request_timeout_seconds=7, pdf_compression_enabled=False)
    pdfs = [ProductPDF(source_url=f"https://example.com/{index}.pdf", label=f"Manual {index}") for index in range(4)]

    plans = prepare_product_pdfs(pdfs, "DF-240", settings)

    assert get.call_count == 3
    get.assert_any_call("https://example.com/0.pdf", timeout=7, stream=True, allow_redirects=False)
    assert all(plan.local_path.read_bytes() == b"%PDF-1.7\nPDF content" for plan in plans)
    assert all(response.close.called for response in responses)
    compress.assert_not_called()


@pytest.mark.parametrize(
    ("compressed", "expected"),
    [
        (b"%PDF-small", b"%PDF-small"),
        (b"%PDF-this output is larger than the original", b"%PDF-1.7\nPDF content"),
        (b"%PDF-1.7\nPDF changed", b"%PDF-1.7\nPDF content"),
    ],
)
def test_prepare_product_pdfs_compresses_only_when_smaller(
    monkeypatch, tmp_path, public_dns, compressed, expected
):
    response = make_response()
    monkeypatch.setattr(downloads.requests, "get", lambda *args, **kwargs: response)

    def run_ghostscript(command, **kwargs):
        assert command[:3] == ["gs", "-q", "-dSAFER"]
        assert "-dPDFSETTINGS=/ebook" in command
        assert kwargs == {"check": True, "capture_output": True, "text": True, "timeout": 120}
        output_argument = next(arg for arg in command if arg.startswith("-sOutputFile="))
        Path(output_argument.removeprefix("-sOutputFile=")).write_bytes(compressed)

    monkeypatch.setattr(pdf_service.subprocess, "run", run_ghostscript)

    plans = prepare_product_pdfs(
        [ProductPDF(source_url="https://example.com/manual.pdf")],
        "DF-240",
        Settings(_env_file=None, data_dir=tmp_path),
    )

    assert plans[0].local_path.read_bytes() == expected
    assert not list(tmp_path.rglob("pdf-compression-*"))
    response.close.assert_called_once()


@pytest.mark.parametrize("failure", ["missing", "timeout", "error", "no-output", "invalid-output"])
def test_prepare_product_pdfs_reports_compression_failures(monkeypatch, tmp_path, public_dns, failure):
    response = make_response()
    monkeypatch.setattr(downloads.requests, "get", lambda *args, **kwargs: response)

    def run_ghostscript(command, **kwargs):
        if failure == "missing":
            raise FileNotFoundError("gs")
        if failure == "timeout":
            raise subprocess.TimeoutExpired(command, 120)
        if failure == "error":
            raise subprocess.CalledProcessError(1, command, stderr="broken PDF")
        if failure == "invalid-output":
            output_argument = next(arg for arg in command if arg.startswith("-sOutputFile="))
            Path(output_argument.removeprefix("-sOutputFile=")).write_bytes(b"not a PDF")

    monkeypatch.setattr(pdf_service.subprocess, "run", run_ghostscript)

    with pytest.raises(RuntimeError, match="Ghostscript|compression"):
        prepare_product_pdfs(
            [ProductPDF(source_url="https://example.com/manual.pdf")],
            "DF-240",
            Settings(_env_file=None, data_dir=tmp_path),
        )

    assert not list(tmp_path.rglob("*.pdf"))
    assert not list(tmp_path.rglob("pdf-compression-*"))
    response.close.assert_called_once()


@pytest.mark.skipif(shutil.which("gs") is None, reason="Ghostscript is not installed")
def test_ghostscript_compresses_a_real_pdf(tmp_path):
    source_path = tmp_path / "manual.pdf"
    pixels = random.Random(42).randbytes(1200 * 1200 * 3)
    image = Image.frombytes("RGB", (1200, 1200), pixels)
    image.save(source_path, "PDF", resolution=300, quality=95)
    original_size = source_path.stat().st_size

    pdf_service.compress_pdf(source_path)

    assert source_path.stat().st_size < original_size * 0.75
    subprocess.run(
        ["gs", "-q", "-dSAFER", "-dBATCH", "-dNOPAUSE", "-sDEVICE=nullpage", str(source_path)],
        check=True,
        capture_output=True,
        timeout=120,
    )


@pytest.mark.parametrize("content_type", ["application/pdf", "application/octet-stream", ""])
def test_prepare_product_pdfs_validates_pdf_signature(monkeypatch, tmp_path, public_dns, content_type):
    response = make_response(content=b"<html>Not a PDF</html>", content_type=content_type)
    monkeypatch.setattr(downloads.requests, "get", lambda *args, **kwargs: response)

    with pytest.raises(ValueError, match="not a PDF"):
        prepare_product_pdfs(
            [ProductPDF(source_url="https://example.com/manual.pdf")],
            "DF-240",
            Settings(_env_file=None, data_dir=tmp_path),
        )

    assert not list(tmp_path.rglob("*.pdf"))
    response.close.assert_called_once()


@pytest.mark.parametrize("declared_size", [None, 1000])
def test_prepare_product_pdfs_limits_download_size(monkeypatch, tmp_path, public_dns, declared_size):
    response = make_response(content_length=declared_size)
    monkeypatch.setattr(downloads.requests, "get", lambda *args, **kwargs: response)

    with pytest.raises(ValueError, match="byte"):
        prepare_product_pdfs(
            [ProductPDF(source_url="https://example.com/manual.pdf")],
            "DF-240",
            Settings(_env_file=None, data_dir=tmp_path, pdf_download_max_bytes=5),
        )

    assert not list(tmp_path.rglob("*.pdf"))
    response.close.assert_called_once()


def test_prepare_product_pdfs_rejects_redirect_to_private_address(monkeypatch, tmp_path, public_dns):
    response = Mock(is_redirect=True, headers={"location": "http://127.0.0.1/manual.pdf"})
    get = Mock(return_value=response)
    monkeypatch.setattr(downloads.requests, "get", get)

    def resolve(host, *args, **kwargs):
        address = "127.0.0.1" if host == "127.0.0.1" else "8.8.8.8"
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (address, 443))]

    monkeypatch.setattr(downloads.socket, "getaddrinfo", resolve)

    with pytest.raises(ValueError, match="offentlig internetadresse"):
        prepare_product_pdfs(
            [ProductPDF(source_url="https://example.com/manual.pdf")],
            "DF-240",
            Settings(_env_file=None, data_dir=tmp_path),
        )

    assert get.call_count == 1
    response.close.assert_called_once()


def test_prepare_product_pdfs_closes_failed_response(monkeypatch, tmp_path, public_dns):
    response = make_response()
    response.raise_for_status.side_effect = requests.HTTPError("HTTP 404")
    monkeypatch.setattr(downloads.requests, "get", lambda *args, **kwargs: response)

    with pytest.raises(requests.HTTPError):
        prepare_product_pdfs(
            [ProductPDF(source_url="https://example.com/manual.pdf")],
            "DF-240",
            Settings(_env_file=None, data_dir=tmp_path),
        )

    assert not list(tmp_path.rglob("*.pdf"))
    response.close.assert_called_once()