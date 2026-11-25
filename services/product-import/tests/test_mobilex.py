from unittest.mock import MagicMock, call

import pytest
import requests

from app.config import Settings
from app.scraper import mobilex
from app.scraper.mobilex import MobilexScrapeError, scrape_mobilex_product_page


PRODUCT_URL = "https://mobilex.dk/products/badestol/"
PAGE_HTML = """
<html>
  <script>
    function showFullScreen() {
      $.ajax({url: '/async.asp?guid=abc&type=1&method=FullScreen'});
    }
  </script>
  <div id="preview"><img data-src="/medias/preview_480x600px.jpg"></div>
  <div class="description">
    <h1>Badestol</h1>
    <div class="hmino">HMI Nr. 43651</div>
    <div class="productcode">Varenr.: DF-240</div>
  </div>
</html>
"""
FULLSCREEN_HTML = """
<div class="slick">
  <img src="/medias/badestol_800x1000px.jpg">
  <img src="https://cdn.mobilex.dk/medias/badestol-side_800x1000px.jpg">
</div>
"""


def _response(text: str) -> MagicMock:
    response = MagicMock(text=text)
    response.raise_for_status.return_value = None
    return response


def test_scrape_fetches_product_and_fullscreen_images(monkeypatch):
    session = MagicMock()
    session.get.side_effect = [_response(PAGE_HTML), _response(FULLSCREEN_HTML)]
    monkeypatch.setattr(mobilex, "_session", session)

    product = scrape_mobilex_product_page(
      PRODUCT_URL,
      Settings(request_timeout_seconds=7, selenium_timeout_seconds=1),
    )

    assert product.product_name == "Badestol"
    assert product.product_number == "DF-240"
    assert product.hmi_number == "43651"
    assert [image.source_url for image in product.images] == [
        "https://mobilex.dk/medias/badestol_800x1000px.jpg",
        "https://cdn.mobilex.dk/medias/badestol-side_800x1000px.jpg",
    ]
    assert [image.filename_base for image in product.images] == [
      "badestol-df-240",
      "badestol-side-df-240",
    ]
    assert session.get.call_args_list == [
      call(PRODUCT_URL, timeout=(7, 7)),
      call("https://mobilex.dk/async.asp?guid=abc&type=1&method=FullScreen", timeout=(7, 7)),
    ]


def test_scrape_uses_preview_image_when_fullscreen_endpoint_is_absent(monkeypatch):
    session = MagicMock()
    session.get.return_value = _response(PAGE_HTML.replace("method=FullScreen", "method=Other"))
    monkeypatch.setattr(mobilex, "_session", session)

    product = scrape_mobilex_product_page(PRODUCT_URL, Settings())

    assert [image.source_url for image in product.images] == [
        "https://mobilex.dk/medias/preview_480x600px.jpg"
    ]


def test_scrape_wraps_network_errors(monkeypatch):
    session = MagicMock()
    session.get.side_effect = requests.Timeout("read timed out")
    monkeypatch.setattr(mobilex, "_session", session)

    with pytest.raises(MobilexScrapeError, match="Mobilex-produktsiden kunne ikke hentes"):
        scrape_mobilex_product_page(PRODUCT_URL, Settings())


@pytest.mark.parametrize("failure_stage", [None, "page", "fullscreen"])
def test_scrape_clears_cookies_after_request_pair(monkeypatch, failure_stage):
    session = MagicMock()
    session.cookies = requests.cookies.RequestsCookieJar()

    def get_response(url, **kwargs):
      if url == PRODUCT_URL:
        assert not session.cookies
        session.cookies.set("supplier-session", "test-session")
        if failure_stage == "page":
          raise requests.Timeout("page timed out")
        return _response(PAGE_HTML)

      assert session.cookies.get("supplier-session") == "test-session"
      session.cookies.set("fullscreen-session", "test-fullscreen")
      if failure_stage == "fullscreen":
        raise requests.Timeout("fullscreen timed out")
      return _response(FULLSCREEN_HTML)

    session.get.side_effect = get_response
    monkeypatch.setattr(mobilex, "_session", session)

    for attempt in range(2):
      if failure_stage:
        with pytest.raises(MobilexScrapeError, match="timed out"):
          scrape_mobilex_product_page(PRODUCT_URL, Settings())
      else:
        product = scrape_mobilex_product_page(PRODUCT_URL, Settings())
        assert len(product.images) == 2
      assert not session.cookies


@pytest.mark.parametrize("section_attribute", ['class="specs"', 'id="specs"'])
@pytest.mark.parametrize("pdf_count", [0, 1, 3, 4])
def test_scrape_collects_first_three_specs_pdfs(monkeypatch, section_attribute, pdf_count):
  links = [
    ("/files/manual.pdf?download=1", "Brugsanvisning"),
    ("https://cdn.mobilex.dk/files/certificate.PDF", "CE & test"),
    ("../../files/datasheet.pdf", "Datablad"),
    ("/files/extra.pdf", "Ekstra"),
  ]
  specs_html = f'<div {section_attribute}>'
  specs_html += '<a href="/files/photo.jpg">Photo</a>'
  specs_html += "".join(
    f'<a href="{source_url}"><span>{label}</span></a>'
    for source_url, label in links[:pdf_count]
  )
  specs_html += '</div><a href="/files/unrelated.pdf">Unrelated</a>'
  session = MagicMock()
  session.get.side_effect = [
    _response(PAGE_HTML.replace("</html>", specs_html + "</html>")),
    _response(FULLSCREEN_HTML),
  ]
  monkeypatch.setattr(mobilex, "_session", session)

  product = scrape_mobilex_product_page(PRODUCT_URL, Settings())

  expected_urls = [
    "https://mobilex.dk/files/manual.pdf?download=1",
    "https://cdn.mobilex.dk/files/certificate.PDF",
    "https://mobilex.dk/files/datasheet.pdf",
  ]
  assert [pdf.source_url for pdf in product.pdfs] == expected_urls[:pdf_count]
  assert [pdf.label for pdf in product.pdfs] == [label for _, label in links[:3]][:pdf_count]


def test_scrape_uses_specs_row_label_instead_of_link_title(monkeypatch):
  specs_html = """
  <section class="specs bg-white"><table class="specs"><tbody>
    <tr><td><label>Brochure</label></td>
      <td><a href="/files/brochure.pdf">Brochure rollatorer</a></td></tr>
    <tr><td><label>Brugervejledning</label></td>
      <td><a href="/files/manual.pdf">Impala Brugervejledning</a></td></tr>
    <tr><td><label>CE konformitetserklæring</label></td>
      <td><a href="/files/ce.pdf">CE Impala Rollator (312060-62)</a></td></tr>
    <tr><td><label>Ekstra</label></td>
      <td><a href="/files/extra.pdf">Extra download</a></td></tr>
  </tbody></table></section>
  """
  session = MagicMock()
  session.get.side_effect = [
    _response(PAGE_HTML.replace("</html>", specs_html + "</html>")),
    _response(FULLSCREEN_HTML),
  ]
  monkeypatch.setattr(mobilex, "_session", session)

  product = scrape_mobilex_product_page(PRODUCT_URL, Settings())

  assert [pdf.label for pdf in product.pdfs] == ["Brochure", "Brugervejledning", "CE konformitetserklæring"]
  assert [pdf.source_url for pdf in product.pdfs] == [
    "https://mobilex.dk/files/brochure.pdf",
    "https://mobilex.dk/files/manual.pdf",
    "https://mobilex.dk/files/ce.pdf",
  ]
