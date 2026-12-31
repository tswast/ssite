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

"""Utilities for finding blog entries."""

import collections
import datetime
import os
import os.path
from pathlib import Path
import re
import urllib.parse


BlogPath = collections.namedtuple("BlogPath", ["path", "published"])


def is_external_or_scheme_url(target_path: str) -> bool:
    """Return True if ``target_path`` is a protocol-relative or URI-scheme URL."""
    raw = target_path.strip()
    if not raw:
        return False
    if raw.startswith("//"):
        return True
    parsed = urllib.parse.urlsplit(raw)
    return bool(parsed.netloc) or len(parsed.scheme) > 1


def calculate_filepath(site_root_path, content_path, target_path):
    raw = target_path.strip()
    if not raw or is_external_or_scheme_url(raw):
        return None

    parsed = urllib.parse.urlsplit(raw)
    decoded_path = urllib.parse.unquote(parsed.path)
    if not decoded_path:
        return None

    # Site-relative?
    if decoded_path.startswith("/"):
        return os.path.join(site_root_path, decoded_path.lstrip("/"))

    # Content-relative?
    return os.path.join(os.path.dirname(content_path), decoded_path)


def calculate_absolute_url(prefix, site_root_path, content_path, target_path):
    # Already absolute, scheme-bearing (data:, mailto:, etc.), or protocol-relative?
    if is_external_or_scheme_url(target_path):
        return target_path

    if prefix and not prefix.endswith("/"):
        prefix = f"{prefix}/"

    # Already site-relative?
    if target_path.startswith("/"):
        return f"{prefix}{target_path[1:]}"

    fs_target_path = os.path.join(os.path.dirname(content_path), target_path)
    relative_path = os.path.relpath(fs_target_path, start=site_root_path).replace(
        os.sep, "/"
    )
    if relative_path == ".":
        relative_path = ""
    if relative_path and target_path.endswith("/"):
        relative_path += "/"
    return f"{prefix}{relative_path}"


def find_paths(indexed_dir):
    """Find all the blog entry paths in a directory.

    Returns:
        Iterable[BlogPath]: An iterable of blog paths.
    """
    return blogfiles(flatten_dir(indexed_dir))


def flatten_dir(initial_path):
    """Return a flattened list of files in ``initial_path`` directory.

    Output paths are POSIX-style paths relative to ``initial_path``.
    """
    base_path = Path(initial_path)

    for root, dirs, files in os.walk(initial_path):
        # We can modify "dirs" in-place to skip paths that don't
        # match the expected pattern.
        # http://docs.python.org/3/library/os.html#os.walk
        # Use this to filter out version-control directories.
        dirs_set = set(dirs)
        ignored_dirs = [".bzr", ".dat", ".hg", ".git", ".svn"]
        for ignored_dir in ignored_dirs:
            if ignored_dir in dirs_set:
                dirs.remove(ignored_dir)

        dirs.sort()
        files.sort()

        for file_path in files:
            yield Path(root, file_path).relative_to(base_path).as_posix()


def blogfiles(filepaths):
    # Match all files in the subdirectory to see if they match the pattern for
    # blog posts.
    pattern = re.compile(r"([0-9]+)/([0-9]+)/([0-9]+)/.*/index.html$")

    for filepath in filepaths:
        # Try to match the pattern to find blog posts.
        match = pattern.match(filepath)
        if match:
            year, month, day = match.groups()
            yield BlogPath(
                filepath,
                datetime.datetime(
                    int(year, base=10), int(month, base=10), int(day, base=10)
                ),
            )
