#!/usr/bin/env python
# coding: utf-8

# Copyright 2016, The Ssite Authors. All Rights Reserved.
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
import datetime
from zoneinfo import ZoneInfo

import pytest

import ssite.hentry
import ssite.index


def test_extract_summary_missing_title_returns_none():
    assert (
        ssite.index.extract_summary(
            "site-root",
            "site-root/blog-root",
            "site-root/blog-root/2016/05/05/note/index.html",
            datetime.datetime(2016, 5, 5),
            "<!DOCTYPE html>Hello",
        )
        is None
    )


def test_extract_summary_returns_summary():
    assert ssite.index.extract_summary(
        "site-root",
        "site-root/blog-root",
        "site-root/blog-root/2016/05/05/note/index.html",
        datetime.datetime(2016, 5, 5),
        (
            '<!DOCTYPE html><article class="h-entry">'
            '<span class="p-name">Hello</span>'
            '<div class="p-content">Some beginning text.</div>'
        ),
    ) == ssite.hentry.HEntry(
        name="Hello",
        published=datetime.datetime(
            2016, 5, 5, tzinfo=ZoneInfo("America/Los_Angeles")
        ),
        path="2016/05/05/note/",
        content="Some beginning text.",
        summary=None,
        photos=(),
    )


@pytest.mark.parametrize(
    "content,region_name,expected",
    [
        (
            """<!--START empty_block-->
<!--END empty_block-->
""",
            "empty_block",
            ("<!--START empty_block-->\n", "", "<!--END empty_block-->\n"),
        ),
        (
            """<!--START ALLCAPS-->
<!--END ALLCAPS-->
""",
            "ALLCAPS",
            ("<!--START ALLCAPS-->\n", "", "<!--END ALLCAPS-->\n"),
        ),
        (
            """<!--START ws_block-->

<!--END ws_block-->
""",
            "ws_block",
            ("<!--START ws_block-->\n", "\n", "<!--END ws_block-->\n"),
        ),
        (
            """Lines
at the start.

<!--START search-->
 Some more lines
 live inside this block.
<!--END search-->

And lines at the end.
""",
            "search",
            (
                "Lines\nat the start.\n\n<!--START search-->\n",
                " Some more lines\n live inside this block.\n",
                "<!--END search-->\n\nAnd lines at the end.\n",
            ),
        ),
    ],
)
def test_split_region(content, region_name, expected):
    assert ssite.index.split_region(content, region_name) == expected


@pytest.mark.parametrize(
    "content,region_name,expected_error_message",
    [
        (
            """<!--START dup_start-->
<!--START dup_start-->
<!--END dup_start-->
""",
            "dup_start",
            'Found duplicate start line "<!--START dup_start-->" at line 2.',
        ),
        (
            """<!--START dup_end-->
<!--END dup_end-->
<!--END dup_end-->
""",
            "dup_end",
            'Found duplicate end line "<!--END dup_end-->" at line 3.',
        ),
        (
            """<!--START wrong_tag-->
<!--END wrong_tag-->
""",
            "other_tag",
            'Could not find start line "<!--START other_tag-->".',
        ),
        (
            """<!--START missing_end-->
<!--END not_the_correct_end-->
""",
            "missing_end",
            'Could not find end line "<!--END missing_end-->".',
        ),
    ],
)
def test_split_region_errors(content, region_name, expected_error_message):
    with pytest.raises(ValueError) as excinfo:
        ssite.index.split_region(content, region_name)
    assert expected_error_message in str(excinfo.value)


def test_index_main_lf_mixed_dates_and_unclosed_p(tmp_path, monkeypatch):
    blog_dir = tmp_path / "blog"
    post_a = blog_dir / "2020" / "05" / "01" / "alpha" / "index.html"
    post_b = blog_dir / "2020" / "05" / "01" / "beta" / "index.html"
    post_c = blog_dir / "2020" / "05" / "02" / "gamma" / "index.html"
    for p in (post_a, post_b, post_c):
        p.parent.mkdir(parents=True)

    # Path-date fallback (same day as post_b -> deterministic tie-break by path).
    post_a.write_text(
        '<!DOCTYPE html><article class="h-entry">'
        '<h1 class="p-name">Alpha</h1>'
        '<div class="e-content"><p>First para\n<p>Second para\n'
        '<a href="local.html">link</a><a>no href</a></div></article>\n',
        encoding="utf-8",
    )
    post_b.write_text(
        '<!DOCTYPE html><article class="h-entry">'
        '<h1 class="p-name">Beta</h1>'
        '<div class="p-content">Beta text</div></article>\n',
        encoding="utf-8",
    )
    # Explicit dt-published (tz-aware) mixed with path-date fallbacks.
    post_c.write_text(
        '<!DOCTYPE html><article class="h-entry">'
        '<h1 class="p-name">Gamma</h1>'
        '<time class="dt-published" datetime="2020-05-02T12:00:00-07:00">May 2</time>'
        '<div class="e-content"><img src="pic.png"></div></article>\n',
        encoding="utf-8",
    )

    index_path = blog_dir / "index.html"
    # Simulate Windows CRLF checkout.
    index_path.write_bytes(
        b"<!DOCTYPE html>\r\n<!--START INDEX-->\r\nold\r\n<!--END INDEX-->\r\n"
    )
    template_path = blog_dir / "index.html.jinja2"
    template_path.write_text(
        "{% for e in entries %}{{ e.name }}|{{ e.path }}|{{ e.content }}\n{% endfor %}",
        encoding="utf-8",
    )

    monkeypatch.chdir(tmp_path)
    args = argparse.Namespace(indexed_dir="blog/", index=None, template=None)
    ssite.index.main(args)

    raw_bytes = index_path.read_bytes()
    assert b"\r\n" not in raw_bytes
    text = raw_bytes.decode("utf-8")
    assert "\\" not in text
    lines = [
        line
        for line in text.splitlines()
        if line and not line.startswith("<!")
    ]
    assert lines[0].startswith("Gamma|2020/05/02/gamma/|")
    assert '/blog/2020/05/02/gamma/pic.png' in lines[0]
    # Reversed sort: beta before alpha on same day.
    assert lines[1] == "Beta|2020/05/01/beta/|Beta text"
    assert lines[2].startswith("Alpha|2020/05/01/alpha/|")
    assert 'href="/blog/2020/05/01/alpha/local.html"' in text


def test_index_main_empty_exits_without_overwriting(tmp_path, monkeypatch, caplog):
    blog_dir = tmp_path / "blog"
    blog_dir.mkdir()
    index_path = blog_dir / "index.html"
    original = "<!DOCTYPE html>\n<!--START INDEX-->\nkeep me\n<!--END INDEX-->\n"
    index_path.write_text(original, encoding="utf-8")
    (blog_dir / "index.html.jinja2").write_text("", encoding="utf-8")

    monkeypatch.chdir(tmp_path)
    args = argparse.Namespace(indexed_dir="blog", index=None, template=None)
    with pytest.raises(SystemExit) as excinfo:
        ssite.index.main(args)

    assert excinfo.value.code == 1
    assert index_path.read_text(encoding="utf-8") == original
    assert "No blog entries found" in caplog.text


def test_index_main_outside_cwd_exits_nonzero(tmp_path, monkeypatch, caplog):
    site_a = tmp_path / "site_a"
    site_b = tmp_path / "site_b"
    site_a.mkdir()
    site_b.mkdir()

    monkeypatch.chdir(site_a)
    args = argparse.Namespace(indexed_dir=str(site_b), index=None, template=None)
    with pytest.raises(SystemExit) as excinfo:
        ssite.index.main(args)

    assert excinfo.value.code == 1
    assert "must be inside current working directory" in caplog.text


def test_index_main_warns_when_titled_entry_has_no_summary(
    tmp_path, monkeypatch, caplog
):
    blog_dir = tmp_path / "blog"
    no_summary = blog_dir / "2020" / "05" / "01" / "no-summary" / "index.html"
    with_summary = blog_dir / "2020" / "05" / "02" / "with-summary" / "index.html"
    untitled_note = blog_dir / "2020" / "05" / "03" / "note" / "index.html"
    for p in (no_summary, with_summary, untitled_note):
        p.parent.mkdir(parents=True)

    no_summary.write_text(
        '<!DOCTYPE html><article class="h-entry">'
        '<h1 class="p-name">No Summary</h1>'
        '<div class="e-content"><p>Body</p></div></article>\n',
        encoding="utf-8",
    )
    with_summary.write_text(
        '<!DOCTYPE html><article class="h-entry">'
        '<h1 class="p-name">With Summary</h1>'
        '<p class="p-summary">Short summary.</p>'
        '<div class="e-content"><p>Body</p></div></article>\n',
        encoding="utf-8",
    )
    untitled_note.write_text(
        '<!DOCTYPE html><article class="h-entry">'
        '<p class="p-name p-content">Quick note</p></article>\n',
        encoding="utf-8",
    )

    index_path = blog_dir / "index.html"
    index_path.write_text(
        "<!DOCTYPE html>\n<!--START INDEX-->\n<!--END INDEX-->\n",
        encoding="utf-8",
    )
    (blog_dir / "index.html.jinja2").write_text(
        "{% for e in entries %}{{ e.path }}\n{% endfor %}",
        encoding="utf-8",
    )

    monkeypatch.chdir(tmp_path)
    args = argparse.Namespace(indexed_dir="blog", index=None, template=None)
    with caplog.at_level("WARNING"):
        ssite.index.main(args)

    assert "2020/05/01/no-summary/ has no e-summary or p-summary." in caplog.text
    assert "2020/05/02/with-summary/" not in caplog.text
    assert "2020/05/03/note/" not in caplog.text
