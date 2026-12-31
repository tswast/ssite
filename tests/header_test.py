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
import subprocess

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


def test_replace_header_accepts_indented_title(tmp_path):
    page = tmp_path / "blog" / "post" / "index.html"
    page.parent.mkdir(parents=True)
    page.write_text(
        "<!DOCTYPE html>\n<head>\n  <meta charset=\"utf-8\">\n"
        "  <title>Indented Title</title>\n</head>\n<body>Body</body>\n",
        encoding="utf-8",
    )

    got = ssite.header.replace_header(
        str(page), "https://example.com/", str(tmp_path), TEMPLATE
    )
    assert '<link rel="canonical" href="https://example.com/blog/post/">' in got
    assert "\n  <title>Indented Title</title>\n</head>\n<body>Body</body>\n" in got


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


def test_header_main_accepts_directory_and_skips_ignored_dirs(tmp_path):
    template_path = tmp_path / "header.html.jinja2"
    template_path.write_text(
        '<!DOCTYPE html>\n<link rel="canonical" href="{{ rel_canonical }}">',
        encoding="utf-8",
    )

    root_index = tmp_path / "index.html"
    root_index.write_text("OLD\n<title>Home</title>\n", encoding="utf-8")
    nested = tmp_path / "blog" / "post" / "index.htm"
    nested.parent.mkdir(parents=True)
    nested.write_text("OLD\n<title>Post</title>\n", encoding="utf-8")
    venv_html = tmp_path / ".venv" / "ignored.html"
    venv_html.parent.mkdir(parents=True)
    venv_html.write_text("NO TITLE HERE\n", encoding="utf-8")
    jinja_template = tmp_path / "note.jinja2.html"
    jinja_template.write_text("OLD-TEMPLATE\n<title>{{ title }}</title>\n", encoding="utf-8")
    j2_template = tmp_path / "article.j2.htm"
    j2_template.write_text("OLD-J2\n<title>{{ title }}</title>\n", encoding="utf-8")

    args = argparse.Namespace(
        site="https://example.com/",
        site_root=str(tmp_path),
        template_path=str(template_path),
        content_path=[str(tmp_path)],
        git_changed=False,
    )
    ssite.header.main(args)

    assert '<link rel="canonical" href="https://example.com/">' in root_index.read_text(
        encoding="utf-8"
    )
    assert (
        '<link rel="canonical" href="https://example.com/blog/post/">'
        in nested.read_text(encoding="utf-8")
    )
    assert venv_html.read_text(encoding="utf-8") == "NO TITLE HERE\n"
    assert (
        jinja_template.read_text(encoding="utf-8")
        == "OLD-TEMPLATE\n<title>{{ title }}</title>\n"
    )
    assert (
        j2_template.read_text(encoding="utf-8")
        == "OLD-J2\n<title>{{ title }}</title>\n"
    )


def test_header_main_git_changed_only_updates_modified_and_untracked(tmp_path):
    subprocess.run(["git", "init"], cwd=tmp_path, check=True, capture_output=True)
    subprocess.run(
        ["git", "config", "user.email", "test@example.com"],
        cwd=tmp_path,
        check=True,
        capture_output=True,
    )
    subprocess.run(
        ["git", "config", "user.name", "Test User"],
        cwd=tmp_path,
        check=True,
        capture_output=True,
    )

    template_path = tmp_path / "header.html.jinja2"
    template_path.write_text(
        '<!DOCTYPE html>\n<link rel="canonical" href="{{ rel_canonical }}">',
        encoding="utf-8",
    )

    unchanged = tmp_path / "unchanged.html"
    unchanged.write_text("OLD-UNCHANGED\n<title>Unchanged</title>\n", encoding="utf-8")
    modified = tmp_path / "modified.html"
    modified.write_text("OLD-MODIFIED\n<title>Modified</title>\n", encoding="utf-8")

    subprocess.run(["git", "add", "."], cwd=tmp_path, check=True, capture_output=True)
    subprocess.run(
        ["git", "commit", "-m", "initial"],
        cwd=tmp_path,
        check=True,
        capture_output=True,
    )

    # Modify one tracked file and add one untracked file in a new directory.
    modified.write_text(
        "OLD-MODIFIED\n<title>Modified</title>\n<p>Edited</p>\n", encoding="utf-8"
    )
    untracked = tmp_path / "2026" / "12" / "30" / "new" / "index.html"
    untracked.parent.mkdir(parents=True)
    untracked.write_text("OLD-NEW\n<title>New</title>\n", encoding="utf-8")

    args = argparse.Namespace(
        site="https://example.com/",
        site_root=str(tmp_path),
        template_path=str(template_path),
        content_path=[str(tmp_path)],
        git_changed=True,
    )
    ssite.header.main(args)

    assert unchanged.read_text(encoding="utf-8").startswith("OLD-UNCHANGED\n")
    assert (
        '<link rel="canonical" href="https://example.com/modified.html">'
        in modified.read_text(encoding="utf-8")
    )
    assert (
        '<link rel="canonical" href="https://example.com/2026/12/30/new/">'
        in untracked.read_text(encoding="utf-8")
    )


def test_header_main_git_changed_outside_git_repo_exits_nonzero(tmp_path, caplog):
    template_path = tmp_path / "header.html.jinja2"
    template_path.write_text("<!DOCTYPE html>", encoding="utf-8")
    page = tmp_path / "index.html"
    page.write_text("OLD\n<title>T</title>\n", encoding="utf-8")

    args = argparse.Namespace(
        site="https://example.com/",
        site_root=str(tmp_path),
        template_path=str(template_path),
        content_path=[str(tmp_path)],
        git_changed=True,
    )
    with pytest.raises(SystemExit) as excinfo:
        ssite.header.main(args)

    assert excinfo.value.code == 1
    assert "Failed to query git status" in caplog.text
