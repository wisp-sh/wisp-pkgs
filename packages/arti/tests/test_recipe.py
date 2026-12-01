"""Check pinned archive reuse without compiling or downloading dependencies."""
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import tarfile
import tempfile
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location('arti_recipe', Path(__file__).resolve().parents[1] / 'build.py')
recipe = importlib.util.module_from_spec(spec)
spec.loader.exec_module(recipe)

class VendorReuse(unittest.TestCase):
    def test_reuse_checks_archive_content_even_if_local_checksum_was_rewritten(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            archive = root / 'fixture.crate'
            content = b'pub fn answer() -> u32 { 42 }\n'
            with tarfile.open(archive, 'w') as tar:
                member = tarfile.TarInfo('fixture-1.0.0/src/lib.rs')
                member.size = len(content)
                tar.addfile(member, io.BytesIO(content))
            record = {'name': 'fixture', 'version': '1.0.0', 'sha256': recipe.digest(archive)}
            with patch.object(recipe, 'HERE', root), patch.object(recipe, 'registry_packages', return_value=[record]), \
                 patch.object(recipe, 'LOCK', {'crates': [record]}), patch.object(recipe, 'fetch', return_value=archive):
                vendor = recipe.vendor('socks', True)
                source = vendor / 'fixture-1.0.0/src/lib.rs'
                inode = source.stat().st_ino
                self.assertEqual(recipe.vendor('socks', True), vendor)
                self.assertEqual(source.stat().st_ino, inode)
                checksums = json.loads((source.parent.parent / '.cargo-checksum.json').read_text())
                self.assertEqual(set(checksums['files']), {'src/lib.rs'})
                source.write_text('tampered source')
                recipe.write(source.parent.parent / '.cargo-checksum.json', {
                    'files': {'src/lib.rs': hashlib.sha256(source.read_bytes()).hexdigest()}})
                with self.assertRaisesRegex(RuntimeError, 'differs from pinned archive'):
                    recipe.vendor('socks', True)

    def test_declared_patch_is_pinned_and_reusable(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            archive = root / 'fixture.crate'
            original, replacement = b'old source', b'new source'
            with tarfile.open(archive, 'w') as tar:
                member = tarfile.TarInfo('fixture-1.0.0/build.rs')
                member.size = len(original)
                tar.addfile(member, io.BytesIO(original))
            source_patch = root / 'replacement.rs'
            source_patch.write_bytes(replacement)
            record = {'name': 'fixture', 'version': '1.0.0', 'sha256': recipe.digest(archive)}
            patch_record = dict(record, file='build.rs', originalSha256=hashlib.sha256(original).hexdigest(),
                                replacement='replacement.rs', sha256=recipe.digest(source_patch), milestones=['socks'])
            with patch.object(recipe, 'HERE', root), patch.object(recipe, 'registry_packages', return_value=[record]), \
                 patch.object(recipe, 'LOCK', {'crates': [record], 'cratePatches': [patch_record]}), \
                 patch.object(recipe, 'fetch', return_value=archive):
                vendor = recipe.vendor('socks', True)
                self.assertEqual((vendor / 'fixture-1.0.0/build.rs').read_bytes(), replacement)
                self.assertEqual(recipe.vendor('socks', True), vendor)
                source_patch.write_bytes(b'corrupt patch')
                with self.assertRaisesRegex(RuntimeError, 'patch checksum mismatch'):
                    recipe.vendor('socks', True)

    def test_exact_edits_start_from_the_verified_archive_on_every_vendor_run(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            archive = root / 'fixture.crate'
            original, replacement = b'old source', b'new source'
            with tarfile.open(archive, 'w') as tar:
                member = tarfile.TarInfo('fixture-1.0.0/src/lib.rs')
                member.size = len(original)
                tar.addfile(member, io.BytesIO(original))
            record = {'name': 'fixture', 'version': '1.0.0', 'sha256': recipe.digest(archive)}
            edit = {'from': 'old', 'to': 'new'}
            patch_record = dict(record, file='src/lib.rs', originalSha256=hashlib.sha256(original).hexdigest(),
                                edits=[edit], sha256=hashlib.sha256(replacement).hexdigest())
            with patch.object(recipe, 'HERE', root), patch.object(recipe, 'registry_packages', return_value=[record]), \
                 patch.object(recipe, 'LOCK', {'crates': [record], 'cratePatches': [patch_record]}), \
                 patch.object(recipe, 'fetch', return_value=archive):
                for _ in range(2):
                    source = recipe.vendor('client', True) / 'fixture-1.0.0/src/lib.rs'
                    self.assertEqual(source.read_bytes(), replacement)
                edit['to'] = 'mismatched'
                with self.assertRaisesRegex(RuntimeError, 'patch checksum mismatch for output'):
                    recipe.vendor('client', True)

if __name__ == '__main__':
    unittest.main()
