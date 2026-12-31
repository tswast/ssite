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
from zoneinfo import ZoneInfo

import bs4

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
    entry = ssite.hentry.extract_hentry("2020/05/05/post/", datetime.datetime(2020, 5, 5), doc)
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
    entry = ssite.hentry.extract_hentry("2020/05/05/post/", datetime.datetime(2020, 5, 5), doc)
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
    entry = ssite.hentry.extract_hentry("2020/05/05/post/", datetime.datetime(2020, 5, 5), doc)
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
    entry_a = ssite.hentry.extract_hentry("2020/05/05/a/", datetime.datetime(2020, 5, 5), doc_aware)
    entry_b = ssite.hentry.extract_hentry("2020/05/05/b/", datetime.datetime(2020, 5, 5), doc_fallback)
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
    entry = ssite.hentry.extract_hentry("2020/05/05/art/", datetime.datetime(2020, 5, 5), doc)
    assert entry is not None
    assert "Line 1" in entry.content
    assert "Line 2" in entry.content
    assert len(entry.photos) == 2
    assert entry.photos[0]["src"] == "/root.png"
    assert entry.photos[0]["is_in_content"] is False
    assert entry.photos[1]["src"] == "/in-content.png"
    assert entry.photos[1]["is_in_content"] is True
    assert entry.photos[1]["is_pixel_art"] is True
