from __future__ import annotations

import subprocess
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory

from app.config import Settings
from app.models import ProductPDF
from app.services.downloads import get_public_download_response, write_limited_response
from app.utils import normalize_filename_base


@dataclass
class ProductPDFPlan:
    source_url: str
    label: str
    filename: str
    public_url: str
    local_path: Path | None = None

    def to_dict(self) -> dict[str, str | None]:
        return {
            "source_url": self.source_url,
            "label": self.label,
            "filename": self.filename,
            "public_url": self.public_url,
            "local_path": str(self.local_path) if self.local_path else None,
        }


def build_pdf_plan(pdfs: list[ProductPDF], product_number: str, public_url_prefix: str) -> list[ProductPDFPlan]:
    prefix = public_url_prefix.rstrip("/") + "/"
    base = normalize_filename_base(product_number)
    plans = []
    for index, pdf in enumerate(pdfs[:3], start=1):
        filename = f"{base}-pdf-{index}.pdf"
        plans.append(ProductPDFPlan(pdf.source_url, pdf.label, filename, f"{prefix}{filename}"))
    return plans


def prepare_product_pdfs(pdfs: list[ProductPDF], product_number: str, settings: Settings) -> list[ProductPDFPlan]:
    plans = build_pdf_plan(pdfs, product_number, settings.pdf_public_url_prefix)
    for plan in plans:
        target_path = settings.data_dir / "pdfs" / plan.filename
        target_path.parent.mkdir(parents=True, exist_ok=True)
        response = get_public_download_response(plan.source_url, settings.request_timeout_seconds)
        try:
            response.raise_for_status()
            content_type = response.headers.get("content-type", "").split(";", 1)[0].strip().lower()
            if content_type not in {"", "application/pdf", "application/x-pdf", "application/octet-stream"}:
                raise ValueError("The downloaded file is not a PDF.")
            write_limited_response(response, target_path, settings.pdf_download_max_bytes)
            with target_path.open("rb") as file_handle:
                if file_handle.read(5) != b"%PDF-":
                    raise ValueError("The downloaded file is not a PDF.")
            if settings.pdf_compression_enabled:
                compress_pdf(target_path)
            plan.local_path = target_path
        except Exception:
            target_path.unlink(missing_ok=True)
            raise
        finally:
            response.close()
    return plans


def compress_pdf(source_path: Path) -> None:
    with TemporaryDirectory(prefix="pdf-compression-", dir=source_path.parent) as work_dir:
        output_path = Path(work_dir) / "compressed.pdf"
        try:
            subprocess.run(
                [
                    "gs",
                    "-q",
                    "-dSAFER",
                    "-dBATCH",
                    "-dNOPAUSE",
                    "-sDEVICE=pdfwrite",
                    "-dPDFSETTINGS=/ebook",
                    f"-sOutputFile={output_path}",
                    str(source_path),
                ],
                check=True,
                capture_output=True,
                text=True,
                timeout=120,
            )
        except FileNotFoundError as error:
            raise RuntimeError("PDF compression requires Ghostscript (gs).") from error
        except subprocess.TimeoutExpired as error:
            raise RuntimeError("PDF compression timed out after 120 seconds.") from error
        except subprocess.CalledProcessError as error:
            details = (error.stderr or error.stdout or "Unknown Ghostscript error").strip()
            raise RuntimeError(f"PDF compression failed: {details}") from error

        if not output_path.is_file():
            raise RuntimeError("PDF compression did not produce an output file.")
        with output_path.open("rb") as file_handle:
            if file_handle.read(5) != b"%PDF-":
                raise RuntimeError("PDF compression produced an invalid PDF.")
        if output_path.stat().st_size < source_path.stat().st_size:
            output_path.replace(source_path)