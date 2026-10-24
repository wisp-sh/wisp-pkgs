"""Keep failed gojq compiler diagnostics available in CI without a build archive."""
import importlib.util
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch


SPEC = importlib.util.spec_from_file_location(
    'gojq_recipe', Path(__file__).resolve().parents[1] / 'packages/gojq/build.py')
recipe = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(recipe)


class GoJQDiagnostics(unittest.TestCase):
    def invoke(self, output, expected=0):
        with tempfile.TemporaryDirectory() as temporary:
            out = Path(temporary)
            (out / 'logs').mkdir()
            report = {'commands': [], 'logs': []}
            with patch.object(recipe.subprocess, 'run', return_value=output) as child:
                try:
                    result = recipe.run_command('build-library', ['wisp', 'build'], out=out,
                                                report=report, expected=expected)
                    message = None
                except RuntimeError as error:
                    result, message = None, str(error)
            return result, message, report, (out / 'logs/build-library.log').read_text(), child

    def test_failed_build_exposes_stdout_and_stderr_and_keeps_report(self):
        output = subprocess.CompletedProcess([], 1, 'compiler phase\n', 'actual compiler failure\n')
        result, message, report, log, _ = self.invoke(output)
        self.assertIsNone(result)
        self.assertIn('build-library exited 1', message)
        self.assertIn(output.stdout + output.stderr, message)
        self.assertIn(output.stdout + output.stderr, log)
        self.assertEqual(report['commands'][0]['exitCode'], 1)
        self.assertEqual(report['logs'], ['logs/build-library.log'])

    def test_console_diagnostic_is_bounded_but_full_local_log_survives(self):
        output = subprocess.CompletedProcess([], 1, 'start\n' + 'x' * 12000, '\nroot cause\n')
        _, message, _, log, _ = self.invoke(output)
        self.assertTrue(message.endswith('\nroot cause\n'))
        self.assertLess(len(message), 8400)
        self.assertIn(output.stdout + output.stderr, log)

    def test_expected_nonzero_query_result_is_not_a_build_failure(self):
        output = subprocess.CompletedProcess([], 3, '', 'query parse error\n')
        result, message, report, _, child = self.invoke(output, expected=3)
        self.assertIs(result, output)
        self.assertIsNone(message)
        self.assertEqual(report['commands'][0]['exitCode'], 3)
        child.assert_called_once_with(['wisp', 'build'], input=None, text=True,
                                      capture_output=True, env=None, timeout=600)


if __name__ == '__main__':
    unittest.main()
