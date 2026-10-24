import json
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class PackagingGuards(unittest.TestCase):
    def test_archive_wrapper_uses_pinned_npm_and_still_blocks_compilation(self):
        for recipe in ['grain-toml', 'jsoup', 'kotlinx-collections-immutable']:
            with self.subTest(recipe=recipe), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                binary = root / "pinned node's distribution/bin"
                binary.mkdir(parents=True)
                node = binary / 'node'
                node.write_text(
                    f'#!{sys.executable}\nimport json, sys\nfrom pathlib import Path\n'
                    'assert Path(sys.argv[1]).read_text() == "pinned npm"\n'
                    'print(json.dumps(sys.argv[2:]))\n')
                node.chmod(0o755)
                cli = binary.parent / 'lib/npm-cli.js'
                cli.parent.mkdir()
                cli.write_text('pinned npm')
                (binary / 'npm').symlink_to(cli)
                output = root / 'out'
                (output / 'native-guards').mkdir(parents=True)
                env = {**os.environ, 'WISP_NODE': str(node),
                       'PATH': str(output / 'native-guards')}
                install = runpy.run_path(str(ROOT / 'packages' / recipe / 'packaging_guards.py'))['install']
                install(output, env)
                packed = subprocess.run(['npm', 'pack', '--json', '--ignore-scripts'],
                                        env=env, capture_output=True, text=True)
                self.assertEqual(packed.returncode, 0, packed.stderr)
                self.assertEqual(json.loads(packed.stdout), ['pack', '--json', '--ignore-scripts'])
                for command in [['npm', 'install'], ['cargo', 'build'], ['rustc', 'input.rs']]:
                    rejected = subprocess.run(command, env=env, capture_output=True, text=True)
                    self.assertEqual(rejected.returncode, 97, rejected.stderr)
                attempts = (output / 'native-guards/attempts.log').read_text()
                self.assertIn("npm ['install']", attempts)
                self.assertIn("cargo ['build']", attempts)


if __name__ == '__main__':
    unittest.main()
