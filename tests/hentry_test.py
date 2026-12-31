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

from dataclasses import FrozenInstanceError
import datetime
from zoneinfo import ZoneInfo

import bs4
import pytest

import ssite.hentry


def _parse(html):
    return bs4.BeautifulSoup(html, "html.parser")


def test_extract_hentry_iso_datetime_attribute():
    doc = _parse(
        '<article class="h-entry">'
        '<h1 class="p-name">Post</h1>'
        '<time class="dt-published" datetime="2020-05-05T10:30:00-07:00">May 5</time>'
        '<div class="p-content">Body</div>'
        "</article>"
    )
    entry = ssite.hentry.extract_hentry(
        "2020/05/05/post/", datetime.datetime(2020, 5, 5), doc
    )
    assert entry.published == datetime.datetime(
        2020, 5, 5, 10, 30, tzinfo=datetime.timezone(datetime.timedelta(hours=-7))
    )


def test_extract_hentry_empty_datetime_attr_falls_back_to_inner_text():
    doc = _parse(
        '<article class="h-entry">'
        '<h1 class="p-name">Post</h1>'
        '<time class="dt-published" datetime="">\n  May 5, 2020\n</time>'
        '<div class="p-content">Body</div>'
        "</article>"
    )
    entry = ssite.hentry.extract_hentry(
        "2020/05/05/post/", datetime.datetime(2020, 5, 5), doc
    )
    assert entry.published == datetime.datetime(
        2020, 5, 5, tzinfo=ZoneInfo("America/Los_Angeles")
    )


def test_extract_hentry_nested_tags_in_dt_published():
    doc = _parse(
        '<article class="h-entry">'
        '<h1 class="p-name">Post</h1>'
        '<span class="dt-published"><span>2020-05-05</span> <span>08:15:00</span></span>'
        '<div class="p-content">Body</div>'
        "</article>"
    )
    entry = ssite.hentry.extract_hentry(
        "2020/05/05/post/", datetime.datetime(2020, 5, 5), doc
    )
    assert entry.published == datetime.datetime(
        2020, 5, 5, 8, 15, tzinfo=ZoneInfo("America/Los_Angeles")
    )


def test_extract_hentry_mixed_dates_sort_without_type_error():
    doc_aware = _parse(
        '<article class="h-entry"><h1 class="p-name">A</h1>'
        '<time class="dt-published" datetime="2020-05-05T12:00:00Z">May 5</time>'
        '<div class="p-content">A</div></article>'
    )
    doc_fallback = _parse(
        '<article class="h-entry"><h1 class="p-name">B</h1>'
        '<div class="p-content">B</div></article>'
    )
    entry_a = ssite.hentry.extract_hentry(
        "2020/05/05/a/", datetime.datetime(2020, 5, 5), doc_aware
    )
    entry_b = ssite.hentry.extract_hentry(
        "2020/05/05/b/", datetime.datetime(2020, 5, 5), doc_fallback
    )
    ordered = sorted([entry_a, entry_b], key=lambda e: (e.published, e.path))
    assert [e.name for e in ordered] == ["B", "A"]


def test_extract_hentry_unclosed_p_and_root_vs_content_photos():
    doc = _parse(
        '<!DOCTYPE html><article class="h-entry">'
        '<h1 class="p-name">Art</h1>'
        '<img class="u-photo" src="/root.png" alt="root">'
        '<div class="e-content">'
        "<p>Line 1\n<p>Line 2\n"
        '<img class="u-photo pixel-art" src="/in-content.png" alt="inline">'
        "</div>"
    )
    entry = ssite.hentry.extract_hentry(
        "2020/05/05/art/", datetime.datetime(2020, 5, 5), doc
    )
    assert entry is not None
    assert "Line 1" in entry.content
    assert "Line 2" in entry.content
    assert len(entry.photos) == 2
    assert entry.photos[0].src == "/root.png"
    assert entry.photos[0].is_in_content is False
    assert entry.photos[1].src == "/in-content.png"
    assert entry.photos[1].is_in_content is True
    assert entry.photos[1].is_pixel_art is True


def test_extract_hentry_p_name_with_inline_markup_and_untitled_notes():
    doc_inline_title = _parse(
        '<article class="h-entry">'
        '<h1 class="p-name">Using <code>ssite</code> <em>well</em></h1>'
        '<div class="e-content"><p>Body</p></div>'
        "</article>"
    )
    entry = ssite.hentry.extract_hentry(
        "2020/05/05/post/", datetime.datetime(2020, 5, 5), doc_inline_title
    )
    assert entry.name == "Using ssite well"

    doc_no_p_name = _parse(
        '<article class="h-entry">'
        '<div class="e-content"><p>Just a note</p></div>'
        "</article>"
    )
    entry_no_name = ssite.hentry.extract_hentry(
        "2020/05/05/note/", datetime.datetime(2020, 5, 5), doc_no_p_name
    )
    assert entry_no_name is not None
    assert entry_no_name.name is None
    assert entry_no_name.content_text == "Just a note"

    doc_colocated = _parse(
        '<article class="h-entry">'
        '<div class="p-name e-content"><p>Co-located note</p></div>'
        "</article>"
    )
    entry_colocated = ssite.hentry.extract_hentry(
        "2020/05/05/note2/", datetime.datetime(2020, 5, 5), doc_colocated
    )
    assert entry_colocated is not None
    assert entry_colocated.name is None


def test_extract_hentry_p_content_escapes_html_and_preserves_inline_tags():
    doc = _parse(
        '<article class="h-entry">'
        '<div class="p-content">AT&amp;T <em>&lt;3</em> "quotes"</div>'
        "</article>"
    )
    entry = ssite.hentry.extract_hentry(
        "2020/05/05/note/", datetime.datetime(2020, 5, 5), doc
    )
    assert entry is not None
    assert entry.content == "AT&amp;T &lt;3 &quot;quotes&quot;"
    assert entry.content_text == 'AT&T <3 "quotes"'


def test_extract_author_variants_and_nested_pruning():
    # Implied h-card link with Unicode name and pixel-art avatar.
    doc_implied = _parse(
        '<article class="h-entry">'
        '<a href="/" rel="author" class="p-author h-card">'
        '<img class="u-photo u-pixel-art" src="/avatar.png" alt="Avatar"> Tim Sweña'
        "</a>"
        '<div class="e-content"><p>Hi</p></div>'
        "</article>"
    )
    entry_implied = ssite.hentry.extract_hentry(
        "2020/05/05/a/", datetime.datetime(2020, 5, 5), doc_implied
    )
    assert entry_implied.author == ssite.hentry.Author(
        name="Tim Sweña",
        url="/",
        photo=ssite.hentry.Photo(
            id=None,
            src="/avatar.png",
            alt="Avatar",
            is_pixel_art=True,
            is_thumbnail=False,
            is_in_content=False,
        ),
    )
    # Author avatar must not leak into entry photos.
    assert entry_implied.photos == ()

    # Explicit h-card with bio (p-note) and nested p-org h-card excluded.
    doc_explicit = _parse(
        '<article class="h-entry">'
        '<div class="p-author h-card">'
        '<span class="p-name">Ada Lovelace</span>'
        '<a class="u-url" href=""></a>'
        '<a class="u-url" href="https://ada.example/">site</a>'
        '<img class="u-photo" src="/ada.png" alt="Ada">'
        '<p class="p-note">Mathematician bio</p>'
        '<span class="p-org h-card"><span class="p-name">Engine Co</span>'
        '<a class="u-url" href="https://org.example/">org</a></span>'
        "</div>"
        '<div class="e-content"><p>Note</p></div>'
        "</article>"
    )
    entry_explicit = ssite.hentry.extract_hentry(
        "2020/05/05/b/", datetime.datetime(2020, 5, 5), doc_explicit
    )
    assert entry_explicit.author == ssite.hentry.Author(
        name="Ada Lovelace",
        url="https://ada.example/",
        photo=ssite.hentry.Photo(id=None, src="/ada.png", alt="Ada"),
    )

    # Plain p-author without h-card (and empty href normalized to None).
    doc_plain = _parse(
        '<article class="h-entry">'
        '<a class="p-author" href="   ">Guest Writer</a>'
        '<div class="e-content"><p>Note</p></div>'
        "</article>"
    )
    entry_plain = ssite.hentry.extract_hentry(
        "2020/05/05/c/", datetime.datetime(2020, 5, 5), doc_plain
    )
    assert entry_plain.author == ssite.hentry.Author(
        name="Guest Writer", url=None, photo=None
    )

    # Missing p-author returns None.
    doc_none = _parse(
        '<article class="h-entry"><div class="e-content"><p>Note</p></div></article>'
    )
    entry_none = ssite.hentry.extract_hentry(
        "2020/05/05/d/", datetime.datetime(2020, 5, 5), doc_none
    )
    assert entry_none.author is None

    # Ignores p-author inside nested h-cite and h-entry replies.
    doc_nested = _parse(
        '<article class="h-entry">'
        '<div class="u-in-reply-to h-cite">'
        '<a class="p-author h-card" href="https://quoted.example/">Quoted Author</a>'
        "</div>"
        '<article class="h-entry">'
        '<span class="p-author">Reply Author</span>'
        "</article>"
        '<span class="p-author">Real Author</span>'
        '<div class="e-content"><p>Reply body</p></div>'
        "</article>"
    )
    entry_nested = ssite.hentry.extract_hentry(
        "2020/05/05/e/", datetime.datetime(2020, 5, 5), doc_nested
    )
    assert entry_nested.author == ssite.hentry.Author(name="Real Author")


def test_pruned_entry_lookup_ignores_author_hcard_name_and_published():
    doc = _parse(
        '<article class="h-entry">'
        '<div class="p-author h-card">'
        '<span class="p-name">Author Name</span>'
        '<time class="dt-published" datetime="2000-01-01">Jan 1, 2000</time>'
        "</div>"
        '<div class="e-content"><p>Untitled note</p></div>'
        "</article>"
    )
    entry = ssite.hentry.extract_hentry(
        "2020/05/05/note/", datetime.datetime(2020, 5, 5), doc
    )
    assert entry.name is None
    assert entry.published == datetime.datetime(
        2020, 5, 5, tzinfo=ZoneInfo("America/Los_Angeles")
    )
    assert entry.author == ssite.hentry.Author(name="Author Name")


def test_extract_photos_wrapped_pruned_and_missing_src():
    doc = _parse(
        '<article class="h-entry">'
        '<a class="p-author h-card" href="/">'
        '<img class="u-photo" src="/avatar.png" alt="Avatar"> Tim'
        "</a>"
        '<figure><a href="/full.png"><img id="p1" class="u-photo" src="/wrapped.png" alt="Wrapped"></a></figure>'
        '<img class="u-photo" alt="Missing src">'
        '<img class="u-photo" src="   " alt="Blank src">'
        '<div class="e-content">'
        '<p><img class="u-photo u-pixel-art" src="/inside.png" alt="Inside"></p>'
        '<div class="h-cite"><img class="u-photo" src="/quoted.png" alt="Quoted"></div>'
        "</div>"
        "</article>"
    )
    entry = ssite.hentry.extract_hentry(
        "2020/05/05/art/", datetime.datetime(2020, 5, 5), doc
    )
    assert entry.photos == (
        ssite.hentry.Photo(
            id="p1",
            src="/wrapped.png",
            alt="Wrapped",
            is_pixel_art=False,
            is_thumbnail=False,
            is_in_content=False,
        ),
        ssite.hentry.Photo(
            id=None,
            src="/inside.png",
            alt="Inside",
            is_pixel_art=True,
            is_thumbnail=False,
            is_in_content=True,
        ),
    )


def test_extract_plain_text_blocks_punctuation_scripts_crlf_and_empty():
    doc = _parse(
        '<div class="e-content">'
        "<!-- hidden comment -->"
        "<script>const x = 1;</script>"
        "<style>.foo { color: red; }</style>"
        '<p>Hello, <a href="/x">world</a>.\r\n  Indented &amp; "quoted".</p>\r\n'
        "<p>Line 1<br>Line 2</p>"
        "</div>"
    )
    assert (
        ssite.hentry.extract_plain_text(doc.find(class_="e-content"))
        == 'Hello, world. Indented & "quoted".\n\nLine 1\nLine 2'
    )

    img_only = _parse('<div class="e-content"><img src="/pic.png"></div>')
    assert ssite.hentry.extract_plain_text(img_only.find(class_="e-content")) == ""
    assert ssite.hentry.extract_plain_text(None) == ""


def test_dataclasses_are_frozen():
    photo = ssite.hentry.Photo(id=None, src="/a.png")
    author = ssite.hentry.Author(name="Tim", url="/", photo=photo)
    entry = ssite.hentry.HEntry(
        name=None,
        published=datetime.datetime(2020, 5, 5, tzinfo=ZoneInfo("UTC")),
        path="2020/05/05/a/",
        content="<p>Hi</p>",
        summary=None,
        photos=(photo,),
        author=author,
        content_text="Hi",
    )
    with pytest.raises(FrozenInstanceError):
        photo.src = "/b.png"
    with pytest.raises(FrozenInstanceError):
        author.name = "Other"
    with pytest.raises(FrozenInstanceError):
        entry.name = "Title"
