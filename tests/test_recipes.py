import hashlib
import importlib.util
import io
import json
from pathlib import Path
import tarfile
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('verify_archive', ROOT / 'cpdf/verify_archive.py')
archive_verifier = importlib.util.module_from_spec(spec)
spec.loader.exec_module(archive_verifier)


class RecipeTests(unittest.TestCase):
    def test_cpdf_sources_are_pinned_to_exact_commits_and_digests(self):
        lock = json.loads((ROOT / 'cpdf/source.lock.json').read_text())
        self.assertRegex(lock['version'], r'^\d+\.\d+\.\d+$')
        self.assertEqual(set(lock['sources']), {'cpdf-source', 'camlpdf'})
        for source in lock['sources'].values():
            self.assertRegex(source['revision'], r'^[0-9a-f]{40}$')
            self.assertRegex(source['sha256'], r'^[0-9a-f]{64}$')
            self.assertIn(source['revision'], source['url'])

    def test_final_archive_rejects_changed_inventory_and_undeclared_files(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'dist').mkdir()
            (root / 'source.lock.json').write_text('{"version":"2.9.2"}')
            files = {'cpdf.component.wasm': b'\0asm\r\0\1\0', 'run.py': b'print("launcher")',
                     'cpdf-2.9.2.sources.tar.gz': b'sources', 'licenses/CPDF-LICENSE.md': b'AGPL',
                     'licenses/CamlPDF-LICENSE': b'LGPL'}
            metadata = {'name': 'coherentpdf:cpdf', 'version': '2.9.2', 'kind': 'wasi-command',
                        'files': {name: {'bytes': len(data), 'sha256': hashlib.sha256(data).hexdigest()} for name, data in files.items()}}
            def bundle(extra=None):
                payload = {**files, 'package.json': json.dumps(metadata).encode(), **(extra or {})}
                path = root / 'dist/cpdf-2.9.2.wasi.tar.gz'
                with tarfile.open(path, 'w:gz') as output:
                    for name, data in payload.items():
                        item = tarfile.TarInfo('cpdf-2.9.2/' + name)
                        item.size = len(data)
                        output.addfile(item, io.BytesIO(data))
                Path(str(path) + '.sha256').write_text(hashlib.sha256(path.read_bytes()).hexdigest())
            with patch.object(archive_verifier, 'ROOT', root):
                bundle()
                self.assertEqual(archive_verifier.verify()['verifiedFiles'], 5)
                bundle({'postinstall.py': b'never run'})
                with self.assertRaisesRegex(ValueError, 'inventory'):
                    archive_verifier.verify()
                files['run.py'] = b'changed launcher'
                bundle()
                with self.assertRaisesRegex(ValueError, 'changed'):
                    archive_verifier.verify()


if __name__ == '__main__':
    unittest.main()
