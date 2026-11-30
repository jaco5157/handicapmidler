# Product Import Service

FastAPI service for creating webshop product import XML from a supplier product page. The first supplier implementation targets Mobilex product pages.

## What It Does

1. Scrapes title, HMI number, product number, images, and the first three PDF links in the specs section from a Mobilex product URL.
2. Lets the user edit product fields, SEO fields, image filenames/alt text, image order/primary image, PDF labels/order, descriptions, and specs. PDFs can also be opened or removed from the form.
3. Generates a webshop product XML file matching the existing [reference export](../../reference/dandomain/product-export-example.xml) structure.
4. Downloads renamed images and creates the four webshop variants used by the [manual image tool](../../tools/image-prep/README.md):
   - `name-p.jpg`
   - `name.jpg`
   - `name-r.jpg`
   - `name-t.jpg`
5. Uploads image variants to `/images/products/` and PDFs to `/files/`, uploads XML to the import folder, and calls the import endpoint with `updateonly=0` when uploads are enabled.
6. Fetches the current product categories from the webshop and stores them in the persistent data directory.

By default the service runs in dry-run mode, so it generates temporary files locally without FTP or import API calls.

## Local Setup

```bash
cd services/product-import
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Open `http://127.0.0.1:8000`.

Install Ghostscript separately for local runs (`gs` must be on `PATH`), or set
`PDF_COMPRESSION_ENABLED=false` to upload PDFs unchanged.

## Docker

```bash
cd services/product-import
cp .env.example .env
docker compose up --build
```

Open `http://127.0.0.1:8765`.

Docker Compose persists category data in `services/product-import/data`. Each upload request uses an isolated temporary directory for original images, compressed variants, PDFs, and XML, removed after success or failure, including dry runs. Preview creates no files; generated XML is returned in the API response. The Compose project, service and image identities remain `product-import-service`; the directory rename must not create a second stack.

For Raspberry Pi/DietPi deployment, see [DEPLOY_DIETPI.md](DEPLOY_DIETPI.md).
Existing installations must follow the [folder migration procedure](DEPLOY_DIETPI.md#existing-installation-folder-migration) to back up and transfer ignored `.env` and `data/` files before restarting.

## Access and Authentication

Do not expose this service directly to the public internet. It can download images, upload files by FTP, and trigger webshop imports.

The recommended production setup is:

1. Bind Docker to localhost only.
2. Use Tailscale Serve for private tailnet HTTPS access.
3. Enable app authentication with a strong password.

Development Compose binds `127.0.0.1:8765`; production Compose binds `127.0.0.1:8000`. Remote access should go through Tailscale Serve or another private reverse proxy running on the same host.

Generate an app password hash from this directory:

```bash
python3 -c 'from app.security import hash_password; import getpass; print(hash_password(getpass.getpass("App password: ")))'
```

Then set:

```env
AUTH_ENABLED=true
AUTH_USERNAME=admin
AUTH_PASSWORD_HASH=pbkdf2_sha256$...
```

When `UPLOAD_ENABLED=true`, the service refuses to start unless authentication is enabled and configured.

## Upload Configuration

Set these in `.env` before enabling upload:

```env
UPLOAD_ENABLED=true
FTP_HOST=ftp.example.com
FTP_USERNAME=...
FTP_PASSWORD=...
IMAGE_FTP_DIR=/images/products/
IMAGE_PUBLIC_URL_PREFIX=/images/products/
PDF_FTP_DIR=/files/
PDF_PUBLIC_URL_PREFIX=/files/
XML_FTP_DIR=/images/ImportExport/Products/Updated/
XML_IMPORT_FILE_PARAM=Products/Updated/document.xml
UPLOAD_ENDPOINT=https://www.handicapmidler.dk/admin/modules/importexport/import_v6.aspx
API_USERNAME=...
API_PASSWORD=...
CATEGORY_EXPORT_ENDPOINT=https://www.handicapmidler.dk/admin/modules/export/RunExport?langid=26&exportid=5
```

Each generated XML file gets a unique suffix to prevent a new FTP upload from colliding with a
file that DanDomain is still processing. The unique name is used in both the FTP upload and the
matching import request, for example:

```text
POST UPLOAD_ENDPOINT?file=Products/Updated/document-<request-id>.xml&response=1&updateonly=0
```

The request includes form fields `user` and `password`.

DanDomain's documentation says that `response=1` returns an `IMPORT_RESULT` XML document, while
the current live endpoint returns an equivalent JSON object. The service supports both formats,
rejects application-level failures even when the HTTP status is 200, and returns import counts and
errors as structured data. A valid `IMPORT_RESULT` embedded in a response preamble is extracted,
and an empty successful HTTP response is reported as accepted but unverified instead of as an XML
parsing failure. DanDomain deletes the remote source XML from `images/ImportExport` after
processing.

## Product Categories

Use **Fetch latest** beside the product category field after deployment and whenever the webshop categories change. The server sends `API_USERNAME` and `API_PASSWORD` to `CATEGORY_EXPORT_ENDPOINT` as the POST form fields `user` and `password`.

The downloaded file is validated before it replaces the current file and is stored as `data/categories.xml`. The `data` directory is mounted at `/app/data` by Docker Compose, so categories survive image rebuilds and container replacement until **Fetch latest** is used again. The persistent `data` directory is excluded from Git. The existing root `categories.xml` remains a tracked fallback for local runs.

## PDF Documents

The first three PDF links in the supplier's specs section are retained in page order. Their row labels (falling back to link text) map to `GENERAL/PROD_PDF_URL_TEXT`, `_2`, and `_3`; the corresponding `PROD_PDF_URL`, `_2`, and `_3` point to the uploaded files, never the supplier URLs. Files use product-specific names such as `df-240-pdf-1.pdf`.

`PDF_FTP_DIR` is the remote upload directory and `PDF_PUBLIC_URL_PREFIX` is its matching webshop URL path. Both default to `/files/`. PDFs are uploaded before the XML import runs. Preview only plans their URLs and does not download or upload files.

PDFs are compressed with Ghostscript's `/ebook` settings after download, before upload.
The original is retained if the result is not smaller. Compression can reduce image quality
and rewrite PDF features such as forms and digital signatures; set
`PDF_COMPRESSION_ENABLED=false` to preserve original PDFs. Compression errors stop the upload
and are reported rather than silently uploading an uncompressed file. The Docker image includes
Ghostscript. The PDF download size limit still applies before compression.

## Download Safety

The service only downloads `http` and `https` URLs that resolve to public internet addresses, including redirects. It rejects unsupported content types and validates the PDF signature. Downloads are limited by `IMAGE_DOWNLOAD_MAX_BYTES` (10 MB) and `PDF_DOWNLOAD_MAX_BYTES` (25 MB).

## Image Compression

The default `COMPRESSION_BACKEND=pillow` is authoritative for automated imports and uses the manual image tool's naming and long-edge sizes without requiring ImageMagick or Caesium.

Set `COMPRESSION_BACKEND=external` to run the external toolchain. In that mode, `MAGICK_COMMAND` and `CAESIUM_COMMAND` must be available in the container or host environment.

## Image Naming

Scraped image names are normalized to lowercase ASCII with hyphens. The product number is appended when the provider filename does not already contain it as a complete hyphen-separated part. Duplicate resulting names receive the first available numeric suffix while provider names that are already unique remain unchanged.

For product number `DF-240`, examples include `badestol-df-240`, `badestol-df-240-side`, and `badestol-df-240-2`.

## Tests

```bash
cd services/product-import
AUTH_ENABLED=false AUTH_USERNAME= AUTH_PASSWORD_HASH= UPLOAD_ENABLED=false python -m pytest -q
```

To test in the application image from this service directory:

```bash
docker compose run --rm --no-deps \
   -e AUTH_ENABLED=false -e AUTH_USERNAME= -e AUTH_PASSWORD_HASH= -e UPLOAD_ENABLED=false \
   -v "$PWD:/app" product-import-service python -m pytest -q
```

The test suite covers filename suggestions, price validation, specs table generation, XML mapping, optional specs omission, image variant planning, authentication, and image download safety.
