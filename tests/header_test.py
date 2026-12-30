# Copyright 2026, The Ssite Authors.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#    http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

import argparse

import jinja2
import pytest

import ssite.header


TEMPLATE = jinja2.Template(
    '<!DOCTYPE html>\n<html>\n<head>\n<link rel="canonical" href="{{ rel_canonical }}">'
)


def test_replace_header_preserves_existing_canonical(tmp_path):
    page = tmp_path / "post.html"
    page.write_text(
        '<!DOCTYPE html>\n<link rel="canonical" href="https://custom.example/old">\n'
        "<title>Hello</title>\n<body>Body</body>\n",
        encoding="utf-8",
    )
    got = ssite.header.replace_header(
        str(page), "https://example.com/", str(tmp_path), TEMPLATE
    )
    assert '<link rel="canonical" href="https://custom.example/old">' in got
    assert "<title>Hello</title>\n<body>Body</body>\n" in got


def test_replace_header_ignores_canonical_without_href(tmp_path):
    page = tmp_path / "about.html"
    page.write_text(
        '<!DOCTYPE html>\n<link rel="canonical">\n<title>About</title>\n',
        encoding="utf-8",
    )
    got = ssite.header.replace_header(
        str(page), "https://example.com/", str(tmp_path), TEMPLATE
    )
    assert '<link rel="canonical" href="https://example.com/about.html">' in got


@pytest.mark.parametrize(
    "rel_file,site,expected_canonical",
    [
        ("index.html", "https://example.com/", "https://example.com/"),
        ("index.htm", "https://example.com/", "https://example.com/"),
        ("blog/post/index.html", "https://example.com/", "https://example.com/blog/post/"),
        ("blog/post/index.htm", "https://example.com/", "https://example.com/blog/post/"),
        ("about.html", "https://example.com/", "https://example.com/about.html"),
        ("blog/post/index.html", "https://example.com", "https://example.com/blog/post/"),
    ],
)
def test_replace_header_generated_canonical(tmp_path, rel_file, site, expected_canonical):
    page = tmp_path / rel_file
    page.parent.mkdir(parents=True, exist_ok=True)
    page.write_text("<!DOCTYPE html>\n<title>T</title>\n", encoding="utf-8")

    got = ssite.header.replace_header(str(page), site, str(tmp_path), TEMPLATE)
    assert f'<link rel="canonical" href="{expected_canonical}">' in got
    assert "\\" not in got


def test_replace_header_missing_title_raises(tmp_path):
    page = tmp_path / "notitle.html"
    page.write_text("<!DOCTYPE html>\n<p>No title here</p>\n", encoding="utf-8")

    with pytest.raises(ValueError, match="no <title> tag found"):
        ssite.header.replace_header(
            str(page), "https://example.com/", str(tmp_path), TEMPLATE
        )


def test_header_main_writes_lf_and_aborts_batch_on_error(tmp_path):
    template_path = tmp_path / "header.jinja2"
    template_path.write_text(
        '<!DOCTYPE html>\n<link rel="canonical" href="{{ rel_canonical }}">',
        encoding="utf-8",
    )

    good = tmp_path / "about.html"
    good.write_bytes(b"<!DOCTYPE html>\r\n<title>Good</title>\r\n<p>Hi</p>\r\n")
    bad = tmp_path / "bad.html"
    bad.write_bytes(b"<!DOCTYPE html>\r\n<p>Missing title</p>\r\n")

    # Failure on second file must not mutate the first file.
    args_fail = argparse.Namespace(
        site="https://example.com/",
        site_root=str(tmp_path),
        template_path=str(template_path),
        content_path=[str(good), str(bad)],
    )
    with pytest.raises(ValueError, match="no <title> tag found"):
        ssite.header.main(args_fail)
    assert good.read_bytes() == b"<!DOCTYPE html>\r\n<title>Good</title>\r\n<p>Hi</p>\r\n"

    # Successful run writes LF-only UTF-8.
    args_ok = argparse.Namespace(
        site="https://example.com/",
        site_root=str(tmp_path),
        template_path=str(template_path),
        content_path=[str(good)],
    )
    ssite.header.main(args_ok)
    raw = good.read_bytes()
    assert b"\r\n" not in raw
    assert (
        raw.decode("utf-8")
        == '<!DOCTYPE html>\n<link rel="canonical" href="https://example.com/about.html">\n'
        "<title>Good</title>\n<p>Hi</p>\n"
    )
