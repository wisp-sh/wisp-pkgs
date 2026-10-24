#!/usr/bin/env python3
"""Focused regressions for tool selection and byte-exact SQLite dedication."""
import json
import os
from pathlib import Path
import sys
import tempfile
from unittest.mock import patch

from build import decode_wave_string, encode_wave_string, sqlite_notice, tool_path


def main():
    checks = []
    assert decode_wave_string(r'"\\u{80} \u{10ffff} \u{0}"') == '\\u{80} ' + chr(0x10ffff) + ' \0'
    for text in ['\0\b\f', r'\u0000', '\x7f' + chr(0x10ffff), 'λ and \"quotes\"\\']:
        assert decode_wave_string(encode_wave_string(text)) == text
    checks.append('WAVE Unicode escapes and literal backslashes')
    with tempfile.TemporaryDirectory(prefix='recipe-checks-') as tmp:
        root = Path(tmp)
        # Existing alternate paths exercise precedence without running compilers.
        default = root / 'default'
        alternate = root / 'alternate'
        default.symlink_to(Path(__file__).resolve())
        alternate.symlink_to(Path(__file__).resolve())
        missing = root / 'missing'
        for primary, alias in [('WISP_CLI', 'WISP'), ('WISP_PREVIEW1_ADAPTER', 'VISE_PREVIEW1_ADAPTER')]:
            with patch.dict(os.environ, {}, clear=True):
                assert tool_path(primary, default, alias) == default
                os.environ[alias] = str(alternate)
                assert tool_path(primary, default, alias) == alternate
                os.environ[primary] = str(default)
                assert tool_path(primary, missing, alias) == default
                assert tool_path(primary, missing, alias).is_file()
                os.environ[primary] = str(missing)
                assert tool_path(primary, default, alias) == missing
                assert not tool_path(primary, default, alias).is_file()
            checks.append(primary + ' precedence, alias, and no fallback')
        block = (b'/*\r\n** 2001 September 15\r\n**\r\n'
                 b'** The author disclaims copyright to this source code.  In place of\r\n'
                 b'** a legal notice, here is a blessing:\r\n**\r\n'
                 b'**    May you do good and not evil.\r\n'
                 b'**    May you find forgiveness for yourself and forgive others.\r\n'
                 b'**    May you share freely, never taking more than you give.\r\n'
                 b'**\r\n*************************************************************************\r\n'
                 b'** Internal interface definitions for SQLite.\r\n**\r\n*/\r\n')
        fixture = root / 'sqlite3.c'
        fixture.write_bytes(b'/* header */\r\n' * 40 + block + b'int unrelated;\r\n')
        assert sqlite_notice(fixture) == block
        fixture.write_bytes(block.replace(b'May you do good and not evil.', b'incomplete'))
        try:
            sqlite_notice(fixture)
        except RuntimeError:
            pass
        else:
            raise AssertionError('incomplete dedication accepted')
        checks.append('complete dedication comment and original CRLF bytes')
        upstream = Path(sys.argv[1]) / 'sqlite3.c'
        if upstream.is_file():
            lines = upstream.read_bytes().splitlines(keepends=True)
            start = next(i for i, line in enumerate(lines) if line == b'** 2001 September 15\n') - 1
            end = next(i for i in range(start, len(lines)) if b'*/' in lines[i])
            assert sqlite_notice(upstream) == b''.join(lines[start:end+1])
            checks.append('pinned upstream full dedication bytes')
    print(json.dumps({'passed': True, 'checks': checks}))


if __name__ == '__main__':
    main()
