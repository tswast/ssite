# Copyright 2018, The Ssite Authors. All Rights Reserved.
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
import os.path

import pytest

import ssite.blog


def test_flatten_dir():
    test_dir = os.path.dirname(os.path.abspath(__file__))
    testblog = os.path.join(test_dir, "data", "testblog")
    expected_walk_order = (
        "2012/index.html",
        "2012/01/01/index.html",
        "2012/01/01/other.html",
        "2012/04/30/index.html",
        "2013/12/31/index.html",
    )
    assert tuple(ssite.blog.flatten_dir(testblog)) == expected_walk_order
    assert tuple(ssite.blog.flatten_dir(testblog + os.sep)) == expected_walk_order
    assert tuple(ssite.blog.flatten_dir(testblog + "/")) == expected_walk_order


def test_blogfiles():
    paths = [
        "2012/01/01/index.html",
        "2012/01/01/hello/index.html",
        "2012/01/01/hello/other.html",
        "2023/05/09/nested/post/index.html",
        "about/index.html",
    ]
    assert list(ssite.blog.blogfiles(paths)) == [
        ssite.blog.BlogPath(
            "2012/01/01/hello/index.html", datetime.datetime(2012, 1, 1)
        ),
        ssite.blog.BlogPath(
            "2023/05/09/nested/post/index.html", datetime.datetime(2023, 5, 9)
        ),
    ]


@pytest.mark.parametrize(
    "prefix,root,content_path,path,expected",
    [
        (
            "https://example.com/",
            "/my/site/",
            "/my/site/blog/entry/",
            "./",
            "https://example.com/blog/entry/",
        ),
        (
            "https://example.com/",
            "/my/site/",
            "/my/site/blog/entry/",
            "../",
            "https://example.com/blog/",
        ),
        (
            "https://example.com/",
            "/my/site/",
            "/my/site/blog/entry/",
            "/blog/entry/",
            "https://example.com/blog/entry/",
        ),
        (
            "https://example.com/",
            "/my/site/",
            "/my/site/blog/entry/",
            "image.png",
            "https://example.com/blog/entry/image.png",
        ),
        (
            "https://example.com/",
            "/my/site/",
            "/my/site/blog/entry/",
            "/blog/entry/image.png",
            "https://example.com/blog/entry/image.png",
        ),
        (
            "https://example.com/",
            "/my/site/",
            "/my/site/index.html",
            "./",
            "https://example.com/",
        ),
        (
            "https://example.com",
            "/my/site/",
            "/my/site/blog/entry/",
            "image.png",
            "https://example.com/blog/entry/image.png",
        ),
    ],
)
def test_calculate_absolute_url(prefix, root, content_path, path, expected):
    got = ssite.blog.calculate_absolute_url(prefix, root, content_path, path)
    assert got == expected
