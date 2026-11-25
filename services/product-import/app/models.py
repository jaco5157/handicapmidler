from __future__ import annotations

import re

from pydantic import BaseModel, Field, ValidationInfo, field_validator, model_validator

from app.utils import normalize_filename_base, normalize_price


REQUIRED_FIELD_LABELS = {
    "product_name": "Titel",
    "product_number": "Produktnummer",
    "price": "Pris",
    "category_id": "Produktkategori",
    "title_tag": "Sidetitel",
    "meta_description": "Metabeskrivelse",
    "meta_keywords": "Metanøgleord",
}


class ScrapeRequest(BaseModel):
    url: str

    @field_validator("url")
    @classmethod
    def validate_url(cls, value: str) -> str:
        value = value.strip()
        if not value.startswith(("http://", "https://")):
            raise ValueError("En leverandør-URL skal begynde med http:// eller https://")
        return value


class ScrapedImage(BaseModel):
    source_url: str
    filename_base: str
    alt_text: str = ""
    enabled: bool = True


class ProductPDF(BaseModel):
    source_url: str
    label: str = ""

    @field_validator("source_url", "label", mode="before")
    @classmethod
    def strip_string(cls, value: object) -> str:
        return str(value or "").strip()

    @field_validator("source_url")
    @classmethod
    def validate_url(cls, value: str) -> str:
        if not value.startswith(("http://", "https://")):
            raise ValueError("PDF-URL'er skal begynde med http:// eller https://")
        return value


class ScrapedProduct(BaseModel):
    source_url: str
    product_name: str = ""
    hmi_number: str | None = None
    product_number: str | None = None
    images: list[ScrapedImage] = Field(default_factory=list)
    pdfs: list[ProductPDF] = Field(default_factory=list)


class SpecRow(BaseModel):
    name: str = ""
    value: str = ""

    @field_validator("name", "value", mode="before")
    @classmethod
    def strip_optional_string(cls, value: object) -> str:
        return str(value or "").strip()

    @property
    def has_content(self) -> bool:
        return bool(self.name or self.value)


class ProductImageInput(BaseModel):
    source_url: str
    filename_base: str
    alt_text: str = ""
    enabled: bool = True
    is_primary: bool = False

    @field_validator("source_url", "filename_base", "alt_text", mode="before")
    @classmethod
    def strip_string(cls, value: object) -> str:
        return str(value or "").strip()


class ProductDraft(BaseModel):
    source_url: str | None = None
    product_name: str
    product_number: str
    price: str
    category_id: str
    title_tag: str
    custom_product_url: str | None = Field(default=None, max_length=255)
    meta_description: str
    meta_keywords: str
    short_description: str = ""
    long_description: str = ""
    specs: list[SpecRow] = Field(default_factory=list)
    images: list[ProductImageInput] = Field(default_factory=list)
    pdfs: list[ProductPDF] = Field(default_factory=list)

    @field_validator(
        "product_name",
        "product_number",
        "price",
        "category_id",
        "title_tag",
        "meta_description",
        "meta_keywords",
        mode="before",
    )
    @classmethod
    def strip_required_strings(cls, value: object, info: ValidationInfo) -> str:
        stripped = str(value or "").strip()
        if not stripped:
            raise ValueError(f"{REQUIRED_FIELD_LABELS[info.field_name]} er påkrævet")
        return stripped

    @field_validator(
        "source_url",
        "custom_product_url",
        mode="before",
    )
    @classmethod
    def strip_optional_strings(cls, value: object) -> str | None:
        if value is None:
            return None
        stripped = str(value).strip()
        return stripped or None

    @field_validator("short_description", "long_description", mode="before")
    @classmethod
    def strip_descriptions(cls, value: object) -> str:
        return str(value or "").strip()

    @model_validator(mode="after")
    def validate_product(self) -> "ProductDraft":
        if not re.fullmatch(r"[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*", self.product_number):
            raise ValueError("Produktnummer må kun indeholde bogstaver, tal og bindestreger")

        if not self.category_id.isdigit():
            raise ValueError("Kategori-ID må kun indeholde tal")

        self.price = normalize_price(self.price)

        enabled_images = [image for image in self.images if image.enabled]
        if not enabled_images:
            raise ValueError("Mindst ét billede skal være valgt")

        primary_images = [image for image in enabled_images if image.is_primary]
        if len(primary_images) > 1:
            raise ValueError("Kun ét valgt billede kan være det primære billede")

        filename_bases = [normalize_filename_base(image.filename_base) for image in enabled_images]
        if len(filename_bases) != len(set(filename_bases)):
            raise ValueError("Billedfilnavne skal være unikke")

        for image in enabled_images:
            if not image.source_url.startswith(("http://", "https://")):
                raise ValueError("URL'er til valgte billeder skal begynde med http:// eller https://")
            if not image.filename_base:
                raise ValueError("Valgte billeder skal have et filnavn")

        return self

    @property
    def non_empty_specs(self) -> list[SpecRow]:
        return [row for row in self.specs if row.has_content]

    @property
    def enabled_images(self) -> list[ProductImageInput]:
        enabled_images = [image for image in self.images if image.enabled]
        return sorted(enabled_images, key=lambda image: not image.is_primary)


class MediaReference(BaseModel):
    public_url: str
    alt_text: str = ""
