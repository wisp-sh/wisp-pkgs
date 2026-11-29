import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlsplit

from ci import upload_packages


class PackageUploaderTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.manifest = {
            "schema": 1,
            "package": "sqlite",
            "version": "3.54.0",
            "files": [],
        }
        self.file("sqlite-3.54.0.package.zip", b"verified package")

    def file(self, name, data):
        (self.root / name).write_bytes(data)
        self.manifest["files"].append({
            "name": name, "size": len(data), "sha256": hashlib.sha256(data).hexdigest(),
        })
        (self.root / "package-downloads.json").write_text(json.dumps(self.manifest))

    def test_accepts_exact_package_zip_and_matching_tag(self):
        self.assertEqual(upload_packages.load_artifacts(self.root, "refs/tags/sqlite-v3.54.0"), self.manifest)
        with self.assertRaisesRegex(ValueError, "release tag"):
            upload_packages.load_artifacts(self.root, "refs/tags/sqlite-v3.55.0")

    def test_rejects_changed_or_undeclared_files(self):
        (self.root / "extra").touch()
        with self.assertRaisesRegex(ValueError, "file set"):
            upload_packages.load_artifacts(self.root, "refs/tags/sqlite-v3.54.0")
        (self.root / "extra").unlink()
        (self.root / "sqlite-3.54.0.package.zip").write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            upload_packages.load_artifacts(self.root, "refs/tags/sqlite-v3.54.0")

    def test_accepts_only_both_command_archives(self):
        (self.root / "sqlite-3.54.0.package.zip").unlink()
        self.manifest.update(package="cpdf", version="2.9.2", files=[])
        self.file("cpdf-2.9.2.wasi.tar.gz", b"command")
        with self.assertRaises(ValueError):
            upload_packages.load_artifacts(self.root, "refs/tags/cpdf-v2.9.2")
        self.file("cpdf-2.9.2.sources.tar.gz", b"sources")
        self.assertEqual(upload_packages.load_artifacts(self.root, "refs/tags/cpdf-v2.9.2"), self.manifest)

    def test_oidc_is_audience_bound_and_rejects_another_origin(self):
        origin = "https://web-production-6bbc2.up.railway.app"
        env = {
            "ACTIONS_ID_TOKEN_REQUEST_URL": "https://token.actions.githubusercontent.com/token?audience=wrong",
            "ACTIONS_ID_TOKEN_REQUEST_TOKEN": "test",
        }
        with patch.dict(upload_packages.os.environ, env), patch.object(upload_packages, "HTTP") as http:
            response = Mock()
            response.read.return_value = b'{"value":"jwt.payload.signature"}'
            http.open.return_value.__enter__.return_value = response
            self.assertEqual(upload_packages.oidc_token(origin), "jwt.payload.signature")
            request = http.open.call_args.args[0]
            self.assertEqual(parse_qs(urlsplit(request.full_url).query)["audience"], [origin])
        env["ACTIONS_ID_TOKEN_REQUEST_URL"] = "https://actions.githubusercontent.com.example/token"
        with patch.dict(upload_packages.os.environ, env):
            with self.assertRaisesRegex(ValueError, "unexpected GitHub"):
                upload_packages.oidc_token(origin)
        with self.assertRaisesRegex(ValueError, "unexpected Wisp origin"):
            upload_packages.upload(self.root, "https://example.com")

    def test_retries_a_gateway_error_against_the_same_wisp_origin(self):
        origin = "https://web-production-6bbc2.up.railway.app"
        endpoint = origin + "/api/ci/packages"
        with patch.object(upload_packages, "HTTP") as http, patch.object(upload_packages.time, "sleep") as sleep:
            response = Mock()
            response.__enter__ = Mock(return_value=response)
            response.__exit__ = Mock(return_value=False)
            response.read.return_value = b'{"ok":true}'
            http.open.side_effect = [HTTPError(endpoint, 502, "Bad Gateway", {}, None), response]
            self.assertEqual(upload_packages.post(origin, "token", {"action": "authorize"}), {"ok": True})
            sleep.assert_called_once_with(2)
            self.assertEqual([call.args[0].full_url for call in http.open.call_args_list], [endpoint, endpoint])
