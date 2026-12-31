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
        content_text="Some beginning text.",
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


def test_index_main_html_autoescapes_attributes_and_renders_markup(
    tmp_path, monkeypatch
):
    blog_dir = tmp_path / "blog"
    post_html = blog_dir / "2020" / "05" / "02" / "article" / "index.html"
    post_plain = blog_dir / "2020" / "05" / "01" / "note" / "index.html"
    for p in (post_html, post_plain):
        p.parent.mkdir(parents=True)

    post_html.write_text(
        '<!DOCTYPE html><article class="h-entry">'
        '<h1 class="p-name">A &amp; "B" &lt;tag&gt;</h1>'
        '<a class="p-author h-card" href="../../about.html">'
        '<img class="u-photo u-pixel-art" src="avatar.png" alt=\'Say "hi"\'>'
        'Tim &amp; "Co"</a>'
        '<p class="p-summary"><em>Summary</em> &amp; more</p>'
        '<div class="e-content"><p>Body with <a href="ref.html">"quotes"</a> &amp; &lt;b&gt;.</p>'
        '<img class="u-photo" src="pic.png" alt=\'Alt "quote" &amp; <tag>\'></div>'
        "</article>\n",
        encoding="utf-8",
    )
    post_plain.write_text(
        '<!DOCTYPE html><article class="h-entry">'
        '<div class="p-content">AT&amp;T &lt;3 "plain"</div>'
        "</article>\n",
        encoding="utf-8",
    )

    index_path = blog_dir / "index.html"
    index_path.write_text(
        "<!DOCTYPE html>\n<!--START INDEX-->\n<!--END INDEX-->\n",
        encoding="utf-8",
    )
    (blog_dir / "index.html.jinja2").write_text(
        "{% for e in entries %}"
        '<div data-title="{{ e.name or \'\' }}" '
        'data-author="{{ e.author.name if e.author else \'\' }}" '
        'data-author-url="{{ e.author.url if e.author else \'\' }}" '
        'data-author-photo="{{ e.author.photo.src if e.author and e.author.photo else \'\' }}" '
        'title="{{ e.content_text }}">'
        "{% for p in e.photos %}<img src=\"{{ p.src }}\" alt=\"{{ p.alt }}\">{% endfor %}"
        "<summary>{{ e.summary or '' }}</summary>"
        "<body-content>{{ e.content }}</body-content>"
        "</div>\n"
        "{% endfor %}",
        encoding="utf-8",
    )

    monkeypatch.chdir(tmp_path)
    args = argparse.Namespace(indexed_dir="blog", index=None, template=None)
    ssite.index.main(args)

    rendered = index_path.read_text(encoding="utf-8")
    # Plain-text attributes and names are HTML-escaped.
    assert 'data-title="A &amp; &#34;B&#34; &lt;tag&gt;"' in rendered
    assert 'data-author="Tim &amp; &#34;Co&#34;"' in rendered
    assert 'data-author-url="/blog/2020/05/about.html"' in rendered
    assert 'data-author-photo="/blog/2020/05/02/article/avatar.png"' in rendered
    assert 'title="Body with &#34;quotes&#34; &amp; &lt;b&gt;."' in rendered
    assert 'alt="Alt &#34;quote&#34; &amp; &lt;tag&gt;"' in rendered
    # e-content and p-summary render as HTML.
    assert "<summary><em>Summary</em> &amp; more</summary>" in rendered
    assert (
        '<body-content><p>Body with <a href="/blog/2020/05/02/article/ref.html">"quotes"</a> &amp; &lt;b&gt;.</p>'
        in rendered
    )
    # p-content is escaped once (not double-escaped) and never leaks raw <3.
    assert "<body-content>AT&amp;T &lt;3 &quot;plain&quot;</body-content>" in rendered


def test_index_main_non_html_target_preserves_plain_str_xml_escaping(
    tmp_path, monkeypatch
):
    blog_dir = tmp_path / "blog"
    post = blog_dir / "2020" / "05" / "01" / "post" / "index.html"
    post.parent.mkdir(parents=True)
    post.write_text(
        '<!DOCTYPE html><article class="h-entry">'
        '<h1 class="p-name">XML Post</h1>'
        '<div class="e-content"><p>Hello <b>world</b></p></div>'
        "</article>\n",
        encoding="utf-8",
    )

    xml_path = blog_dir / "feed.xml"
    xml_path.write_text(
        "<feed>\n<!--START INDEX-->\n<!--END INDEX-->\n</feed>\n",
        encoding="utf-8",
    )
    template_path = blog_dir / "feed.xml.jinja2"
    template_path.write_text(
        "{% for e in entries %}<content>{{ e.content | e }}</content>{% endfor %}",
        encoding="utf-8",
    )

    monkeypatch.chdir(tmp_path)
    args = argparse.Namespace(
        indexed_dir="blog", index=str(xml_path), template=str(template_path)
    )
    ssite.index.main(args)

    rendered = xml_path.read_text(encoding="utf-8")
    assert "<content>&lt;p&gt;Hello &lt;b&gt;world&lt;/b&gt;&lt;/p&gt;</content>" in rendered


def test_index_main_mixed_photo_tile_feed(tmp_path, monkeypatch):
    blog_dir = tmp_path / "blog"
    posts = {
        "2020/05/05/article/index.html": (
            '<!DOCTYPE html><article class="h-entry">'
            '<h1 class="p-name">Long Article</h1>'
            '<p class="p-summary">Article summary.</p>'
            '<div class="e-content"><p>Article body</p>'
            '<img class="u-photo" src="diagram.png" alt="Diagram"></div>'
            "</article>\n"
        ),
        "2020/05/04/text-note/index.html": (
            '<!DOCTYPE html><article class="h-entry">'
            '<div class="e-content"><p>Text only note</p></div>'
            "</article>\n"
        ),
        "2020/05/03/img-only/index.html": (
            '<!DOCTYPE html><article class="h-entry">'
            '<div class="e-content"><img class="u-photo u-pixel-art" src="sprite.png" alt="Sprite"></div>'
            "</article>\n"
        ),
        "2020/05/02/single-photo/index.html": (
            '<!DOCTYPE html><article class="h-entry">'
            '<a class="p-author h-card" href="/">Tim Swena</a>'
            '<figure><img id="art1" class="u-photo" src="one.png" alt="One"></figure>'
            '<div class="e-content"><p>Single photo caption</p></div>'
            "</article>\n"
        ),
        "2020/05/01/multi-photo/index.html": (
            '<!DOCTYPE html><article class="h-entry">'
            '<div class="e-content"><p>Two photos</p>'
            '<img id="a" class="u-photo" src="a.png" alt="A">'
            '<img id="b" class="u-photo" src="b.png" alt="B"></div>'
            "</article>\n"
        ),
    }
    for rel_path, body in posts.items():
        target = blog_dir / rel_path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(body, encoding="utf-8")

    index_path = blog_dir / "index.html"
    index_path.write_text(
        "<!DOCTYPE html>\n<!--START INDEX-->\n<!--END INDEX-->\n",
        encoding="utf-8",
    )
    (blog_dir / "index.html.jinja2").write_text(
        "{% for e in entries %}"
        "{% if not e.name and e.photos %}"
        "{% for p in e.photos %}"
        '<a class="tile" href="{{ e.path }}{% if p.id %}#{{ p.id }}{% endif %}" '
        'title="{{ e.content_text | truncate(200) if e.content_text else \'no-text\' }}">'
        '<img src="{{ p.src }}" alt="{{ p.alt }}"></a>\n'
        "{% endfor %}"
        "{% else %}"
        '<article class="full">{{ e.name or e.content_text }}</article>\n'
        "{% endif %}"
        "{% endfor %}",
        encoding="utf-8",
    )

    monkeypatch.chdir(tmp_path)
    args = argparse.Namespace(indexed_dir="blog", index=None, template=None)
    ssite.index.main(args)

    rendered = index_path.read_text(encoding="utf-8")
    assert '<article class="full">Long Article</article>' in rendered
    assert '<article class="full">Text only note</article>' in rendered
    assert '<a class="tile" href="2020/05/03/img-only/" title="no-text">' in rendered
    assert (
        '<a class="tile" href="2020/05/02/single-photo/#art1" title="Single photo caption">'
        in rendered
    )
    assert '<a class="tile" href="2020/05/01/multi-photo/#a" title="Two photos">' in rendered
    assert '<a class="tile" href="2020/05/01/multi-photo/#b" title="Two photos">' in rendered


def test_extract_hentry_returns_plain_str_not_markup():
    import markupsafe

    entry = ssite.index.extract_summary(
        "site-root",
        "site-root/blog-root",
        "site-root/blog-root/2016/05/05/note/index.html",
        datetime.datetime(2016, 5, 5),
        (
            '<!DOCTYPE html><article class="h-entry">'
            '<h1 class="p-name">Title</h1>'
            '<p class="p-summary"><em>Summary</em></p>'
            '<div class="e-content"><p>Body</p></div>'
            "</article>"
        ),
    )
    assert type(entry.content) is str
    assert type(entry.summary) is str
    assert not isinstance(entry.content, markupsafe.Markup)
    assert not isinstance(entry.summary, markupsafe.Markup)
    assert str(markupsafe.escape(entry.content)) == "&lt;p&gt;Body&lt;/p&gt;"
    assert str(markupsafe.escape(entry.summary)) == "&lt;em&gt;Summary&lt;/em&gt;"
