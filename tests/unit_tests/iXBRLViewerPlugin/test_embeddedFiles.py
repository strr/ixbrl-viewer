import base64
import hashlib
import io
import zipfile
from unittest.mock import Mock
from urllib.parse import quote_from_bytes

from lxml import etree

from iXBRLViewerPlugin.embeddedFiles import EmbeddedFiles, externaliseCSS, externaliseDocument
from iXBRLViewerPlugin.iXBRLViewer import iXBRLViewer, iXBRLViewerFile

PNG = b"\x89PNG\r\n\x1a\nnot really an image"
PNG_NAME = f"{hashlib.sha256(PNG).hexdigest()}.png"
PNG_URI = "data:image/png;base64," + base64.b64encode(PNG).decode()

SVG = b'<svg xmlns="http://www.w3.org/2000/svg"><rect width="1" height="1"/></svg>'
SVG_NAME = f"{hashlib.sha256(SVG).hexdigest()}.svg"

FONT = b"\x00\x01\x00\x00 a font"
FONT_NAME = f"{hashlib.sha256(FONT).hexdigest()}.ttf"
FONT_URI = "data:application/x-font-ttf;base64," + base64.b64encode(FONT).decode()

WOFF = b"wOFF a woff font"
WOFF_NAME = f"{hashlib.sha256(WOFF).hexdigest()}.woff"
WOFF_URI = "data:font/woff;base64," + base64.b64encode(WOFF).decode()


def html(body, head=""):
    return etree.ElementTree(etree.fromstring(
        f'<html xmlns="http://www.w3.org/1999/xhtml"><head>{head}</head><body>{body}</body></html>'
    ))


def xhtml(doc):
    return etree.tostring(doc).decode()


class TestExternalise:

    def test_base64_image(self):
        store = EmbeddedFiles()
        assert store.externalise(PNG_URI) == PNG_NAME
        assert store.files == {PNG_NAME: PNG}

    def test_base64_with_whitespace_and_parameters(self):
        b64 = base64.b64encode(PNG).decode()
        uri = f" DATA:Image/PNG;name=x.png;base64,{b64[:8]}\n  {b64[8:]} "
        assert EmbeddedFiles().externalise(uri) == PNG_NAME

    def test_percent_encoded_svg(self):
        uri = "data:image/svg+xml;charset=utf-8," + quote_from_bytes(SVG)
        store = EmbeddedFiles()
        assert store.externalise(uri) == SVG_NAME
        assert store.files == {SVG_NAME: SVG}

    def test_fonts(self):
        store = EmbeddedFiles()
        assert store.externalise(FONT_URI) == FONT_NAME
        assert store.externalise(WOFF_URI) == WOFF_NAME

    def test_other_font_types(self):
        store = EmbeddedFiles()
        for mediaType, extension in [
            ("application/ttf", "ttf"),
            ("application/font-eot", "eot"),
            ("application/vnd.ms-fontobject", "eot"),
        ]:
            assert store.externalise(f"data:{mediaType};base64," + base64.b64encode(FONT).decode()) == f"{hashlib.sha256(FONT).hexdigest()}.{extension}"

    def test_other_uris_are_left(self):
        store = EmbeddedFiles()
        assert store.externalise("https://example.com/a,b.png") is None
        assert store.externalise("image.png") is None
        assert store.externalise("data:image/png;base64") is None
        assert store.files == {}

    def test_unknown_type_is_left(self):
        store = EmbeddedFiles()
        assert store.externalise("data:application/pdf;base64,AAAA") is None
        assert store.externalise("data:,plain text") is None
        assert store.files == {}

    def test_bad_base64_is_left(self):
        store = EmbeddedFiles()
        assert store.externalise("data:image/png;base64,not*base64!") is None
        assert store.files == {}

    def test_same_content_is_stored_once(self):
        store = EmbeddedFiles()
        base64SVG = "data:image/svg+xml;base64," + base64.b64encode(SVG).decode()
        encodedSVG = "data:image/svg+xml," + quote_from_bytes(SVG)
        assert store.externalise(base64SVG) == store.externalise(encodedSVG) == SVG_NAME
        assert store.files == {SVG_NAME: SVG}
        assert store.replaced == 2


class TestExternaliseCSS:

    def check(self, css, expected):
        store = EmbeddedFiles()
        assert externaliseCSS(css, store) == expected
        return store

    def test_unquoted_url(self):
        self.check(f"background: url({PNG_URI}) no-repeat", f"background: url({PNG_NAME}) no-repeat")

    def test_quoted_urls(self):
        self.check(f"background: url('{PNG_URI}')", f"background: url({PNG_NAME})")
        self.check(f'background: url("{PNG_URI}")', f"background: url({PNG_NAME})")

    def test_upper_case_and_whitespace(self):
        self.check(f"background: URL(  {PNG_URI}  )", f"background: url({PNG_NAME})")
        self.check(f"background: url(  '{PNG_URI}'  )", f"background: url({PNG_NAME})")

    def test_font_face_and_media_rules(self):
        css = (
            f"@font-face {{ font-family: F1; src: url({FONT_URI}) format('truetype'); }}"
            f"@media print {{ .a {{ src: url('{WOFF_URI}') }} }}"
        )
        expected = (
            f'@font-face {{ font-family: F1; src: url({FONT_NAME}) format("truetype"); }}'
            f"@media print {{ .a {{ src: url({WOFF_NAME}) }} }}"
        )
        store = self.check(css, expected)
        assert set(store.files) == {FONT_NAME, WOFF_NAME}

    def test_other_urls_and_css_are_left(self):
        css = f".a {{ background: url(other.png) }} .b {{ background: url({PNG_URI}) }}"
        self.check(css, f".a {{ background: url(other.png) }} .b {{ background: url({PNG_NAME}) }}")

    def test_comments_and_strings_are_not_urls(self):
        css = f'/* url({PNG_URI}) */ .a:after {{ content: "url({PNG_URI})" }}'
        self.check(css, None)

    def test_css_without_data_uris_is_not_parsed(self):
        self.check(".a:after { content: '' }", None)


class TestExternaliseDocument:

    def test_attributes_and_styles(self):
        doc = html(
            f'<img src="{PNG_URI}"/>'
            f'<div style="background: url(\'{PNG_URI}\')">x</div>'
            f'<a href="{PNG_URI}">whole value</a>'
            f'<span title="see {PNG_URI}">not the whole value</span>'
            f'<img src="data:application/pdf;base64,AAAA"/>',
            head=f"<style>@font-face {{ src: url({FONT_URI}) }}</style>",
        )
        store = EmbeddedFiles()
        assert externaliseDocument(doc, store) == 4

        root = doc.getroot()
        ns = {"h": "http://www.w3.org/1999/xhtml"}
        imgs = root.findall(".//h:img", ns)
        assert imgs[0].get("src") == PNG_NAME
        assert imgs[1].get("src") == "data:application/pdf;base64,AAAA"
        assert root.find(".//h:div", ns).get("style") == f"background: url({PNG_NAME})"
        assert root.find(".//h:a", ns).get("href") == PNG_NAME
        assert root.find(".//h:span", ns).get("title") == f"see {PNG_URI}"
        assert root.find(".//h:style", ns).text == f"@font-face {{ src: url({FONT_NAME}) }}"
        assert store.files == {PNG_NAME: PNG, FONT_NAME: FONT}


class TestSave:

    def viewer(self, extract):
        iv = iXBRLViewer(Mock())
        iv.addFile(iXBRLViewerFile("a.xhtml", html(f'<img src="{PNG_URI}"/><p style="background: url({PNG_URI})">x</p>')))
        iv.addFile(iXBRLViewerFile("b.xhtml", html(f'<img src="{PNG_URI}"/><img src="{WOFF_URI}"/>')))
        iv.extractEmbeddedFiles = extract
        return iv

    def test_directory(self, tmp_path):
        self.viewer(True).save(str(tmp_path))

        assert sorted(p.name for p in tmp_path.iterdir()) == sorted(["a.xhtml", "b.xhtml", PNG_NAME, WOFF_NAME])
        assert (tmp_path / PNG_NAME).read_bytes() == PNG
        assert (tmp_path / WOFF_NAME).read_bytes() == WOFF
        for name in ("a.xhtml", "b.xhtml"):
            text = (tmp_path / name).read_text()
            assert "data:" not in text
            assert PNG_NAME in text

    def test_zip(self, tmp_path):
        out = io.BytesIO()
        self.viewer(True).save(out)

        with zipfile.ZipFile(out) as z:
            assert sorted(z.namelist()) == sorted(["a.xhtml", "b.xhtml", PNG_NAME, WOFF_NAME])
            assert z.read(PNG_NAME) == PNG
            assert b"data:" not in z.read("a.xhtml")

    def test_single_file(self, tmp_path):
        iv = iXBRLViewer(Mock())
        iv.addFile(iXBRLViewerFile("a.xhtml", html(f'<img src="{PNG_URI}"/>')))
        iv.extractEmbeddedFiles = True
        iv.save(str(tmp_path / "viewer.html"))

        assert sorted(p.name for p in tmp_path.iterdir()) == sorted(["viewer.html", PNG_NAME])
        assert f'src="{PNG_NAME}"' in (tmp_path / "viewer.html").read_text()

    def test_off_by_default_leaves_output_unchanged(self, tmp_path):
        iv = self.viewer(False)
        expected = {f.filename: xhtml(f.xmlDocument) for f in iv.files}
        iv.save(str(tmp_path))

        assert sorted(p.name for p in tmp_path.iterdir()) == ["a.xhtml", "b.xhtml"]
        assert PNG_URI in (tmp_path / "a.xhtml").read_text()
        assert {f.filename: xhtml(f.xmlDocument) for f in iv.files} == expected
