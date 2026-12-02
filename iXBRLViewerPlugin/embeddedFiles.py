# See COPYRIGHT.md for copyright information

"""
Move images and fonts embedded in a document as data: URIs out to separate
files, named by the SHA-256 of their content, so that each is written once
however many times it is used.

Large reports often embed every image and font as base64, which can make up
most of the document's size.  Served as separate files, they are smaller (no
base64), load in parallel with the document and are cached separately.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
from dataclasses import dataclass
from typing import Any
from urllib.parse import unquote_to_bytes

import tinycss2
import tinycss2.ast
from lxml import etree

MEDIA_TYPE_EXTENSIONS = {
    "application/font-eot": "eot",
    "application/font-woff": "woff",
    "application/ttf": "ttf",
    "application/vnd.ms-fontobject": "eot",
    "application/x-font-opentype": "otf",
    "application/x-font-truetype": "ttf",
    "application/x-font-ttf": "ttf",
    "application/x-font-woff": "woff",
    "font/otf": "otf",
    "font/truetype": "ttf",
    "font/ttf": "ttf",
    "font/woff": "woff",
    "font/woff2": "woff2",
    "image/bmp": "bmp",
    "image/gif": "gif",
    "image/jpeg": "jpg",
    "image/jpg": "jpg",
    "image/png": "png",
    "image/svg+xml": "svg",
    "image/webp": "webp",
}


@dataclass(frozen=True)
class DataURI:
    """
    A data: URI (RFC 2397), split into its parts but not yet decoded.
    """
    mediaType: str
    isBase64: bool
    payload: str

    @classmethod
    def parse(cls, uri: str) -> DataURI | None:
        """
        The parts of a data: URI, or None if it is not one.
        """
        scheme, colon, rest = uri.strip().partition(":")
        header, comma, payload = rest.partition(",")
        if not (colon and comma) or scheme.lower() != "data":
            return None
        mediaType, *params = (p.strip().lower() for p in header.split(";"))
        return cls(mediaType, "base64" in params, payload)

    def decode(self) -> bytes | None:
        """
        The content, or None if the payload is not valid base64.
        """
        if not self.isBase64:
            return unquote_to_bytes(self.payload)
        try:
            return base64.b64decode("".join(self.payload.split()), validate=True)
        except binascii.Error:
            return None


class EmbeddedFiles:
    """
    The files moved out of one viewer's documents, by filename.
    """

    def __init__(self) -> None:
        self.files: dict[str, bytes] = {}
        self.replaced = 0

    def externalise(self, uri: str) -> str | None:
        """
        Store the content of a data: URI with a known image or font media
        type, and return the filename to refer to it by.  Returns None,
        leaving the URI where it is, for anything else: another kind of URI,
        another media type, or a payload that cannot be decoded.
        """
        dataURI = DataURI.parse(uri)
        if dataURI is None or (extension := MEDIA_TYPE_EXTENSIONS.get(dataURI.mediaType)) is None:
            return None
        if (data := dataURI.decode()) is None:
            return None
        filename = f"{hashlib.sha256(data).hexdigest()}.{extension}"
        self.files.setdefault(filename, data)
        self.replaced += 1
        return filename

    @property
    def totalSize(self) -> int:
        return sum(len(data) for data in self.files.values())


def _urlOf(node: Any) -> str | None:
    """
    The URL of a tinycss2 node if it is a url() value, unquoted (a url
    token) or quoted (a url function with a single string argument).
    """
    match node:
        case tinycss2.ast.URLToken():
            return str(node.value)
        case tinycss2.ast.FunctionBlock(lower_name="url"):
            match [a for a in node.arguments if a.type not in ("whitespace", "comment")]:
                case [tinycss2.ast.StringToken() as string]:
                    return str(string.value)
    return None


def _externaliseNodes(nodes: list[Any], store: EmbeddedFiles) -> bool:
    """
    Replace url() values holding data: URIs in a list of tinycss2 nodes, in
    place, looking into blocks and function arguments.  Returns whether any
    were replaced.
    """
    changed = False
    for i, node in enumerate(nodes):
        if (url := _urlOf(node)) is not None:
            if (filename := store.externalise(url)) is not None:
                # Our filenames are hex digits and an extension, so need no quoting
                nodes[i] = tinycss2.ast.URLToken(node.source_line, node.source_column, filename, f"url({filename})")
                changed = True
        else:
            match node:
                case tinycss2.ast.FunctionBlock():
                    changed |= _externaliseNodes(node.arguments, store)
                case tinycss2.ast.ParenthesesBlock() | tinycss2.ast.SquareBracketsBlock() | tinycss2.ast.CurlyBracketsBlock():
                    changed |= _externaliseNodes(node.content, store)
    return changed


def externaliseCSS(css: str, store: EmbeddedFiles) -> str | None:
    """
    Return the CSS (a stylesheet, or the declarations of a style attribute)
    with data: URIs in url() values replaced by filenames, or None if there
    were none to replace.  CSS with a replacement is re-serialized, which
    writes quoted strings with double quotes; CSS without one is untouched.
    """
    if "data:" not in css.lower():
        return None
    nodes = tinycss2.parse_component_value_list(css, skip_comments=False)
    if not _externaliseNodes(nodes, store):
        return None
    return str(tinycss2.serialize(nodes))


def externaliseDocument(doc: etree._ElementTree[etree._Element], store: EmbeddedFiles) -> int:
    """
    Replace the data: URIs of images and fonts in a document with the names
    of files in the store: whole attribute values (e.g. img/@src), and url()
    values in style attributes and style elements.  Returns the number of
    URIs replaced.
    """
    before = store.replaced
    for e in doc.getroot().iter(etree.Element):
        for name, value in e.attrib.items():
            replacement = externaliseCSS(value, store) if name == "style" else store.externalise(value)
            if replacement is not None:
                e.set(name, replacement)
        if etree.QName(e).localname == "style" and e.text is not None:
            if (css := externaliseCSS(e.text, store)) is not None:
                e.text = css
    return store.replaced - before
