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

import datetime
import logging
from pathlib import Path
import sys
import types
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import bs4
import jinja2
import pytest

import ssite.article as article
import ssite.cli
import ssite.header
import ssite.hentry as hentry
import ssite.index


STARTER_TEMPLATE = (
    Path(__file__).resolve().parent / "data" / "templates" / "article.html.jinja2"
)


# --- Frontmatter tests ---


def test_strip_frontmatter_dash_and_dots_and_crlf():
    text = "---\r\ntitle: Draft\r\ntags: [a, b]\r\n---\r\n# Real Title\r\n\r\nBody\r\n"
    assert article.strip_frontmatter(text) == "# Real Title\n\nBody\n"

    dots = "---\nkey: val\n...\n# Next\n"
    assert article.strip_frontmatter(dots) == "# Next\n"


def test_strip_frontmatter_unclosed_preserved_as_hr():
    text = "---\r\n\r\n# Heading\r\n"
    stripped = article.strip_frontmatter(text)
    assert stripped == "---\n\n# Heading\n"
    md = article.build_markdown_parser("draft.md", [], [])
    assert "<hr />" in md.render(stripped)


# --- Obsidian parser rule tests ---


def test_obsidian_comments_stripped_and_code_preserved():
    warnings: list[str] = []
    errors: list[str] = []
    md = article.build_markdown_parser("draft.md", warnings, errors)
    src = (
        "# Title\n\n"
        "Visible %%inline secret%% text.\n"
        "%%\n"
        "multi-line secret\n"
        "after paragraph without blank line\n"
        "%%\n\n"
        "Inline code: `%%keep%% ![[keep.png]] [[keep]]`\n\n"
        "```markdown\n"
        "%%\n"
        "fenced secret\n"
        "%%\n"
        "![[Other Note]]\n"
        "[[Wiki|Alias]]\n"
        "```\n"
    )
    rendered = md.render(src)
    assert "inline secret" not in rendered
    assert "multi-line secret" not in rendered
    assert "Visible  text." in rendered
    assert "%%keep%% ![[keep.png]] [[keep]]" in rendered
    assert "fenced secret" in rendered
    assert "![[Other Note]]" in rendered
    assert "[[Wiki|Alias]]" in rendered
    assert warnings == []
    assert errors == []


def test_obsidian_unclosed_comments_warn():
    warnings_inline: list[str] = []
    md_inline = article.build_markdown_parser("draft.md", warnings_inline, [])
    out_inline = md_inline.render("100%% done\n")
    assert "100%% done" in out_inline
    assert len(warnings_inline) == 1
    assert "draft.md" in warnings_inline[0]

    warnings_block: list[str] = []
    md_block = article.build_markdown_parser("draft.md", warnings_block, [])
    out_block = md_block.render("Intro\n\n%%\nunclosed secret\n")
    assert "unclosed secret" not in out_block
    assert len(warnings_block) == 1
    assert "draft.md" in warnings_block[0]


def test_obsidian_embeds_and_wikilinks_and_non_image_error():
    warnings: list[str] = []
    errors: list[str] = []
    md = article.build_markdown_parser("draft.md", warnings, errors)
    src = (
        "[Target]: https://example.com\n\n"
        "See [[Target]], [[Target|Display]], [[Target#Section]], and [[#Local Heading]].\n\n"
        "![[img.png]]\n\n"
        "![[img.png|Alt]]\n\n"
        "![[img.png|400]]\n\n"
        "![[img.png|Alt|400x300]]\n\n"
        "![[img.png#center]]\n\n"
        "![[Chart #1.png]]\n\n"
        "![[Other Note]]\n\n"
        "![[doc.pdf]]\n"
    )
    rendered = md.render(src)
    soup = bs4.BeautifulSoup(rendered, "html.parser")

    first_p = soup.find("p")
    assert first_p is not None
    assert first_p.get_text() == "See Target, Display, Target, and Local Heading."
    assert len(warnings) == 4
    assert any("[[Target|Display]]" in w and "draft.md" in w for w in warnings)

    imgs = soup.find_all("img")
    assert len(imgs) == 6
    assert (imgs[0]["src"], imgs[0]["alt"]) == ("img.png", "")
    assert (imgs[1]["src"], imgs[1]["alt"]) == ("img.png", "Alt")
    assert (imgs[2]["src"], imgs[2]["alt"], imgs[2]["width"]) == ("img.png", "", "400")
    assert not imgs[2].has_attr("height")
    assert (imgs[3]["src"], imgs[3]["alt"], imgs[3]["width"], imgs[3]["height"]) == (
        "img.png",
        "Alt",
        "400",
        "300",
    )
    assert (imgs[4]["src"], imgs[4]["alt"]) == ("img.png#center", "")
    assert (imgs[5]["src"], imgs[5]["alt"]) == ("Chart%20%231.png", "")

    assert len(errors) == 2
    assert any("![[Other Note]]" in e and "draft.md" in e for e in errors)
    assert any("![[doc.pdf]]" in e and "draft.md" in e for e in errors)


def test_obsidian_wikilink_no_duplicate_warning_during_lookahead():
    warnings: list[str] = []
    md = article.build_markdown_parser("draft.md", warnings, [])
    # Nested bracket structure exercises markdown-it-py silent lookahead.
    md.render("Text [outer [[Inner|Shown]] link](https://example.com)\n")
    assert len(warnings) == 1
    assert "[[Inner|Shown]]" in warnings[0]


# --- Title & p-summary tests ---


def test_title_h1_and_in_place_p_summary_after_comment_pruning(tmp_path):
    draft = tmp_path / "post.md"
    md_text = (
        "# First<br>Title\n\n"
        "%%comment-only paragraph%%\n\n"
        "Lead paragraph with<br>line break.\n\n"
        "# Extra Heading\n"
    )
    warnings: list[str] = []
    errors: list[str] = []
    html_frag = article.build_markdown_parser(str(draft), warnings, errors).render(
        md_text
    )
    rendered = article.enhance_article_html(html_frag, draft, None, warnings, errors)

    assert rendered.title == "First Title"
    assert rendered.summary_text == "Lead paragraph with line break."
    soup = bs4.BeautifulSoup(rendered.content, "html.parser")
    h1s = soup.find_all("h1")
    assert len(h1s) == 1
    assert h1s[0].get_text() == "Extra Heading"
    p = soup.find("p")
    assert p is not None
    assert "p-summary" in p.attrs.get("class", [])
    assert any("additional <h1>" in w for w in rendered.warnings)


def test_missing_or_empty_h1_raises(tmp_path):
    draft = tmp_path / "no-h1.md"
    with pytest.raises(article.ArticleValidationError) as excinfo:
        article.enhance_article_html("<p>No heading</p>", draft, None, [], [])
    assert any("H1 heading" in e for e in excinfo.value.errors)

    with pytest.raises(article.ArticleValidationError) as excinfo2:
        article.enhance_article_html("<h1>   </h1><p>Body</p>", draft, None, [], [])
    assert any("must not be empty" in e for e in excinfo2.value.errors)


def test_image_only_p_or_h2_not_tagged_as_p_summary(tmp_path):
    img = tmp_path / "hero.png"
    img.write_bytes(b"png")
    draft = tmp_path / "hero-post.md"

    rendered_img = article.enhance_article_html(
        '<h1>Title</h1>\n<p><img src="hero.png" alt="Hero"></p>\n<p>Second</p>',
        draft,
        None,
        [],
        [],
    )
    assert rendered_img.summary_text == ""
    assert "p-summary" not in rendered_img.content
    assert any("p-summary" in w for w in rendered_img.warnings)

    rendered_h2 = article.enhance_article_html(
        "<h1>Title</h1>\n<h2>Sub</h2>\n<p>Body</p>", draft, None, [], []
    )
    assert rendered_h2.summary_text == ""
    assert "p-summary" not in rendered_h2.content
    assert any("p-summary" in w for w in rendered_h2.warnings)


# --- Asset resolution, sanitization, collision, and security guard tests ---


def test_asset_resolution_relative_vault_and_sanitization(tmp_path, monkeypatch):
    vault = tmp_path / "vault"
    draft_dir = vault / "notes" / "2026"
    draft_dir.mkdir(parents=True)
    (vault / "notes" / "images").mkdir(parents=True)
    (vault / "sub").mkdir(parents=True)
    (vault / "attachments").mkdir(parents=True)
    # Ignored directories must not trigger ambiguity.
    for ignored in (".obsidian", ".trash", ".git", ".stversions", "venv", "node_modules"):
        ignored_dir = vault / ignored
        ignored_dir.mkdir()
        (ignored_dir / "Pasted image 1.png").write_bytes(b"ignored")

    (vault / "notes" / "images" / "rel.png").write_bytes(b"rel")
    (vault / "sub" / "direct.png").write_bytes(b"direct")
    (vault / "attachments" / "Pasted image 1.png").write_bytes(b"pasted")
    (vault / "attachments" / "Chart #1.png").write_bytes(b"chart-hash")
    (vault / "attachments" / "..png").write_bytes(b"dots")
    source_root = tmp_path / "source-site"
    (source_root / "static").mkdir(parents=True)
    (source_root / "static" / "abs.png").write_bytes(b"abs-img")

    draft = draft_dir / "my-post.md"
    md_text = (
        "# Asset Post\n\n"
        "Lead paragraph with [site link](/about) and [ext](https://example.com) "
        "and [proto](//cdn.example.com/x).\n\n"
        "![Rel](../images/rel.png?v=2#fig1)\n"
        "![Sub](sub/direct.png)\n"
        "![Pasted](Pasted%20image%201.png)\n"
        "![Duplicate](Pasted%20image%201.png)\n"
        "![[Chart #1.png]]\n"
        "![[..png]]\n"
        "![Root](/static/abs.png)\n"
        "![Ext](https://example.com/ext.png)\n"
        "![Proto](//cdn.example.com/p.png)\n"
        "![Data](data:image/png;base64,AAAA)\n"
        '<img src="#anchor-only" alt="A">\n'
    )

    walk_calls = 0
    real_build = article.build_vault_index

    def counting_build(root):
        nonlocal walk_calls
        walk_calls += 1
        return real_build(root)

    monkeypatch.setattr(article, "build_vault_index", counting_build)

    warnings: list[str] = []
    errors: list[str] = []
    html_frag = article.build_markdown_parser(str(draft), warnings, errors).render(
        md_text
    )
    rendered = article.enhance_article_html(
        html_frag, draft, vault, warnings, errors, source_root=source_root
    )

    # Vault index built lazily at most once.
    assert walk_calls == 1
    assert [a.dest_filename for a in rendered.assets] == [
        "rel.png",
        "direct.png",
        "pasted-image-1.png",
        "chart-1.png",
        "image.png",
        "abs.png",
    ]
    # Photos contains hentry.Photo instances for local copied images only (with is_in_content=True).
    assert len(rendered.photos) == 7  # duplicate reference appears twice in DOM
    assert all(isinstance(p, hentry.Photo) and p.is_in_content for p in rendered.photos)
    assert [p.src for p in rendered.photos] == [
        "rel.png#fig1",
        "direct.png",
        "pasted-image-1.png",
        "pasted-image-1.png",
        "chart-1.png",
        "image.png",
        "abs.png",
    ]
    # Site-relative <a href="/about"> emits a warning without failing; external/proto links do not.
    site_link_warnings = [w for w in rendered.warnings if "Site-relative link" in w]
    assert len(site_link_warnings) == 1
    assert "'/about'" in site_link_warnings[0]

    soup = bs4.BeautifulSoup(rendered.content, "html.parser")
    imgs = soup.find_all("img")
    # First 7 are local/source-root copied -> tagged u-photo; last 4 are non-local -> NOT tagged u-photo.
    for img in imgs[:7]:
        assert "u-photo" in img.attrs.get("class", [])
    for img in imgs[7:]:
        assert "u-photo" not in img.attrs.get("class", [])
    assert imgs[0]["src"] == "rel.png#fig1"  # ?v=2 dropped, #fig1 preserved
    assert imgs[6]["src"] == "abs.png"


def test_vault_subfolder_lookup_is_o1_without_walking_vault(tmp_path, monkeypatch):
    vault = tmp_path / "vault"
    (vault / "sub").mkdir(parents=True)
    (vault / "sub" / "plot.png").write_bytes(b"plot")
    draft = tmp_path / "draft.md"

    def fail_walk(_):
        raise AssertionError("build_vault_index should not be called for subfolder path")

    monkeypatch.setattr(article, "build_vault_index", fail_walk)
    rendered = article.enhance_article_html(
        '<h1>T</h1><p>Lead</p><p><img src="sub/plot.png"></p>',
        draft,
        vault,
        [],
        [],
    )
    assert [a.dest_filename for a in rendered.assets] == ["plot.png"]


def test_directory_prefixed_path_does_not_fallback_to_bare_filename(tmp_path):
    vault = tmp_path / "vault"
    (vault / "other").mkdir(parents=True)
    (vault / "other" / "plot.png").write_bytes(b"plot")
    draft = tmp_path / "draft.md"

    with pytest.raises(article.ArticleValidationError) as excinfo:
        article.enhance_article_html(
            '<h1>T</h1><p>Lead</p><p><img src="wrong-dir/plot.png"></p>',
            draft,
            vault,
            [],
            [],
        )
    assert any("wrong-dir/plot.png" in e for e in excinfo.value.errors)


def test_site_relative_images_require_source_root_and_fail_when_missing(tmp_path):
    draft = tmp_path / "migrated.md"
    html_frag = (
        "<h1>T</h1><p>Lead</p>"
        '<p><img src="/static/blog/post/a.png"></p>'
        '<p><img src="/static/blog/post/b.png"></p>'
    )

    # Omitting --source-root fails with a clear hint naming all missing images.
    with pytest.raises(article.ArticleValidationError) as exc_omitted:
        article.enhance_article_html(html_frag, draft, None, [], [])
    errs = "\n".join(exc_omitted.value.errors)
    assert "/static/blog/post/a.png" in errs
    assert "/static/blog/post/b.png" in errs
    assert "--source-root" in errs

    # Nonexistent --source-root reports an invalid directory error.
    with pytest.raises(article.ArticleValidationError) as exc_bad_root:
        article.enhance_article_html(
            html_frag, draft, None, [], [], source_root=tmp_path / "missing-root"
        )
    assert any("--source-root does not exist" in e for e in exc_bad_root.value.errors)

    # Existing --source-root missing the file reports the exact checked path.
    empty_root = tmp_path / "empty-source"
    empty_root.mkdir()
    with pytest.raises(article.ArticleValidationError) as exc_missing_file:
        article.enhance_article_html(
            html_frag, draft, None, [], [], source_root=empty_root
        )
    assert any(
        "Missing site-relative image '/static/blog/post/a.png'" in e
        for e in exc_missing_file.value.errors
    )


def test_video_source_poster_and_audio_assets_copied_and_rewritten(tmp_path):
    source_root = tmp_path / "source"
    vid_dir = source_root / "static" / "blog" / "frost"
    vid_dir.mkdir(parents=True)
    (vid_dir / "frost-dice-6.webm").write_bytes(b"webm-bytes")
    (vid_dir / "poster.png").write_bytes(b"poster-bytes")

    draft_dir = tmp_path / "drafts"
    draft_dir.mkdir()
    (draft_dir / "clip.mp3").write_bytes(b"mp3-bytes")
    draft = draft_dir / "frost-post.md"
    draft.write_text(
        "# Frost Math\n\n"
        "Lead paragraph.\n\n"
        '<video controls width="500" poster="/static/blog/frost/poster.png">\n'
        '  <source src="/static/blog/frost/frost-dice-6.webm" type="video/webm" />\n'
        "</video>\n\n"
        '<audio controls src="clip.mp3"></audio>\n',
        encoding="utf-8",
    )

    blog_dir = tmp_path / "blog"
    published = article.parse_published_datetime("2025-04-14", "America/Chicago")
    created = article.create_article(
        STARTER_TEMPLATE,
        draft,
        published,
        blog_dir=blog_dir,
        source_root=source_root,
    )

    post_dir = created.index_path.parent
    assert (post_dir / "frost-dice-6.webm").read_bytes() == b"webm-bytes"
    assert (post_dir / "poster.png").read_bytes() == b"poster-bytes"
    assert (post_dir / "clip.mp3").read_bytes() == b"mp3-bytes"
    assert [a.dest_filename for a in created.copied_assets] == [
        "poster.png",
        "frost-dice-6.webm",
        "clip.mp3",
    ]

    html = created.index_path.read_text(encoding="utf-8")
    assert 'poster="poster.png"' in html
    assert 'src="frost-dice-6.webm"' in html
    assert 'src="clip.mp3"' in html
    assert "u-photo" not in html


def test_batch_validation_errors_and_security_guards(tmp_path):
    (tmp_path / "notes.txt").write_text("secret", encoding="utf-8")
    (tmp_path / "index.html").write_text("<html>", encoding="utf-8")
    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    (tmp_path / "a" / "Chart.png").write_bytes(b"one")
    (tmp_path / "b" / "chart.png").write_bytes(b"two")

    draft = tmp_path / "bad.md"
    html_frag = (
        '<p><img src="missing1.png"></p>'
        '<p><img src="notes.txt"></p>'
        '<p><img src="index.html"></p>'
        '<p><img src="C:\\Users\\author\\secret.png"></p>'
        '<p><img src="C:relative-drive.png"></p>'
        '<p><img src="\\\\server\\share\\x.png"></p>'
        '<p><img src="a/Chart.png"></p>'
        '<p><img src="b/chart.png"></p>'
    )
    with pytest.raises(article.ArticleValidationError) as excinfo:
        article.enhance_article_html(
            html_frag, draft, tmp_path / "nonexistent-vault", [], []
        )

    errs = "\n".join(excinfo.value.errors)
    assert "--vault-root does not exist" in errs
    assert "H1 heading" in errs
    assert "missing1.png" in errs
    assert "--vault-root" in errs
    assert "Unsupported local media extension '.txt'" in errs
    assert "reserved 'index.html'" in errs
    assert "OS-anchored media path" in errs
    assert "C:relative-drive.png" in errs
    assert "filename collision" in errs


def test_ambiguous_vault_image_reports_sorted_candidates(tmp_path):
    vault = tmp_path / "vault"
    (vault / "a").mkdir(parents=True)
    (vault / "b").mkdir(parents=True)
    (vault / "a" / "dup.png").write_bytes(b"1")
    (vault / "b" / "dup.png").write_bytes(b"2")
    draft = tmp_path / "draft.md"

    with pytest.raises(article.ArticleValidationError) as excinfo:
        article.enhance_article_html(
            '<h1>T</h1><p>Lead</p><p><img src="dup.png"></p>',
            draft,
            vault,
            [],
            [],
        )
    msg = excinfo.value.errors[0]
    assert "Ambiguous vault image" in msg
    assert str(vault / "a" / "dup.png") in msg
    assert str(vault / "b" / "dup.png") in msg


def test_sanitize_filename_and_slug_edge_cases():
    assert article.sanitize_filename("Pasted image 2025.PNG") == "pasted-image-2025.png"
    assert article.sanitize_filename("a - b.jpg") == "a-b.jpg"
    assert article.sanitize_filename("..png") == "image.png"
    with pytest.raises(ValueError, match="reserved 'index.html'"):
        article.sanitize_filename("Index.HTML")
    with pytest.raises(ValueError, match="Windows-reserved"):
        article.sanitize_filename("CON.png")

    assert article.sanitize_slug("2026-12-31-My Draft!") == "2026-12-31-my-draft"
    with pytest.raises(ValueError):
        article.sanitize_slug("   ")
    with pytest.raises(ValueError):
        article.sanitize_slug("..")
    with pytest.raises(ValueError):
        article.sanitize_slug("a/b")
    with pytest.raises(ValueError, match="Windows-reserved"):
        article.sanitize_slug("NUL")


# --- Datetime parsing tests ---


def test_parse_published_datetime():
    aware = article.parse_published_datetime(
        "2026-12-31T08:30:00+02:00", "Not/A_Real_Zone"
    )
    assert aware == datetime.datetime(
        2026, 12, 31, 8, 30, tzinfo=datetime.timezone(datetime.timedelta(hours=2))
    )

    naive = article.parse_published_datetime("2026-12-31", "America/Chicago")
    assert naive == datetime.datetime(
        2026, 12, 31, 0, 0, tzinfo=ZoneInfo("America/Chicago")
    )

    now_dt = article.parse_published_datetime(None, "America/Chicago")
    assert now_dt.tzinfo == ZoneInfo("America/Chicago")
    assert now_dt.microsecond == 0

    empty_dt = article.parse_published_datetime("", "America/New_York")
    assert empty_dt.tzinfo == ZoneInfo("America/New_York")

    with pytest.raises(ZoneInfoNotFoundError):
        article.parse_published_datetime("2026-12-31", "Invalid/Zone")

    with pytest.raises(ValueError):
        article.parse_published_datetime("not-a-date", "America/Chicago")

    with pytest.raises(ValueError, match="Unrecognized timezone"):
        article.parse_published_datetime("2026-12-31 12:00:00 QQQ", "America/Chicago")


# --- Overwrite, --force, template contract, and advisory check tests ---


def test_overwrite_force_samefile_and_unreferenced_warning(tmp_path, caplog):
    blog_dir = tmp_path / "blog"
    draft_dir = tmp_path / "drafts"
    draft_dir.mkdir()
    img1 = draft_dir / "plot.png"
    img1.write_bytes(b"plot-v1")
    draft = draft_dir / "my-article.md"
    draft.write_text(
        "\ufeff---\r\ndraft: true\r\n---\r\n# My & 2 < 3\r\n\r\nOpening & 2 < 3.\r\n\r\n![Plot](plot.png)\r\n",
        encoding="utf-8",
    )
    published = article.parse_published_datetime("2026-12-31", "America/Chicago")

    # Initial creation succeeds with no unreferenced-file warning.
    with caplog.at_level(logging.WARNING):
        created = article.create_article(
            STARTER_TEMPLATE, draft, published, blog_dir=blog_dir
        )
    assert created.index_path == blog_dir / "2026" / "12" / "31" / "my-article" / "index.html"
    assert len(created.copied_assets) == 1
    assert "Unreferenced file(s)" not in caplog.text

    raw_bytes = created.index_path.read_bytes()
    assert b"\r\n" not in raw_bytes
    assert raw_bytes.endswith(b"\n")
    html_text = raw_bytes.decode("utf-8")
    assert "<title>My &amp; 2 &lt; 3</title>" in html_text
    assert 'content="Opening &amp; 2 &lt; 3."' in html_text

    # Without --force: fails without modifying disk.
    with pytest.raises(FileExistsError, match="--force"):
        article.create_article(STARTER_TEMPLATE, draft, published, blog_dir=blog_dir)

    # Add unrelated sibling file.
    sibling = created.index_path.parent / "custom-diagram.svg"
    sibling.write_text("<svg/>", encoding="utf-8")

    # Failed --force run (missing image) preserves existing index.html and sibling.
    bad_draft = draft_dir / "my-article.md"
    bad_draft.write_text("# Broken\n\nLead.\n\n![Missing](nope.png)\n", encoding="utf-8")
    with pytest.raises(article.ArticleValidationError):
        article.create_article(
            STARTER_TEMPLATE, bad_draft, published, blog_dir=blog_dir, force=True
        )
    assert created.index_path.read_bytes() == raw_bytes
    assert sibling.read_text(encoding="utf-8") == "<svg/>"

    # Failed --force run (StrictUndefined template) preserves existing files.
    bad_tpl = tmp_path / "bad.jinja2"
    bad_tpl.write_text("{{ undefined_var }}", encoding="utf-8")
    draft.write_text("# Fixed\n\nLead.\n\n![Plot](plot.png)\n", encoding="utf-8")
    with pytest.raises(jinja2.UndefinedError):
        article.create_article(
            bad_tpl, draft, published, blog_dir=blog_dir, force=True
        )
    assert created.index_path.read_bytes() == raw_bytes
    assert sibling.read_text(encoding="utf-8") == "<svg/>"

    # Successful --force run overwrites index.html, keeps sibling, and warns about it.
    caplog.clear()
    with caplog.at_level(logging.WARNING):
        article.create_article(
            STARTER_TEMPLATE, draft, published, blog_dir=blog_dir, force=True
        )
    assert sibling.exists()
    assert "custom-diagram.svg" in caplog.text

    # Same-file copy (source already in destination_dir) does not raise SameFileError.
    colocated_draft = created.index_path.parent / "my-article.md"
    colocated_draft.write_text("# SameFile\n\nLead.\n\n![Plot](plot.png)\n", encoding="utf-8")
    article.create_article(
        STARTER_TEMPLATE, colocated_draft, published, blog_dir=blog_dir, force=True
    )


def test_template_include_pre_code_preservation_and_advisory_hentry_warnings(
    tmp_path, caplog
):
    tpl_dir = tmp_path / "templates"
    tpl_dir.mkdir()
    (tpl_dir / "part.html").write_text("<!-- included -->", encoding="utf-8")
    tpl = tpl_dir / "custom.jinja2"
    tpl.write_text(
        '{% include "part.html" %}\n'
        '<article class="h-entry"><time class="dt-published" datetime="not-a-date">x</time>'
        '<div class="e-content">{{ content }}</div></article>\n',
        encoding="utf-8",
    )
    draft = tmp_path / "code-post.md"
    draft.write_text(
        "# Code Post\n\nSee [link](https://example.com) and `inline`.\n\n"
        "```python\ndef f():\n    return 1\n```\n",
        encoding="utf-8",
    )
    published = article.parse_published_datetime("2026-12-31", "America/Chicago")

    with caplog.at_level(logging.WARNING):
        res = article.create_article(tpl, draft, published, blog_dir=tmp_path / "site")

    html = res.index_path.read_text(encoding="utf-8")
    assert "<!-- included -->" in html
    assert "def f():\n    return 1\n" in html
    assert 'See <a href="https://example.com">link</a> and <code>inline</code>.' in html
    assert "failed to parse dt-published" in caplog.text

    # Missing h-entry warns without blocking write.
    plain_tpl = tpl_dir / "plain.jinja2"
    plain_tpl.write_text("<html><body>{{ content }}</body></html>\n", encoding="utf-8")
    caplog.clear()
    with caplog.at_level(logging.WARNING):
        res2 = article.create_article(
            plain_tpl, draft, published, blog_dir=tmp_path / "site2"
        )
    assert res2.index_path.exists()
    assert "missing h-entry" in caplog.text


def test_cli_main_success_and_error_exits(tmp_path, capsys, caplog):
    draft = tmp_path / "cli-post.md"
    draft.write_text("# CLI Title\n\nBody paragraph.\n", encoding="utf-8")
    blog_dir = tmp_path / "blog"
    blog_dir.mkdir()
    # Default template: <blog-dir>/article.jinja2.html
    (blog_dir / "article.jinja2.html").write_text(
        STARTER_TEMPLATE.read_text(encoding="utf-8"), encoding="utf-8"
    )

    ssite.cli.main(
        [
            "article",
            "--blog-dir",
            str(blog_dir),
            "--published-date",
            "2026-12-31",
            str(draft),
        ]
    )
    out = capsys.readouterr().out
    assert "Created" in out
    assert "copied 0 asset(s)" in out

    # Explicit -t/--template override works when blog-dir has no default template.
    blog_dir2 = tmp_path / "blog2"
    ssite.cli.main(
        [
            "article",
            "--blog-dir",
            str(blog_dir2),
            "--published-date",
            "2026-12-31",
            "-t",
            str(STARTER_TEMPLATE),
            str(draft),
        ]
    )
    assert (blog_dir2 / "2026" / "12" / "31" / "cli-post" / "index.html").exists()

    # Missing default template exits 1 cleanly.
    caplog.clear()
    with pytest.raises(SystemExit) as excinfo_missing:
        ssite.cli.main(
            [
                "article",
                "--blog-dir",
                str(tmp_path / "empty-blog"),
                "--published-date",
                "2026-12-31",
                str(draft),
            ]
        )
    assert excinfo_missing.value.code == 1
    assert "article.jinja2.html" in caplog.text

    # Invalid timezone exits 1 cleanly.
    caplog.clear()
    with pytest.raises(SystemExit) as excinfo:
        ssite.cli.main(
            [
                "article",
                "--blog-dir",
                str(blog_dir),
                "--published-timezone",
                "Bad/Zone",
                str(draft),
            ]
        )
    assert excinfo.value.code == 1
    assert caplog.text


# --- Full end-to-end pipeline integration test ---


def test_full_pipeline_article_header_index_and_syndicate_rss(tmp_path, monkeypatch):
    vault = tmp_path / "vault"
    (vault / "attachments").mkdir(parents=True)
    (vault / "attachments" / "Pasted image 2026.png").write_bytes(b"fake-png-bytes")

    draft = tmp_path / "normally-distributed-temps.md"
    draft.write_text(
        "---\n"
        "tags: [weather]\n"
        "---\n"
        "# How normally distributed are temperatures?\n\n"
        "Opening paragraph with [[Weighted average derivation|weighted average]] "
        "and <user@example.com>.\n\n"
        "%%private todo%%\n\n"
        '<a id="sec-1"></a>\n\n'
        "![[Pasted image 2026.png#center|Bell curve]]\n\n"
        "![Inline](data:image/png;base64,AAAA)\n",
        encoding="utf-8",
    )

    site_root = tmp_path / "site"
    published = article.parse_published_datetime("2026-12-31", "America/Chicago")
    created = article.create_article(
        STARTER_TEMPLATE,
        draft,
        published,
        blog_dir=site_root,
        vault_root=vault,
    )

    # 1. ssite.header.replace_header works with 2-space indented <title>.
    header_tpl = jinja2.Template(
        '<!DOCTYPE html>\n<html lang="en">\n<head>\n'
        '  <link rel="canonical" href="{{ rel_canonical }}">'
    )
    updated_html = ssite.header.replace_header(
        str(created.index_path),
        "https://example.com/",
        str(site_root),
        header_tpl,
    )
    assert (
        '<link rel="canonical" href="https://example.com/2026/12/31/normally-distributed-temps/">'
        in updated_html
    )
    created.index_path.write_text(updated_html, encoding="utf-8", newline="\n")

    # 2. ssite.index.extract_summary preserves metadata, p-summary, full content, data:/mailto: URLs, and photos.
    summary = ssite.index.extract_summary(
        str(site_root),
        str(site_root),
        str(created.index_path),
        datetime.datetime(2026, 12, 31),
        created.index_path.read_text(encoding="utf-8"),
    )
    assert summary is not None
    assert summary.name == "How normally distributed are temperatures?"
    assert summary.published == datetime.datetime(
        2026, 12, 31, 0, 0, tzinfo=ZoneInfo("America/Chicago")
    )
    assert "Opening paragraph with weighted average" in (summary.summary or "")
    assert "Opening paragraph with weighted average" in summary.content
    assert 'href="mailto:user@example.com"' in summary.content
    assert 'src="data:image/png;base64,AAAA"' in summary.content
    assert len(summary.photos) == 1
    assert summary.photos[0].src.endswith(
        "/2026/12/31/normally-distributed-temps/pasted-image-2026.png#center"
    )

    # 3. ssite.syndicate.rss handles local #fragment image, data: URI, and <a id="sec-1"></a>.
    import ssite.syndicate as syndicate_pkg

    had_rss_attr = hasattr(syndicate_pkg, "rss")
    orig_rss_attr = getattr(syndicate_pkg, "rss", None)
    monkeypatch.delitem(sys.modules, "ssite.syndicate.rss", raising=False)
    pil_stub = types.ModuleType("PIL")
    pil_stub.Image = types.SimpleNamespace()
    pil_stub.ImageSequence = types.SimpleNamespace()
    monkeypatch.setitem(sys.modules, "PIL", pil_stub)

    try:
        import ssite.syndicate.rss as rss

        monkeypatch.setattr(
            rss,
            "resize_image",
            lambda orig, dst, resize_width=600, is_pixel_art=True: (600, 400),
        )

        rss_out = tmp_path / "syndicate"
        rss_entry = rss.extract_summary(
            str(site_root),
            str(site_root),
            str(created.index_path),
            datetime.datetime(2026, 12, 31),
            created.index_path.read_text(encoding="utf-8"),
            "https://syndicate.example/",
            str(rss_out),
        )
        assert rss_entry is not None
        assert "https://syndicate.example/images/sha256-" in rss_entry.content
        assert 'src="data:image/png;base64,AAAA"' in rss_entry.content
        assert 'href="mailto:user@example.com"' in rss_entry.content
    finally:
        sys.modules.pop("ssite.syndicate.rss", None)
        if had_rss_attr:
            setattr(syndicate_pkg, "rss", orig_rss_attr)
        elif hasattr(syndicate_pkg, "rss"):
            delattr(syndicate_pkg, "rss")
