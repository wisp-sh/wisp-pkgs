"""Check compiler-image loading without borrowing the source file's lifetime."""
import importlib.util
import json
import os
import sys
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from package_support import checkout_root
TOOLS = Path(os.environ.get('WISP_BUILDTOOLS_ROOT', checkout_root('wisp-buildtools','vise-buildtools')))
spec = importlib.util.spec_from_file_location('swift_runtime', TOOLS / 'swift/runtime.py')
runtime = importlib.util.module_from_spec(spec)
spec.loader.exec_module(runtime)


class CompilerImageLoading(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault('WISP_WASMTIME_PYTHON', str(checkout_root('wisp','vise')/'.tools/shared-hosts/wasmtime-python-49.0.0'))
        cls.wasmtime = runtime.binding()
        cls.engine = cls.wasmtime.Engine()
        cls.temporary = ROOT / '.cache/swift-small/test-tmp'
        cls.temporary.mkdir(parents=True, exist_ok=True)

    def test_compiled_module_outlives_source_mapping(self):
        with tempfile.TemporaryDirectory(dir=self.temporary) as temporary:
            directory = Path(temporary)
            source = directory / 'input.wasm'
            source.write_bytes(self.wasmtime.wat2wasm('(module (func (export "answer") (result i32) i32.const 42))'))
            before = source.read_bytes()
            log = directory / 'profile.jsonl'
            with patch.dict(os.environ, {'WISP_SWIFT_PROFILE_LOG': str(log)}):
                module = runtime.load_module(self.wasmtime, self.engine, source)
            self.assertEqual(source.read_bytes(), before)
            source.unlink()
            store = self.wasmtime.Store(self.engine)
            instance = self.wasmtime.Instance(store, module, [])
            self.assertEqual(instance.exports(store)['answer'](store), 42)
            self.assertEqual([json.loads(line)['stage'] for line in log.read_text().splitlines()],
                             ['module-load-start', 'module-load-finished'])

    def test_invalid_module_releases_mapping(self):
        with tempfile.TemporaryDirectory(dir=self.temporary) as temporary:
            source = Path(temporary) / 'invalid.wasm'
            source.write_bytes(b'\0asm\1\0\0\0\xff')
            with self.assertRaises(self.wasmtime.WasmtimeError):
                runtime.load_module(self.wasmtime, self.engine, source)
            source.unlink()
            self.assertFalse(source.exists())


if __name__ == '__main__':
    unittest.main()
