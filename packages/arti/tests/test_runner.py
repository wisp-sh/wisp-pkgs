"""Cargo cases exposed by the pinned Arti dependency graph."""
import importlib.util
import os
import sys
from pathlib import Path
from types import SimpleNamespace
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[3]))
from package_support import checkout_root
root = Path(os.environ.get('WISP_BUILDTOOLS_ROOT', checkout_root('wisp-buildtools','vise-buildtools')))
spec = importlib.util.spec_from_file_location('wisp_rust_runner', root / 'rust/scripts/runner.py')
runner = importlib.util.module_from_spec(spec)
spec.loader.exec_module(runner)

class CargoCompatibility(unittest.TestCase):
    def test_installed_runner_matches_source(self):
        compiler = Path(os.environ.get('WISP_RUST', root / 'rust/dist/compiler'))
        self.assertEqual((root / 'rust/scripts/runner.py').read_bytes(),
                         (compiler / 'scripts/runner.py').read_bytes())

    def test_unset_custom_cfg(self):
        self.assertFalse(runner.target_matches('cfg(all(tokio_unstable, target_os = "linux"))', 'wasm32-wasip1'))
        self.assertTrue(runner.target_matches('cfg(not(tokio_unstable))', 'wasm32-wasip1'))
        self.assertTrue(runner.target_matches('cfg(any(tokio_unstable, target_os = "wasi"))', 'wasm32-wasip1'))

    def test_malformed_cfg_stays_an_error(self):
        with self.assertRaises(runner.BuildError):
            runner.target_matches('cfg(tokio_unstable garbage)', 'wasm32-wasip1')

    def test_package_with_different_library_name(self):
        builder = object.__new__(runner.Builder)
        builder.args = SimpleNamespace(target='wasm32-wasip1')
        builder.packages = {'webpki-id': {'name': 'rustls-webpki', 'targets': [{'kind': ['lib'], 'name': 'webpki'}]}}
        builder.nodes = {'tor-rtcompat-id': {'deps': [{'name': 'webpki', 'pkg': 'webpki-id', 'dep_kinds': [{'kind': None, 'target': None}]}]}}
        declaration = {'name': 'rustls-webpki', 'rename': None, 'kind': None, 'target': None, 'optional': True}
        package = {'id': 'tor-rtcompat-id', 'name': 'tor-rtcompat', 'dependencies': [declaration]}
        edge, = builder.declared_edges(package, 'runtime')
        self.assertEqual(edge['pkg'], 'webpki-id')
        self.assertEqual(edge['alias'], 'rustls-webpki')
        self.assertEqual(edge['extern'], 'webpki')
        # An explicit rename takes precedence over the library target's name.
        declaration['rename'] = 'my-webpki'
        builder.nodes['tor-rtcompat-id']['deps'][0]['name'] = 'my_webpki'
        edge, = builder.declared_edges(package, 'runtime')
        self.assertEqual(edge['extern'], 'my_webpki')

if __name__ == '__main__':
    unittest.main()
