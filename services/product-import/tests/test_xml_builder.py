from xml.etree import ElementTree as ET

import pytest

from app.config import Settings
from app.models import MediaReference, ProductDraft, ProductImageInput, ProductPDF, SpecRow
from app.services.xml_builder import build_product_xml, build_specs_table


def make_draft(**overrides):
    data = {
        "product_name": "Badestol",
        "product_number": "302040",
        "price": "149,00",
        "category_id": "50",
        "title_tag": "Badestol titel",
        "custom_product_url": "badestol-med-ryg",
        "meta_description": "Meta description",
        "meta_keywords": "badestol, hmi",
        "short_description": "<p>Kort tekst</p>",
        "long_description": "<p>Lang tekst</p>",
        "specs": [SpecRow(name="HMI-nr.", value="43651"), SpecRow(name="Farve", value="Hvid")],
        "images": [ProductImageInput(source_url="https://example.com/image.jpg", filename_base="badestol")],
    }
    data.update(overrides)
    return ProductDraft(**data)


def test_build_specs_table_preserves_spec_order():
    table = build_specs_table([SpecRow(name="HMI-nr.", value="43651"), SpecRow(name="Farve", value="Hvid")])

    assert table == '<table class="prodinfotable"><tbody><tr><td>HMI-nr.</td><td>43651</td></tr><tr><td>Farve</td><td>Hvid</td></tr></tbody></table>'


def test_build_product_xml_maps_required_fields():
    settings = Settings(data_dir="data")
    draft = make_draft()
    xml_text = build_product_xml(
        draft,
        [
            MediaReference(public_url="/images/products/badestol.jpg", alt_text="Badestol"),
            MediaReference(public_url="/images/products/badestol-side.jpg", alt_text="Badestol fra siden"),
        ],
        settings,
    )
    root = ET.fromstring(xml_text)
    product = root.find("ELEMENTS/PRODUCT")

    assert root.tag == "PRODUCT_EXPORT"
    assert root.attrib["type"] == "PRODUCTS"
    assert product.findtext("GENERAL/PROD_NUM") == "302040"
    assert product.findtext("GENERAL/LANGUAGE_ID") == "26"
    assert product.findtext("GENERAL/PROD_MIN_BUY") == "1"
    assert product.findtext("GENERAL/PROD_PHOTO_URL") == "/images/products/badestol.jpg"
    assert product.findtext("GENERAL/PROD_PICTURE_ALT_TEXT") == "Badestol"
    assert product.findtext("ADVANCED/PROD_UNIQUE_URL_NAME") == "badestol-med-ryg"
    assert product.findtext("DESCRIPTION/PROD_SEARCHWORD") == "badestol, hmi"
    assert product.findtext("DESCRIPTION/META_DESCRIPTION") == "Meta description"
    assert product.findtext("DESCRIPTION/TITLE") == "Badestol titel"
    assert product.find("PRODUCT_CATEGORIES/PROD_CAT_ID").attrib["priority"] == "1"
    assert product.findtext("PRICES/PRICE/UNIT_PRICE") == "149,00"
    assert product.findtext("PRODUCT_MEDIA/MEDIA/MEDIA_URL") == "/images/products/badestol-side.jpg"


def test_build_product_xml_does_not_duplicate_primary_image_in_product_media():
    settings = Settings(data_dir="data")
    xml_text = build_product_xml(
        make_draft(),
        [MediaReference(public_url="/images/products/badestol.jpg", alt_text="Badestol")],
        settings,
    )
    root = ET.fromstring(xml_text)

    assert root.findtext("ELEMENTS/PRODUCT/GENERAL/PROD_PHOTO_URL") == "/images/products/badestol.jpg"
    assert root.findall("ELEMENTS/PRODUCT/PRODUCT_MEDIA/MEDIA") == []


def test_build_product_xml_omits_desc_long_2_when_specs_are_empty():
    settings = Settings(data_dir="data")
    draft = make_draft(specs=[])
    xml_text = build_product_xml(draft, [MediaReference(public_url="/images/products/badestol.jpg")], settings)
    root = ET.fromstring(xml_text)

    assert root.find("ELEMENTS/PRODUCT/DESCRIPTION/DESC_LONG_2") is None


@pytest.mark.parametrize("pdf_count", [0, 1, 2, 3, 4])
def test_build_product_xml_maps_first_three_pdfs_to_local_urls(pdf_count):
    draft = make_draft(pdfs=[
        ProductPDF(source_url=f"https://supplier.example/manual-{index}.pdf", label=f"Manual & test {index}")
        for index in range(pdf_count)
    ])
    settings = Settings(_env_file=None, pdf_public_url_prefix="/files/manuals/")

    root = ET.fromstring(build_product_xml(draft, [], settings))
    general = root.find("ELEMENTS/PRODUCT/GENERAL")

    for index in range(1, 4):
        suffix = "" if index == 1 else f"_{index}"
        if index <= pdf_count:
            assert general.findtext(f"PROD_PDF_URL{suffix}") == f"/files/manuals/302040-pdf-{index}.pdf"
            assert general.findtext(f"PROD_PDF_URL_TEXT{suffix}") == f"Manual & test {index - 1}"
        else:
            assert general.find(f"PROD_PDF_URL{suffix}") is None
            assert general.find(f"PROD_PDF_URL_TEXT{suffix}") is None
    assert general.find("PROD_PDF_URL_4") is None
    assert general.find("PROD_PDF_URL_TEXT_4") is None
