# Copyright 2018, The Ssite Authors.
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

"""Extract structured h-entry metadata for a post.

Note: this module does not parse all microformats. It also does not use the
canonical parsing format. Instead, it extracts only what is needed to render
indexes for static sites using ssite.
"""

from dataclasses import dataclass
import datetime
import html
import logging
import re
from zoneinfo import ZoneInfo

import bs4
import dateutil.parser


logger = logging.getLogger(__name__)

_BLOCK_TAGS = frozenset(
    {"p", "div", "li", "blockquote", "pre", "h1", "h2", "h3", "h4", "h5", "h6", "hr"}
)
_SKIP_TAGS = frozenset({"script", "style"})


@dataclass(frozen=True)
class Photo:
    id: str | None
    src: str
    alt: str = ""
    is_pixel_art: bool = False
    is_thumbnail: bool = False
    is_in_content: bool = False
    width: str | None = None
    height: str | None = None


@dataclass(frozen=True)
class Author:
    name: str | None = None
    url: str | None = None
    photo: Photo | None = None


@dataclass(frozen=True)
class HEntry:
    name: str | None
    published: datetime.datetime
    path: str
    content: str
    summary: str | None
    photos: tuple[Photo, ...]
    author: Author | None = None
    content_text: str = ""


def photo_template(photo_elem, is_in_content=False) -> Photo | None:
    src = (photo_elem.attrs.get("src") or "").strip()
    if not src:
        return None
    classes = photo_elem.attrs.get("class", [])
    is_pixel_art = "u-pixel-art" in classes or "pixel-art" in classes
    is_thumbnail = "thumbnail" in classes
    return Photo(
        id=photo_elem.attrs.get("id"),
        src=src,
        alt=photo_elem.attrs.get("alt", ""),
        is_pixel_art=is_pixel_art,
        is_thumbnail=is_thumbnail,
        is_in_content=is_in_content,
        width=photo_elem.attrs.get("width"),
        height=photo_elem.attrs.get("height"),
    )


def _has_microformat_root(tag) -> bool:
    return any(cls.startswith("h-") for cls in tag.attrs.get("class", []))


def _iter_owned_elements(root):
    """Yield descendant Tags in document order without descending into nested h-* roots."""
    for child in root.children:
        if isinstance(child, bs4.Tag):
            yield child
            if not _has_microformat_root(child):
                yield from _iter_owned_elements(child)


def _find_entry_prop(root, *class_names):
    """Return the first non-nested-h-* descendant matching class_names in priority order."""
    for class_name in class_names:
        for tag in _iter_owned_elements(root):
            if not _has_microformat_root(tag) and class_name in tag.attrs.get(
                "class", []
            ):
                return tag
    return None


def _normalize_inline_text(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def extract_plain_text(elem) -> str:
    """Extract normalized plain text from a BeautifulSoup element."""
    if elem is None:
        return ""

    parts: list[str] = []

    def _walk(node):
        for child in node.children:
            if isinstance(
                child,
                (bs4.Comment, bs4.ProcessingInstruction, bs4.Declaration),
            ):
                continue
            if isinstance(child, bs4.NavigableString):
                text = str(child).replace("\r\n", "\n").replace("\r", "\n")
                parts.append(re.sub(r"\s+", " ", text))
            elif isinstance(child, bs4.Tag):
                tag_name = (child.name or "").lower()
                if tag_name in _SKIP_TAGS:
                    continue
                if tag_name == "br":
                    parts.append("\n")
                elif tag_name in _BLOCK_TAGS:
                    parts.append("\n\n")
                    _walk(child)
                    parts.append("\n\n")
                else:
                    _walk(child)

    _walk(elem)
    text = "".join(parts)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r" *\n *", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def extract_author(entry) -> Author | None:
    """Extract p-author / h-card metadata owned by entry."""
    p_author = None
    for tag in _iter_owned_elements(entry):
        if "p-author" in tag.attrs.get("class", []):
            p_author = tag
            break
    if p_author is None:
        return None

    h_card = None
    if "h-card" in p_author.attrs.get("class", []):
        h_card = p_author
    else:
        for tag in _iter_owned_elements(p_author):
            if "h-card" in tag.attrs.get("class", []):
                h_card = tag
                break

    if h_card is not None:
        name_elem = _find_entry_prop(h_card, "p-name")
        if name_elem is not None:
            name = _normalize_inline_text(name_elem.get_text()) or None
        else:
            name = _normalize_inline_text(h_card.get_text()) or None

        url = None
        for tag in _iter_owned_elements(h_card):
            if not _has_microformat_root(tag) and "u-url" in tag.attrs.get("class", []):
                href = (tag.attrs.get("href") or "").strip()
                if href:
                    url = href
                    break
        if url is None and h_card.name == "a":
            url = (h_card.attrs.get("href") or "").strip() or None
        if url is None:
            for child in h_card.children:
                if (
                    isinstance(child, bs4.Tag)
                    and not _has_microformat_root(child)
                    and child.name == "a"
                ):
                    href = (child.attrs.get("href") or "").strip()
                    if href:
                        url = href
                        break

        photo = None
        for tag in _iter_owned_elements(h_card):
            if not _has_microformat_root(tag) and "u-photo" in tag.attrs.get(
                "class", []
            ):
                photo = photo_template(tag, is_in_content=False)
                if photo is not None:
                    break
        if photo is None and h_card.name == "a":
            for tag in _iter_owned_elements(h_card):
                if not _has_microformat_root(tag) and tag.name == "img":
                    photo = photo_template(tag, is_in_content=False)
                    if photo is not None:
                        break
    else:
        name = _normalize_inline_text(p_author.get_text()) or None
        url = (
            (p_author.attrs.get("href") or "").strip() or None
            if p_author.name == "a"
            else None
        )
        photo = None

    if name is None and url is None and photo is None:
        return None
    return Author(name=name, url=url, photo=photo)


def extract_photos(entry, content_elem) -> tuple[Photo, ...]:
    """Extract u-photo elements owned by entry (excluding nested h-* roots)."""
    photos = []
    for tag in _iter_owned_elements(entry):
        if _has_microformat_root(tag) or "u-photo" not in tag.attrs.get("class", []):
            continue
        is_in_content = content_elem is not None and (
            tag is content_elem
            or any(parent is content_elem for parent in tag.parents)
        )
        photo = photo_template(tag, is_in_content=is_in_content)
        if photo is not None:
            photos.append(photo)
    return tuple(photos)


def extract_hentry(path, path_date, doc, default_timezone="America/Los_Angeles"):
    # Find the first h-entry.
    # Getting just the first h-entry skips any inline replies.
    entry = doc.find(class_="h-entry")
    if not entry:
        logger.warning(f"Skipping {path} because missing h-entry")
        return None

    title_elem = _find_entry_prop(entry, "p-name")
    title = None
    if (
        title_elem is not None
        and "e-content" not in title_elem.attrs.get("class", [])
        and "p-content" not in title_elem.attrs.get("class", [])
    ):
        title = _normalize_inline_text(title_elem.get_text()) or None

    # If there is a published element, parse the datetime from that, otherwise,
    # use the datetime from the filepath.
    published_elem = _find_entry_prop(entry, "dt-published")
    published = None
    if published_elem:
        raw_published = (
            published_elem.get("datetime") or published_elem.get_text().strip()
        )
        if raw_published:
            published = dateutil.parser.parse(raw_published)

    if published and published.date() != path_date.date():
        logger.warning(f"Date in {path} doesn't match dt-published {published}")

    date = published or path_date
    if date.tzinfo is None:
        date = date.replace(tzinfo=ZoneInfo(default_timezone))

    content = None
    content_elem = _find_entry_prop(entry, "e-content")
    if content_elem is not None:
        content = content_elem.decode_contents()
    else:
        content_elem = _find_entry_prop(entry, "p-content")
        if content_elem is not None:
            content = html.escape(content_elem.get_text())

    if content is None:
        logger.warning(f"Skipping {path} because has no e-content or p-content")
        return None

    summary = None
    summary_elem = _find_entry_prop(entry, "e-summary", "p-summary")
    if summary_elem is not None:
        summary = summary_elem.decode_contents()

    author = extract_author(entry)
    photos = extract_photos(entry, content_elem)
    content_text = extract_plain_text(content_elem)

    return HEntry(
        title,
        date,
        path,
        content,
        summary=summary,
        photos=photos,
        author=author,
        content_text=content_text,
    )
