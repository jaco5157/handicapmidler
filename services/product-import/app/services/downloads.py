from __future__ import annotations

import ipaddress
import socket
from pathlib import Path
from urllib.parse import urljoin, urlparse

import requests

MAX_DOWNLOAD_REDIRECTS = 3


def get_public_download_response(url: str, timeout_seconds: int) -> requests.Response:
    current_url = url
    for redirect_count in range(MAX_DOWNLOAD_REDIRECTS + 1):
        _ensure_public_http_url(current_url)
        response = requests.get(current_url, timeout=timeout_seconds, stream=True, allow_redirects=False)
        if not response.is_redirect:
            return response

        if redirect_count == MAX_DOWNLOAD_REDIRECTS:
            response.close()
            break

        redirect_location = response.headers.get("location")
        response.close()
        if not redirect_location:
            raise ValueError("Fil-URL'en viderestillede uden en Location-header.")
        current_url = urljoin(current_url, redirect_location)

    raise ValueError("Fil-URL'en viderestillede for mange gange.")


def _ensure_public_http_url(url: str) -> None:
    parsed_url = urlparse(url)
    if parsed_url.scheme not in {"http", "https"}:
        raise ValueError("Fil-URL'en skal bruge http eller https.")
    if not parsed_url.hostname:
        raise ValueError("Fil-URL'en skal indeholde et vaertsnavn.")

    try:
        port = parsed_url.port or (443 if parsed_url.scheme == "https" else 80)
    except ValueError as error:
        raise ValueError("Fil-URL'en indeholder en ugyldig port.") from error

    try:
        address_infos = socket.getaddrinfo(parsed_url.hostname, port, type=socket.SOCK_STREAM)
    except socket.gaierror as error:
        raise ValueError("Fil-URL'ens vaertsnavn kunne ikke slaas op.") from error

    if not address_infos:
        raise ValueError("Fil-URL'ens vaertsnavn blev ikke oploest til en adresse.")

    for address_info in address_infos:
        ip_address = ipaddress.ip_address(address_info[4][0])
        if (
            not ip_address.is_global
            or ip_address.is_loopback
            or ip_address.is_link_local
            or ip_address.is_multicast
            or ip_address.is_private
            or ip_address.is_reserved
            or ip_address.is_unspecified
        ):
            raise ValueError("Fil-URL'en skal pege paa en offentlig internetadresse.")


def write_limited_response(response: requests.Response, target_path: Path, max_download_bytes: int) -> None:
    content_length = response.headers.get("content-length")
    if content_length:
        try:
            declared_size = int(content_length)
        except ValueError:
            declared_size = 0
        if declared_size > max_download_bytes:
            raise ValueError(f"Filen overskrider gr\u00e6nsen p\u00e5 {max_download_bytes} byte.")

    bytes_written = 0
    try:
        with target_path.open("wb") as file_handle:
            for chunk in response.iter_content(chunk_size=64 * 1024):
                if not chunk:
                    continue
                bytes_written += len(chunk)
                if bytes_written > max_download_bytes:
                    raise ValueError(f"Filen overskrider gr\u00e6nsen p\u00e5 {max_download_bytes} byte.")
                file_handle.write(chunk)
    except Exception:
        target_path.unlink(missing_ok=True)
        raise