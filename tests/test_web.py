"""Tests for the web tools' parsing and URL safety. No network."""

import pytest

from mcp_server.tools.web import check_public_url, html_to_text, parse_ddg_results


def test_html_to_text_skips_scripts_and_keeps_title():
    html = """<html><head><title> My  Page </title><style>x{}</style></head>
    <body><script>alert(1)</script><h1>Hello</h1><p>first   para</p><p>second</p></body></html>"""
    title, text = html_to_text(html)
    assert title == "My Page"
    assert text == "Hello\nfirst para\nsecond"


DDG_HTML = """
<div class="result results_links result--ad"><a class="result__a" href="https://duckduckgo.com/y.js?ad=1">Ad</a></div>
<div class="result"><h2><a rel="nofollow" class="result__a"
  href="//duckduckgo.com/l/?uddg=https%3A%2F%2Fexample.com%2Fa%3Fx%3D1&amp;rut=abc">Example <b>A</b></a></h2>
  <a class="result__snippet" href="//duckduckgo.com/l/?uddg=https%3A%2F%2Fexample.com%2Fa">About <b>A</b> things</a></div>
<div class="result"><h2><a class="result__a" href="https://example.org/b">B</a></h2>
  <a class="result__snippet" href="x">B snippet</a></div>
"""


def test_parse_ddg_results_unwraps_links_and_skips_ads():
    assert parse_ddg_results(DDG_HTML, 5) == [
        {"title": "Example A", "url": "https://example.com/a?x=1", "snippet": "About A things"},
        {"title": "B", "url": "https://example.org/b", "snippet": "B snippet"},
    ]
    assert len(parse_ddg_results(DDG_HTML, 1)) == 1


@pytest.mark.parametrize("url", [
    "http://127.0.0.1/", "http://localhost:8001/mcp", "http://169.254.169.254/computeMetadata/v1/",
    "http://10.0.0.5/", "file:///etc/passwd", "ftp://example.com/",
])
def test_check_public_url_rejects_internal_targets(url):
    with pytest.raises(ValueError):
        check_public_url(url)
