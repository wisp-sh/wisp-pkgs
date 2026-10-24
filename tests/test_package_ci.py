"""Release and publication boundaries for the recovered package pipeline."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from ci import run
from package_support import digest


class PackageCI(unittest.TestCase):
    def test_changes_select_only_affected_recipes_and_shared_changes_select_all(self):
        self.assertEqual(run.select({}, changed=['packages/sqlite/wrapper.c']), ['sqlite'])
        self.assertEqual(run.select({}, changed=['README.md']), [])
        self.assertEqual(set(run.select({}, changed=['ci/run.py'])), set(run.CATALOG))

    def test_release_requires_exact_pinned_version_and_cpdf_uses_its_own_workflow(self):
        version = run.source_version('pugixml')
        self.assertEqual(run.select({'release': {'tag_name': f'pugixml-v{version}'}}), ['pugixml'])
        self.assertEqual(run.select({'release': {'tag_name': 'cpdf-v2.9.2'}}), [])
        for tag in ['pugixml-v99.0.0', '../evil-v1.0.0', 'unknown-v1.0.0']:
            with self.assertRaises(ValueError):
                run.select({'release': {'tag_name': tag}})

    def fixture(self, root, status='passed'):
        output = root / 'out/sqlite'
        output.mkdir(parents=True)
        artifact = output / 'component.wasm'
        artifact.write_bytes(b'fixture component')
        report = {'schemaVersion': 1, 'name': 'sqlite', 'version': run.source_version('sqlite'),
                  'status': status, 'tests': [{'name': 'fixture runtime', 'passed': True}],
                  'artifacts': [{'path': artifact.name, 'sha256': digest(artifact)}]}
        (output / 'report.json').write_text(json.dumps(report))
        return output, root / 'upload'

    def test_prepares_one_verified_zip_and_exact_hash_manifest(self):
        with tempfile.TemporaryDirectory() as directory:
            output, upload = self.fixture(Path(directory))
            result = run.prepare('sqlite', output, upload, release_tag='sqlite-v' + run.source_version('sqlite'))
            self.assertEqual(len(result['files']), 1)
            item = result['files'][0]
            self.assertTrue(item['name'].endswith('.package.zip'))
            self.assertEqual(item['sha256'], digest(upload / item['name']))
            self.assertEqual({p.name for p in upload.iterdir()}, {item['name'], 'package-downloads.json'})

    def test_rejects_incomplete_changed_or_misversioned_outputs(self):
        for change in ['blocked', 'tampered', 'version', 'tag']:
            with self.subTest(change=change), tempfile.TemporaryDirectory() as directory:
                output, upload = self.fixture(Path(directory), 'blocked' if change == 'blocked' else 'passed')
                if change == 'tampered':
                    (output / 'component.wasm').write_bytes(b'changed')
                if change == 'version':
                    report = json.loads((output / 'report.json').read_text())
                    report['version'] = '99.0.0'
                    (output / 'report.json').write_text(json.dumps(report))
                with self.assertRaises(ValueError):
                    run.prepare('sqlite', output, upload, release_tag='sqlite-v99.0.0' if change == 'tag' else None)
                self.assertFalse(upload.exists())


if __name__ == '__main__':
    unittest.main()
