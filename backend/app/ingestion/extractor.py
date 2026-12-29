from dataclasses import dataclass
from html.parser import HTMLParser
import re
import trafilatura
from trafilatura.metadata import extract_metadata


@dataclass
class ExtractedArticle:
    title: str | None
    content: str
    author: str | None = None
    published_date: str | None = None
    description: str | None = None
    site_name: str | None = None


class ExtractionError(Exception):
    """Raised when meaningful article content cannot be extracted."""
REFERENCE_HEADINGS = {
    "references",
    "bibliography",
    "further reading",
    "external links",
}


def remove_reference_sections(content: str) -> str:
    """
    Remove trailing reference and bibliography sections
    from extracted article text.
    """

    lines = content.splitlines()

    for index, line in enumerate(lines):
        heading = line.strip()

        # Handle headings such as == References ==.
        heading = re.sub(r"^=+|=+$", "", heading).strip()
        heading = re.sub(r"\s*\[edit\]\s*$", "", heading, flags=re.I)

        if heading.casefold() in REFERENCE_HEADINGS:
            content = "\n".join(lines[:index])
            break

    return content.strip()

class TitleParser(HTMLParser):
    """
    Small fallback parser that extracts text inside the HTML title tag.
    """

    def __init__(self):
        super().__init__()
        self.inside_title = False
        self.parts = []

    def handle_starttag(self, tag, attrs):
        if tag.lower() == "title":
            self.inside_title = True

    def handle_endtag(self, tag):
        if tag.lower() == "title":
            self.inside_title = False

    def handle_data(self, data):
        if self.inside_title:
            self.parts.append(data)

    def get_title(self):
        return " ".join(" ".join(self.parts).split()) or None


def extract_title_fallback(html: str) -> str | None:
    """
    Extract the HTML title when Trafilatura metadata is unavailable.
    """

    parser = TitleParser()
    parser.feed(html)

    return parser.get_title()


def extract_article(
    html: str,
    source_url: str | None = None,
) -> ExtractedArticle:
    """
    Extract meaningful article content and metadata from webpage HTML.

    The HTML should already have been retrieved by the safe fetcher.
    """

    if not html or not html.strip():
        raise ExtractionError("The webpage HTML is empty")

    try:
        metadata = extract_metadata(
            html,
            default_url=source_url,
        )

        content = trafilatura.extract(
            html,
            url=source_url,
            output_format="txt",
            include_comments=False,
            include_tables=False,
            include_images=False,
            favor_precision=True,
            deduplicate=True,
        )

    except Exception as error:
        raise ExtractionError(
            "Article extraction failed"
        ) from error

    if not content or not content.strip():
        raise ExtractionError(
            "No meaningful article content could be extracted"
        )

    # Normalize whitespace without merging separate paragraphs.
    content = "\n\n".join(
        line.strip()
        for line in content.splitlines()
        if line.strip()
    )
    content = remove_reference_sections(content)

    # Reject pages where extraction returned only a tiny amount of text.
    word_count = len(content.split())

    if len(content) < 50 or word_count < 8:
        raise ExtractionError(
            "Extracted content is too short to be a useful article"
        )

    metadata_title = getattr(metadata, "title", None)

    title = (
        metadata_title
        or extract_title_fallback(html)
    )

    return ExtractedArticle(
        title=title,
        content=content,
        author=getattr(metadata, "author", None),
        published_date=getattr(metadata, "date", None),
        description=getattr(metadata, "description", None),
        site_name=getattr(metadata, "sitename", None),
    )
