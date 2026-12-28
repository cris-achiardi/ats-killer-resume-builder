"""Checks for untrusted YAML. Run from build/: python -m unittest"""

import copy
import tempfile
import unittest
from pathlib import Path

import yaml

import build

EXAMPLE = yaml.safe_load(build.EXAMPLE_PATH.read_text(encoding="utf-8"))
MARKUP = '<img src="x">'


def with_markup(value, key=None):
    """Append markup to every string except shipped text, URLs and icon keys."""
    if isinstance(value, dict):
        return {k: with_markup(v, k) for k, v in value.items()}
    if isinstance(value, list):
        return [with_markup(v) for v in value]
    return value if key in ("url", "icon") else value + MARKUP


def shipped(text):
    data = copy.deepcopy(EXAMPLE)
    data["shipped"] = [{"category": "c", "entries": [{"text": text}]}]
    html = build.render_html(data)
    return html.rsplit("<li>", 1)[1].split("</li>")[0].strip()


def pdf(body):
    with tempfile.TemporaryDirectory() as tmp:
        source, target = Path(tmp, "in.html"), Path(tmp, "out.pdf")
        secret = Path(tmp, "secret.txt")
        secret.write_text("secret")
        source.write_text(body.replace("SECRET", secret.as_uri()), encoding="utf-8")
        build.generate_pdf(source, target)
        return target.read_bytes()


class YamlMarkup(unittest.TestCase):
    def test_markup_outside_shipped_text_is_literal(self):
        data = with_markup({k: v for k, v in EXAMPLE.items() if k != "shipped"})
        data["shipped"] = [{"category": "c" + MARKUP, "entries": []}]
        html = build.render_html(data)
        self.assertNotIn("<img", html)
        self.assertIn("&lt;img", html)

    def test_url_cannot_break_out_of_the_attribute(self):
        data = copy.deepcopy(EXAMPLE)
        data["talks"][0]["url"] = '"><img src="x">'
        data["contact"][0]["entries"][0]["url"] = '"><img src="x">'
        self.assertNotIn("<img", build.render_html(data))

    def test_shipped_text_drops_tags_and_attributes(self):
        self.assertEqual(
            shipped('<img src="x"><a rel="attachment" onclick="x" href="https://e.com">a</a><b>b</b>'),
            '<a href="https://e.com">a</a>b',
        )

    def test_shipped_text_drops_other_link_schemes(self):
        for href in ("file:///etc/passwd", "javascript:x", "data:text/html,x", "secret.txt", "//host/x"):
            with self.subTest(href):
                self.assertEqual(shipped(f'<a href="{href}">a</a>'), "<a>a</a>")

    def test_shipped_text_keeps_allowed_markup(self):
        # Positive control: also passes without the sanitiser.
        for text in ('<a href="https://e.com">a</a>', '<a href="mailto:a@e.com">a</a>', "<em>a</em> <strong>b</strong>"):
            with self.subTest(text):
                self.assertEqual(shipped(text), text)
        self.assertIn(shipped("a &mdash; b"), ("a — b", "a &mdash; b"))


class PdfAssets(unittest.TestCase):
    def test_local_file_is_not_attached(self):
        self.assertNotIn(b"/EmbeddedFile", pdf('<a rel="attachment" href="SECRET">a</a>'))

    def test_only_assets_and_fonts_are_allowed(self):
        css = build.CSS_PATH.as_uri()
        for url in (
            build.EXAMPLE_PATH.as_uri(),
            css.replace("css/resume.css", "css/../resume.example.yaml"),
            css.replace("css/resume.css", "css/%2e%2e/resume.example.yaml"),
            css.replace("file:///", "file://host/"),
            css.replace("file:///", "file:////host/"),
            "http://fonts.googleapis.com/css2",
            "https://fonts.googleapis.com.evil.example/",
            "https://fonts.googleapis.com@evil.example/",
            "https://example.com/",
            "data:text/css,x",
        ):
            with self.subTest(url), self.assertRaises(ValueError):
                build.check_asset_url(url)
        for url in (css, (build.ICONS_DIR / "web.svg").as_uri(), "https://fonts.gstatic.com/s/x.ttf"):
            with self.subTest(url):
                self.assertTrue(build.check_asset_url(url))


if __name__ == "__main__":
    unittest.main()
