import pytest

from app.ingestion.extractor import (
    ExtractionError,
    extract_article,
    extract_title_fallback,
)


SAMPLE_HTML = """
<!DOCTYPE html>
<html>
<head>
    <title>Understanding Linux Copy-on-Write</title>
    <meta name="author" content="Example Author">
    <meta name="description" content="An introduction to copy-on-write.">
</head>
<body>
    <nav>
        Home | About | Contact
    </nav>

    <article>
        <h1>Understanding Linux Copy-on-Write</h1>

        <p>
            When a process creates a child process using fork,
            Linux does not immediately copy every page of memory.
            Instead, the parent and child initially share the same
            physical memory pages.
        </p>

        <p>
            These pages are marked so that writing to a shared page
            triggers a page fault. The operating system then creates
            a separate copy of that page for the process that attempted
            to modify it. This mechanism is called copy-on-write.
        </p>

        <p>
            Copy-on-write makes process creation significantly more
            efficient because memory is copied only when modification
            actually happens. If the child process immediately calls
            exec, many of the original memory pages never need to be
            copied at all.
        </p>
    </article>

    <footer>
        Copyright 2026. All rights reserved.
    </footer>
</body>
</html>
"""


def test_extract_article_content():
    article = extract_article(
        SAMPLE_HTML,
        "https://example.com/linux-cow",
    )

    assert article.content
    assert "copy-on-write" in article.content.lower()
    assert "physical memory pages" in article.content


def test_extract_article_title():
    article = extract_article(
        SAMPLE_HTML,
        "https://example.com/linux-cow",
    )

    assert article.title == "Understanding Linux Copy-on-Write"


def test_extract_article_metadata():
    article = extract_article(
        SAMPLE_HTML,
        "https://example.com/linux-cow",
    )

    assert article.author == "Example Author"
    assert article.description == "An introduction to copy-on-write."


def test_title_fallback():
    html = """
    <html>
        <head>
            <title>Fallback Title</title>
        </head>
    </html>
    """

    assert extract_title_fallback(html) == "Fallback Title"


def test_title_fallback_without_title():
    html = "<html><head></head><body>Hello</body></html>"

    assert extract_title_fallback(html) is None


def test_empty_html_raises_error():
    with pytest.raises(ExtractionError):
        extract_article("")


def test_html_without_article_content_raises_error():
    html = """
    <html>
        <head><title>Empty Page</title></head>
        <body>
            <nav>Home About Contact</nav>
            <footer>Copyright</footer>
        </body>
    </html>
    """

    with pytest.raises(ExtractionError):
        extract_article(html)


def test_remove_reference_sections():
    from app.ingestion.extractor import remove_reference_sections

    content = """
    The F-16 is a multirole fighter aircraft.

    It was developed by General Dynamics.

    References

    - Source one
    - Source two

    Further reading

    - Book one
    """

    cleaned = remove_reference_sections(content)

    assert "multirole fighter aircraft" in cleaned
    assert "developed by General Dynamics" in cleaned
    assert "Source one" not in cleaned
    assert "Book one" not in cleaned
