# Copyright (c) 2026 Shotgun Software Inc.
#
# CONFIDENTIAL AND PROPRIETARY
#
# This work is provided "AS IS" and subject to the Shotgun Pipeline Toolkit
# Source Code License included in this distribution package. See LICENSE.
# By accessing, using, copying or modifying this work you indicate your
# agreement to the Shotgun Pipeline Toolkit Source Code License. All rights
# not expressly granted therein are reserved by Shotgun Software Inc.

import http.client
import io
import json
import types
import typing
import unittest.mock
import urllib.error

import pytest

from test_version_format import extract_script_from_yaml


def _response(tag: str) -> io.BytesIO:
    """Return a GitHub API response body for a latest release."""
    return io.BytesIO(json.dumps({"tag_name": tag}).encode())


def _http_error(code: int) -> urllib.error.HTTPError:
    return urllib.error.HTTPError("url", code, "error", {}, None)


def _is_latest(
    module: types.ModuleType, side_effect: typing.Any, tag: str = "v1.2.3"
) -> typing.Tuple[bool, unittest.mock.Mock]:
    """Call is_latest_release with a mocked GitHub API and no delay."""
    with unittest.mock.patch.object(
        module.urllib.request, "urlopen", side_effect=side_effect
    ) as urlopen:
        result = module.is_latest_release("tk-foo", tag, "token", delay=0)
    return result, urlopen


def test_latest(latest_release: types.ModuleType) -> None:
    result, urlopen = _is_latest(latest_release, [_response("v1.2.3")])
    assert result
    assert urlopen.call_count == 1
    request = urlopen.call_args.args[0]
    assert request.full_url == (
        "https://api.github.com/repos/shotgunsoftware/tk-foo/releases/latest"
    )


def test_not_latest(latest_release: types.ModuleType) -> None:
    """Another release is the latest, e.g. a fix on an older version."""
    result, urlopen = _is_latest(
        latest_release, [_response("v2.0.0") for _ in range(3)]
    )
    assert not result
    assert urlopen.call_count == 3


def test_latest_after_retry(latest_release: types.ModuleType) -> None:
    """The release is published shortly after the tag is pushed."""
    result, urlopen = _is_latest(
        latest_release, [_response("v1.2.2"), _response("v1.2.3")]
    )
    assert result
    assert urlopen.call_count == 2


def test_no_release(latest_release: types.ModuleType) -> None:
    result, _ = _is_latest(latest_release, [_http_error(404)] * 3)
    assert not result


def test_github_unreachable(latest_release: types.ModuleType) -> None:
    """Errors are retried, then the tag is not considered latest."""
    result, urlopen = _is_latest(
        latest_release,
        [_http_error(500), urllib.error.URLError("timeout"), _response("v1.2.3")],
    )
    assert result
    assert urlopen.call_count == 3

    result, _ = _is_latest(latest_release, [_http_error(500)] * 3)
    assert not result


def test_interrupted_response(latest_release: types.ModuleType) -> None:
    """A response cut off by the network is retried like other errors."""
    result, urlopen = _is_latest(
        latest_release, [http.client.IncompleteRead(b""), _response("v1.2.3")]
    )
    assert result
    assert urlopen.call_count == 2


@pytest.fixture(scope="module")
def latest_release() -> types.ModuleType:
    """Load the inline script of release.yml as a module."""
    script = extract_script_from_yaml("Check if the tag is the latest GitHub release")
    module = types.ModuleType("latest_release")
    exec(compile(script, "latest_release.py", "exec"), module.__dict__)
    return module
