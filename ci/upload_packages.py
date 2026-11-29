#!/usr/bin/env python3
"""Verify and publish package downloads from a pinned release workflow."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import time
from urllib.error import HTTPError
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

ORIGINS = ("https://wisp.codes", "https://web-production-6bbc2.up.railway.app")
MAX_FILE = 256 * 1024 * 1024
MAX_JSON = 65536
UPLOAD_HEADERS = {"content-type", "content-length", "x-amz-checksum-sha256", "x-amz-content-sha256"}


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


HTTP = build_opener(NoRedirect())


def strict_json(data):
    def unique(pairs):
        result = dict(pairs)
        if len(result) != len(pairs):
            raise ValueError("duplicate JSON field")
        return result

    def invalid(value):
        raise ValueError(f"invalid JSON constant: {value}")

    if len(data) > MAX_JSON:
        raise ValueError("JSON exceeds size limit")
    value = json.loads(data, object_pairs_hook=unique, parse_constant=invalid)
    if not isinstance(value, dict):
        raise ValueError("expected a JSON object")
    return value


def read_file(path, maximum):
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"expected a regular file: {path.name}")
    with path.open("rb") as stream:
        data = stream.read(maximum + 1)
    if not data or len(data) > maximum:
        raise ValueError(f"invalid file size: {path.name}")
    return data


def archive_bytes(directory, item):
    data = read_file(directory / item["name"], MAX_FILE)
    if len(data) != item["size"] or hashlib.sha256(data).hexdigest() != item["sha256"]:
        raise ValueError("package archive size or SHA-256 mismatch")
    return data


def load_artifacts(directory, ref):
    if directory.is_symlink() or not directory.is_dir():
        raise ValueError("artifact root must be a directory")
    manifest = strict_json(read_file(directory / "package-downloads.json", MAX_JSON))
    if set(manifest) != {"schema", "package", "version", "files"} or type(manifest["schema"]) is not int or manifest["schema"] != 1:
        raise ValueError("invalid package manifest")
    name, version = manifest["package"], manifest["version"]
    if not isinstance(name, str) or len(name) > 48 or not re.fullmatch(r"[a-z][a-z0-9]*(?:-[a-z0-9]+)*", name):
        raise ValueError("invalid package name")
    if not isinstance(version, str) or not re.fullmatch(r"[0-9a-z][0-9a-z._+-]{0,63}", version):
        raise ValueError("invalid package version")
    if ref != f"refs/tags/{name}-v{version}":
        raise ValueError("release tag must match package-vVERSION")

    files = manifest["files"]
    if not isinstance(files, list) or len(files) not in (1, 2):
        raise ValueError("expected one package ZIP or both command and source archives")
    if len(files) == 1:
        expected = {f"{name}-{version}.package.zip"}
    else:
        if not re.fullmatch(r"(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)", version):
            raise ValueError("command packages require stable canonical SemVer")
        expected = {f"{name}-{version}.wasi.tar.gz", f"{name}-{version}.sources.tar.gz"}
    if {path.name for path in directory.iterdir()} != expected | {"package-downloads.json"}:
        raise ValueError("artifact file set differs from the package manifest")

    remaining = expected.copy()
    for item in files:
        if not isinstance(item, dict) or set(item) != {"name", "size", "sha256"} or not isinstance(item["name"], str) or item["name"] not in remaining:
            raise ValueError("invalid or duplicate package archive")
        if type(item["size"]) is not int or not 0 < item["size"] <= MAX_FILE or not isinstance(item["sha256"], str) or not re.fullmatch(r"[0-9a-f]{64}", item["sha256"]):
            raise ValueError("invalid package archive size or digest")
        archive_bytes(directory, item)
        remaining.remove(item["name"])
    return manifest


def https_url(url):
    if not isinstance(url, str) or any(character.isspace() for character in url):
        raise ValueError("invalid HTTPS endpoint")
    parts = urlsplit(url)
    if parts.scheme != "https" or not parts.hostname or parts.username is not None or parts.password is not None or parts.fragment:
        raise ValueError("invalid HTTPS endpoint")
    return parts


def oidc_token(origin):
    parts = https_url(os.environ["ACTIONS_ID_TOKEN_REQUEST_URL"])
    if not parts.hostname.endswith(".actions.githubusercontent.com") or parts.port not in (None, 443):
        raise ValueError("unexpected GitHub OIDC endpoint")
    query = [(key, value) for key, value in parse_qsl(parts.query) if key != "audience"]
    query.append(("audience", origin))
    url = urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(query), ""))
    request = Request(url, headers={"Authorization": "Bearer " + os.environ["ACTIONS_ID_TOKEN_REQUEST_TOKEN"]})
    with HTTP.open(request, timeout=30) as response:
        token = strict_json(response.read(MAX_JSON + 1)).get("value")
    if not isinstance(token, str) or not re.fullmatch(r"[A-Za-z0-9_.-]{1,16384}", token):
        raise ValueError("GitHub did not issue an OIDC token")
    return token


def post(origin, token, payload):
    request = Request(
        origin + "/api/ci/packages",
        data=json.dumps(payload).encode(),
        headers={"Authorization": "Bearer " + token, "Content-Type": "application/json"},
    )
    # Railway can return a gateway error while the web service wakes up.
    for delay in (0, 2, 4, 8):
        if delay:
            time.sleep(delay)
        try:
            with HTTP.open(request, timeout=300) as response:
                return strict_json(response.read(MAX_JSON + 1))
        except HTTPError as error:
            if error.code not in (502, 504) or delay == 8:
                raise
            error.close()


def upload(directory, origin):
    if origin not in ORIGINS:
        raise ValueError("unexpected Wisp origin")
    if os.environ.get("GITHUB_EVENT_NAME") != "release":
        raise ValueError("package publication requires a release event")
    manifest = load_artifacts(directory, os.environ.get("GITHUB_REF"))
    token = oidc_token(origin)
    for item in manifest["files"]:
        payload = {"package": manifest["package"], "version": manifest["version"], **item}
        authorization = post(origin, token, {"action": "authorize", **payload})
        url = authorization.get("url")
        https_url(url)
        headers = authorization.get("headers")
        if not isinstance(headers, dict) or any(
            key.lower() not in UPLOAD_HEADERS or not isinstance(value, str) or "\r" in value or "\n" in value
            for key, value in headers.items()
        ):
            raise ValueError("invalid signed upload headers")
        request = Request(url, data=archive_bytes(directory, item), method="PUT", headers=headers)
        with HTTP.open(request, timeout=300) as response:
            response.read(1024)
        post(origin, token, {"action": "complete", **payload})
        print("Published " + item["name"], flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--artifacts", type=Path, required=True)
    parser.add_argument("--origin", choices=ORIGINS, default=ORIGINS[0])
    try:
        args = parser.parse_args()
        upload(args.artifacts, args.origin)
    except HTTPError as error:
        sys.exit(f"Wisp upload request failed with HTTP {error.code}")
    except (ValueError, OSError, KeyError) as error:
        sys.exit(str(error))
