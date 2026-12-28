#!/usr/bin/env python3
"""Resume builder: resume.yaml -> Jinja2 -> HTML -> WeasyPrint -> PDF."""

import os
import platform
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import url2pathname

import nh3
import yaml
from jinja2 import Environment, FileSystemLoader
from markupsafe import Markup

# macOS WeasyPrint library path workaround
if platform.system() == "Darwin":
    brew_lib = "/opt/homebrew/lib"
    if os.path.isdir(brew_lib):
        os.environ.setdefault("DYLD_FALLBACK_LIBRARY_PATH", brew_lib)

SCRIPT_DIR = Path(__file__).parent
PROJECT_ROOT = SCRIPT_DIR.parent
OUTPUT_DIR = SCRIPT_DIR / "output"
CSS_PATH = SCRIPT_DIR / "css" / "resume.css"
TEMPLATE_DIR = SCRIPT_DIR / "templates"
ICONS_DIR = PROJECT_ROOT / "icons"
EXAMPLE_PATH = SCRIPT_DIR / "resume.example.yaml"

ICON_MAP = {
    "email": "mail.svg",
    "linkedin": "linkedin.svg",
    "location": "location_on.svg",
    "web": "web.svg",
    "github": "github.svg",
    "medium": "medium.svg",
}

# The only places the PDF step may load files from: local assets referenced by
# the stylesheet, and the hosts behind its Google Fonts import.
ASSET_DIRS = (CSS_PATH.parent, ICONS_DIR)
FONT_HOSTS = {"fonts.googleapis.com", "fonts.gstatic.com"}


def load_resume_data() -> dict:
    """Load resume.yaml, pointing at the example file if it is missing."""
    resume_path = SCRIPT_DIR / "resume.yaml"
    if not resume_path.exists():
        raise SystemExit(
            f"No resume.yaml found at {resume_path}.\n"
            f"Copy the example to get started:\n\n"
            f"    cp {EXAMPLE_PATH.name} resume.yaml\n"
        )
    with open(resume_path, encoding="utf-8") as f:
        return yaml.safe_load(f)


def load_icons() -> dict:
    """Load SVG icons from icons/ directory."""
    icons = {}
    for key, filename in ICON_MAP.items():
        path = ICONS_DIR / filename
        if path.exists():
            icons[key] = path.read_text(encoding="utf-8").strip()
    return icons


def inline_html(text) -> Markup:
    """Keep links and emphasis in a YAML value, drop every other tag."""
    return Markup(
        nh3.clean(
            str(text),
            tags={"a", "em", "strong"},
            attributes={"a": {"href"}},
            url_schemes={"http", "https", "mailto"},
            url_relative="deny",
            link_rel=None,
        )
    )


def render_html(data: dict) -> str:
    """Render resume data through Jinja2 template."""
    env = Environment(
        loader=FileSystemLoader(str(TEMPLATE_DIR)),
        autoescape=True,
    )
    env.filters["inline_html"] = inline_html
    template = env.get_template("resume.html.j2")
    icons = load_icons()
    return template.render(
        resume=data,
        icons=icons,
        css_path=CSS_PATH.resolve().as_uri(),
    )


def check_asset_url(url: str) -> str:
    """Return the URL to load for a project asset or font, or raise ValueError."""
    parts = urlsplit(url)
    if parts.scheme == "https" and parts.netloc in FONT_HOSTS:
        return url
    if parts.scheme == "file" and not parts.netloc:
        # Compare the plain path first: resolving a network path contacts it.
        path = Path(os.path.abspath(url2pathname(parts.path)))
        if any(path.is_relative_to(d.absolute()) for d in ASSET_DIRS):
            path = path.resolve()
            if any(path.is_relative_to(d.resolve()) for d in ASSET_DIRS):
                return path.as_uri()
    raise ValueError(f"not a project asset or font: {url}")


def generate_pdf(html_path: Path, pdf_path: Path):
    """Convert HTML to PDF using WeasyPrint."""
    from weasyprint import HTML
    from weasyprint.urls import URLFetcher

    class AssetFetcher(URLFetcher):
        # Redirects come back through fetch(), so each hop is checked too.
        def fetch(self, url, headers=None):
            return super().fetch(check_asset_url(url), headers)

    HTML(filename=str(html_path), url_fetcher=AssetFetcher()).write_pdf(str(pdf_path))


def main():
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    print("1/3  Loading resume data...")
    data = load_resume_data()

    print("2/3  Rendering HTML...")
    html = render_html(data)
    html_path = OUTPUT_DIR / "resume.html"
    html_path.write_text(html, encoding="utf-8")

    print("3/3  Generating PDF...")
    pdf_path = OUTPUT_DIR / "resume.pdf"
    generate_pdf(html_path, pdf_path)

    print(f"\nDone -> {pdf_path}")


if __name__ == "__main__":
    main()
