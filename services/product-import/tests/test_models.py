import pytest
from pydantic import ValidationError

from app.models import ProductDraft, ProductImageInput, ProductPDF


def make_draft(**overrides):
    data = {
        "product_name": "Badestol",
        "product_number": "302040",
        "price": "149.5",
        "category_id": "50",
        "title_tag": "Badestol titel",
        "meta_description": "Meta description",
        "meta_keywords": "badestol, hmi",
        "images": [ProductImageInput(source_url="https://example.com/image.jpg", filename_base="badestol")],
    }
    data.update(overrides)
    return ProductDraft(**data)


def test_product_draft_normalizes_price():
    draft = make_draft(price="1.499,95")

    assert draft.price == "1499,95"


def test_product_draft_accepts_alphanumeric_product_number():
    draft = make_draft(product_number="DF-240")

    assert draft.product_number == "DF-240"


def test_product_draft_preserves_pdf_urls_and_labels():
    draft = make_draft(pdfs=[{"source_url": " https://example.com/manual.pdf ", "label": " Manual & test "}])

    assert draft.pdfs == [ProductPDF(source_url="https://example.com/manual.pdf", label="Manual & test")]


@pytest.mark.parametrize("source_url", ["file:///manual.pdf", "ftp://example.com/manual.pdf", ""])
def test_product_pdf_requires_http_url(source_url):
    with pytest.raises(ValidationError):
        ProductPDF(source_url=source_url, label="Manual")


def test_product_draft_strips_optional_custom_product_url():
    draft = make_draft(custom_product_url="  badestol-med-ryg  ")

    assert draft.custom_product_url == "badestol-med-ryg"


@pytest.mark.parametrize("empty_value", ["", "   ", None])
def test_product_draft_accepts_empty_descriptions(empty_value):
    draft = make_draft(short_description=empty_value, long_description=empty_value)

    assert draft.short_description == ""
    assert draft.long_description == ""


def test_product_draft_rejects_custom_product_url_over_255_characters():
    with pytest.raises(ValidationError):
        make_draft(custom_product_url="a" * 256)


@pytest.mark.parametrize(
    ("field_name", "label"),
    [
        ("product_name", "Titel"),
        ("product_number", "Produktnummer"),
        ("price", "Pris"),
        ("category_id", "Produktkategori"),
        ("title_tag", "Sidetitel"),
        ("meta_description", "Metabeskrivelse"),
        ("meta_keywords", "Metanøgleord"),
    ],
)
def test_product_draft_reports_required_fields_by_label(field_name, label):
    with pytest.raises(ValidationError) as error_info:
        make_draft(**{field_name: "  "})

    error = error_info.value.errors()[0]
    assert error["loc"] == (field_name,)
    assert error["msg"] == f"Value error, {label} er påkrævet"


def test_product_draft_requires_numeric_category_id():
    with pytest.raises(ValidationError):
        make_draft(category_id="abc")


def test_product_draft_rejects_duplicate_image_filenames():
    with pytest.raises(ValidationError):
        make_draft(
            images=[
                ProductImageInput(source_url="https://example.com/1.jpg", filename_base="badestol"),
                ProductImageInput(source_url="https://example.com/2.jpg", filename_base="badestol"),
            ]
        )


def test_product_draft_places_primary_image_first():
    draft = make_draft(
        images=[
            ProductImageInput(source_url="https://example.com/1.jpg", filename_base="side"),
            ProductImageInput(source_url="https://example.com/2.jpg", filename_base="front", is_primary=True),
            ProductImageInput(source_url="https://example.com/3.jpg", filename_base="detail"),
        ]
    )

    assert [image.filename_base for image in draft.enabled_images] == ["front", "side", "detail"]


def test_product_draft_rejects_multiple_primary_images():
    with pytest.raises(ValidationError, match="Kun ét valgt billede kan være det primære billede"):
        make_draft(
            images=[
                ProductImageInput(
                    source_url="https://example.com/1.jpg",
                    filename_base="front",
                    is_primary=True,
                ),
                ProductImageInput(
                    source_url="https://example.com/2.jpg",
                    filename_base="side",
                    is_primary=True,
                ),
            ]
        )
