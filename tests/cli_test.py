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

import builtins
import datetime
import sys
import types
from zoneinfo import ZoneInfo

import pytest

import ssite
import ssite.cli


def _block_pil(monkeypatch):
    monkeypatch.delitem(sys.modules, "ssite.syndicate.rss", raising=False)
    monkeypatch.delitem(sys.modules, "PIL", raising=False)
    real_import = builtins.__import__

    def fake_import(name, globals=None, locals=None, fromlist=(), level=0):
        if name == "PIL" or name.startswith("PIL."):
            raise ModuleNotFoundError("No module named 'PIL'", name="PIL")
        return real_import(name, globals, locals, fromlist, level)

    monkeypatch.setattr(builtins, "__import__", fake_import)


def test_cli_help_exits_zero(capsys):
    with pytest.raises(SystemExit) as excinfo:
        ssite.cli.main(["--help"])
    assert excinfo.value.code == 0
    captured = capsys.readouterr()
    assert "article" in captured.out
    assert "index" in captured.out
    assert "header" in captured.out
    assert "syndicate" in captured.out


def test_cli_article_help_exits_zero(capsys):
    with pytest.raises(SystemExit) as excinfo:
        ssite.cli.main(["article", "--help"])
    assert excinfo.value.code == 0
    out = capsys.readouterr().out
    assert "--blog-dir" in out
    assert "--published-date" in out
    assert "--published-timezone" in out
    assert "--vault-root" in out
    assert "--source-root" in out
    assert "--template" in out
    assert "--force" in out


def test_cli_version_prints_version(capsys):
    with pytest.raises(SystemExit) as excinfo:
        ssite.cli.main(["--version"])
    assert excinfo.value.code == 0
    captured = capsys.readouterr()
    assert ssite.__version__ in captured.out


def test_cli_no_args_exits_two(capsys):
    with pytest.raises(SystemExit) as excinfo:
        ssite.cli.main([])
    assert excinfo.value.code == 2
    assert "required" in capsys.readouterr().err


def test_cli_syndicate_no_subcommand_exits_two(capsys):
    with pytest.raises(SystemExit) as excinfo:
        ssite.cli.main(["syndicate"])
    assert excinfo.value.code == 2
    assert "required" in capsys.readouterr().err


def test_cli_syndicate_rss_help_succeeds_without_pillow(monkeypatch, capsys):
    _block_pil(monkeypatch)
    with pytest.raises(SystemExit) as excinfo:
        ssite.cli.main(["syndicate", "rss", "--help"])
    assert excinfo.value.code == 0
    assert "--output_dir" in capsys.readouterr().out


def test_cli_syndicate_rss_missing_pillow_prints_install_hint(
    tmp_path, monkeypatch, capsys
):
    _block_pil(monkeypatch)
    monkeypatch.chdir(tmp_path)
    with pytest.raises(SystemExit) as excinfo:
        ssite.cli.main(["syndicate", "rss", str(tmp_path)])
    assert excinfo.value.code == 1
    err = capsys.readouterr().err
    assert 'uvx --from "ssite[syndicate]"' in err
    assert 'pip install "ssite[syndicate]"' in err
    assert not (tmp_path / "syndicate").exists()


def test_rss_extract_summary_posix_trailing_slash(monkeypatch):
    monkeypatch.delitem(sys.modules, "ssite.syndicate.rss", raising=False)
    pil_stub = types.ModuleType("PIL")
    pil_stub.Image = types.SimpleNamespace()
    pil_stub.ImageSequence = types.SimpleNamespace()
    monkeypatch.setitem(sys.modules, "PIL", pil_stub)

    import ssite.syndicate.rss as rss

    entry = rss.extract_summary(
        "site-root",
        "site-root/blog-root",
        "site-root/blog-root/2016/05/05/note/index.html",
        datetime.datetime(2016, 5, 5),
        (
            '<!DOCTYPE html><article class="h-entry">'
            '<span class="p-name">Hello</span>'
            '<div class="p-content">Body</div></article>'
        ),
        "https://syndicate.example/",
        "syndicate",
    )
    assert entry.path == "2016/05/05/note/"
    assert entry.published == datetime.datetime(
        2016, 5, 5, tzinfo=ZoneInfo("America/Los_Angeles")
    )


def test_rss_syndicate_images_photo_attributes_and_missing_src(tmp_path, monkeypatch):
    monkeypatch.delitem(sys.modules, "ssite.syndicate.rss", raising=False)
    pil_stub = types.ModuleType("PIL")
    pil_stub.Image = types.SimpleNamespace()
    pil_stub.ImageSequence = types.SimpleNamespace()
    monkeypatch.setitem(sys.modules, "PIL", pil_stub)

    import bs4
    import ssite.syndicate.rss as rss

    post_dir = tmp_path / "2020" / "05" / "05" / "art"
    post_dir.mkdir(parents=True)
    (post_dir / "art.png").write_bytes(b"pixel-art-bytes")
    (post_dir / "thumb.png").write_bytes(b"thumbnail-bytes")
    output_dir = tmp_path / "syndicate"

    resize_calls = []

    def fake_resize(original_path, resized_path, resize_width=600, is_pixel_art=True):
        resize_calls.append((original_path, is_pixel_art))
        return (600, 600)

    monkeypatch.setattr(rss, "resize_image", fake_resize)

    soup = bs4.BeautifulSoup(
        '<article class="h-entry">'
        '<img class="u-pixel-art" src="art.png">'
        '<img class="thumbnail" src="thumb.png">'
        '<img alt="missing src">'
        '<img src="   ">'
        "</article>",
        "html.parser",
    )

    rss.syndicate_images(
        soup,
        "https://syndicate.example/",
        str(output_dir),
        str(tmp_path),
        str(post_dir / "index.html"),
    )

    assert len(resize_calls) == 1
    assert resize_calls[0][0].endswith("art.png")
    assert resize_calls[0][1] is True

    imgs = soup.find_all("img")
    assert imgs[0]["src"].startswith("https://syndicate.example/images/sha256-")
    assert imgs[0]["src"].endswith("/resized-600px.png")
    assert imgs[0]["width"] == "600"
    assert imgs[0]["height"] == "600"
    assert imgs[1]["src"].endswith("/original.png")
    assert not imgs[2].has_attr("src")
    assert imgs[3]["src"] == "   "
