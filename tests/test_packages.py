"""Checks for package integrity and distributable archive contents."""
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
import zipfile
from unittest.mock import patch
from contextlib import redirect_stdout
import io
import sys

import build
import verify_dist
from package_support import digest

TEST_TMP = build.ROOT / '.cache/test-tmp'
TEST_TMP.mkdir(parents=True, exist_ok=True)


class Packages(unittest.TestCase):
    def fixture(self, root):
        directory = root / 'out/demo'
        directory.mkdir(parents=True)
        artifact = directory / 'component.wasm'
        artifact.write_bytes(b'wasm-fixture')
        report = {'schemaVersion': 1, 'name': 'demo', 'version': '1.2.3', 'status': 'passed',
                  'tests': [{'name': 'runtime fixture', 'passed': True}],
                  'artifacts': [{'path': artifact.name, 'sha256': digest(artifact)}]}
        (directory / 'report.json').write_text(json.dumps(report))
        recipes = root / 'packages/demo'
        recipes.mkdir(parents=True)
        (recipes / 'source.json').write_text('{"version":"1.2.3"}\n')
        return directory, report, recipes.parent

    def test_tampering_rejects_bundle(self):
        with tempfile.TemporaryDirectory(dir=TEST_TMP) as temporary:
            root = Path(temporary)
            directory, _, recipes = self.fixture(root)
            (directory / 'component.wasm').write_bytes(b'changed')
            with self.assertRaisesRegex(ValueError, 'checksum mismatch'):
                build.bundle(directory, 'demo', root / 'dist', recipes=recipes)
            self.assertFalse((root / 'dist').exists())

    def test_traversal_and_symlinks_are_rejected(self):
        with tempfile.TemporaryDirectory(dir=TEST_TMP) as temporary:
            root = Path(temporary)
            directory, report, _ = self.fixture(root)
            report['artifacts'][0]['path'] = '../component.wasm'
            with self.assertRaisesRegex(ValueError, 'unsafe artifact'):
                build.checked_artifacts(directory, report)
            (directory / 'alias.wasm').symlink_to(directory / 'component.wasm')
            report['artifacts'][0]['path'] = 'alias.wasm'
            with self.assertRaisesRegex(ValueError, 'symlink'):
                build.checked_artifacts(directory, report)

    def test_blocked_report_cannot_be_distributed_as_passed(self):
        with tempfile.TemporaryDirectory(dir=TEST_TMP) as temporary:
            directory, report, _ = self.fixture(Path(temporary))
            report['status'] = 'blocked'
            (directory / 'report.json').write_text(json.dumps(report))
            with self.assertRaisesRegex(ValueError, 'blocked'):
                build.verified(directory, 'demo')

    def test_compatibility_bundle_keeps_blocked_status(self):
        with tempfile.TemporaryDirectory(dir=TEST_TMP) as temporary:
            root = Path(temporary)
            directory, report, recipes = self.fixture(root)
            report['status'] = 'blocked'
            report['blockers'] = ['full application runtime is unsupported']
            (directory / 'report.json').write_text(json.dumps(report))
            result = build.bundle(directory, 'demo', root / 'dist', recipes=recipes, compatibility=True)
            self.assertTrue(result['path'].endswith('-compatibility.zip'))
            with zipfile.ZipFile(result['path']) as archive:
                metadata = json.loads(archive.read('bundle.json'))
                self.assertFalse(metadata['packageComplete'])
                self.assertEqual(metadata['reportStatus'], 'blocked')
                self.assertEqual(json.loads(archive.read('report.json'))['status'], 'blocked')

    def test_blocked_attempt_preserves_failure_without_runtime_success(self):
        with tempfile.TemporaryDirectory(dir=TEST_TMP) as temporary:
            root = Path(temporary)
            directory, report, recipes = self.fixture(root)
            report.update(status='blocked', tests=[], blockers=['compiler was killed before producing Wasm'])
            (directory / 'report.json').write_text(json.dumps(report))
            with self.assertRaisesRegex(ValueError, 'successful runtime milestone'):
                build.bundle(directory, 'demo', root / 'milestone', recipes=recipes, compatibility=True)
            result = build.bundle(directory, 'demo', root / 'dist', recipes=recipes, blocked_attempt=True)
            self.assertTrue(result['path'].endswith('-blocked.zip'))
            checked = verify_dist.check_archive(Path(result['path']))
            self.assertEqual(checked['kind'], 'blocked-build-attempt')
            self.assertEqual(checked['status'], 'blocked')
            self.assertFalse(checked['packageComplete'])

    def test_archive_reproducibility_and_recipe_layout(self):
        with tempfile.TemporaryDirectory(dir=TEST_TMP) as temporary:
            root = Path(temporary)
            directory, _, recipes = self.fixture(root)
            for cache in ('.downloads', '.work', '.cache', 'cache', 'node_modules'):
                hidden = recipes / 'demo' / cache
                hidden.mkdir()
                (hidden / 'do-not-distribute').write_bytes(b'cache')
            first = build.bundle(directory, 'demo', root / 'dist1', recipes=recipes)
            second = build.bundle(directory, 'demo', root / 'dist2', recipes=recipes)
            self.assertEqual(first['sha256'], second['sha256'])
            with zipfile.ZipFile(first['path']) as archive:
                self.assertIn('component.wasm', archive.namelist())
                self.assertIn('recipe/packages/demo/source.json', archive.namelist())
                self.assertIn('recipe/package_support.py', archive.namelist())
                self.assertFalse(any('do-not-distribute' in name for name in archive.namelist()))

    def test_distribution_excludes_diagnostics_but_keeps_sources_and_notices(self):
        with tempfile.TemporaryDirectory(dir=TEST_TMP) as temporary:
            root = Path(temporary)
            directory, report, recipes = self.fixture(root)
            for name in ['logs/compiler.log', 'evidence/attempt.json', 'compiler-receipt.json',
                         'library/build/build.json', 'resources.json', 'sources/upstream.tar.gz', 'notices/LICENSE']:
                path = directory / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(b'private /home/example/build trace' if 'sources/' not in name and 'notices/' not in name else b'upstream')
                report['artifacts'].append({'path': name, 'sha256': digest(path)})
            report['commands'] = [{'argv': ['/home/example/compiler'], 'stderr': 'debug trace'}]
            report['tests'][0]['observed'] = '/home/example/private/input'
            original = json.dumps(report)
            (directory / 'report.json').write_text(original)
            private_recipe = recipes / 'demo/evidence/attempt.log'
            private_recipe.parent.mkdir()
            private_recipe.write_text('private debug trace')
            result = build.bundle(directory, 'demo', root / 'dist', recipes=recipes)
            with zipfile.ZipFile(result['path']) as archive:
                names = archive.namelist()
                self.assertNotIn('logs/compiler.log', names)
                self.assertNotIn('evidence/attempt.json', names)
                self.assertNotIn('compiler-receipt.json', names)
                self.assertNotIn('library/build/build.json', names)
                self.assertNotIn('resources.json', names)
                self.assertNotIn('recipe/packages/demo/evidence/attempt.log', names)
                self.assertIn('sources/upstream.tar.gz', names)
                self.assertIn('notices/LICENSE', names)
                public = json.loads(archive.read('report.json'))
                self.assertNotIn('commands', public)
                self.assertNotIn('observed', public['tests'][0])
                self.assertNotIn('/home/example', archive.read('report.json').decode())
            self.assertEqual((directory / 'report.json').read_text(), original)
            self.assertTrue(verify_dist.check_archive(Path(result['path']))['packageComplete'])

    def test_existing_archive_returns_nonzero(self):
        with tempfile.TemporaryDirectory(dir=TEST_TMP) as temporary:
            root = Path(temporary)
            self.fixture(root)
            dist = root / 'dist'
            dist.mkdir()
            (dist / 'demo-1.2.3.zip').write_bytes(b'previous archive')
            argv = ['build.py', 'package', 'demo', '--out', str(root / 'out'), '--dist', str(dist)]
            with patch.object(sys, 'argv', argv), patch.object(build, 'PACKAGES', ('demo',)), redirect_stdout(io.StringIO()):
                self.assertEqual(build.main(), 1)
            summary = json.loads((root / 'out/package-summary.json').read_text())
            self.assertEqual(summary['packages'][0]['status'], 'blocked')

    def test_standalone_recipe_artifacts_are_not_overwritten(self):
        with tempfile.TemporaryDirectory(dir=TEST_TMP) as temporary:
            root = Path(temporary)
            directory, report, recipes = self.fixture(root)
            original = directory / 'recipe/build.py'
            original.parent.mkdir()
            original.write_text('print("standalone package recipe")\n')
            report['artifacts'].append({'path': 'recipe/build.py', 'sha256': digest(original)})
            (directory / 'report.json').write_text(json.dumps(report))
            result = build.bundle(directory, 'demo', root / 'dist', recipes=recipes)
            with zipfile.ZipFile(result['path']) as archive:
                self.assertEqual(archive.read('recipe/build.py'), original.read_bytes())
                self.assertIn('packaging-recipe/build.py', archive.namelist())
                self.assertEqual(json.loads(archive.read('bundle.json'))['sourceRecipeDirectory'], 'packaging-recipe')

    def rewrite_archive(self, path, name, payload):
        with zipfile.ZipFile(path) as archive:
            contents = {entry: archive.read(entry) for entry in archive.namelist()}
        contents[name] = payload
        with zipfile.ZipFile(path, 'w') as archive:
            for entry, data in contents.items():
                archive.writestr(entry, data)
        path.with_suffix('.zip.sha256').write_text(digest(path) + '  ' + path.name + '\n')

    def test_distribution_rejects_tampering_even_with_updated_sidecar(self):
        with tempfile.TemporaryDirectory(dir=TEST_TMP) as temporary:
            root = Path(temporary)
            directory, _, recipes = self.fixture(root)
            result = build.bundle(directory, 'demo', root / 'dist', recipes=recipes)
            path = Path(result['path'])
            self.assertTrue(verify_dist.check_archive(path)['packageComplete'])
            self.rewrite_archive(path, 'component.wasm', b'tampered')
            with self.assertRaisesRegex(ValueError, 'artifact checksum mismatch'):
                verify_dist.check_archive(path)

    def test_distribution_rejects_inconsistent_completion_metadata(self):
        with tempfile.TemporaryDirectory(dir=TEST_TMP) as temporary:
            root = Path(temporary)
            directory, _, recipes = self.fixture(root)
            result = build.bundle(directory, 'demo', root / 'dist', recipes=recipes)
            path = Path(result['path'])
            with zipfile.ZipFile(path) as archive:
                metadata = json.loads(archive.read('bundle.json'))
            metadata['packageComplete'] = False
            self.rewrite_archive(path, 'bundle.json', json.dumps(metadata).encode())
            with self.assertRaisesRegex(ValueError, 'completion status'):
                verify_dist.check_archive(path)


class NpmArchives(unittest.TestCase):
    def test_symlink_archive_is_rejected(self):
        import io
        import tarfile
        spec = importlib.util.spec_from_file_location('markdown_build',
                    Path(__file__).resolve().parents[1] / 'packages/markdown-it/build.py')
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        payload = io.BytesIO()
        with tarfile.open(fileobj=payload, mode='w:gz') as archive:
            entry = tarfile.TarInfo('package/escape')
            entry.type = tarfile.SYMTYPE
            entry.linkname = '/tmp/elsewhere'
            archive.addfile(entry)
        with tempfile.TemporaryDirectory(dir=TEST_TMP) as temporary:
            with self.assertRaisesRegex(ValueError, 'unsupported npm archive'):
                module.unpack(payload.getvalue(), Path(temporary))


if __name__ == '__main__':
    unittest.main()
