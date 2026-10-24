#!/usr/bin/env python3
"""Create expected matrices with the Python encoder from the pinned release."""
import hashlib
import importlib.util
import json
from pathlib import Path
import sys


def generate(upstream, destination):
    path = upstream / 'python/qrcodegen.py'
    spec = importlib.util.spec_from_file_location('upstream_qrcodegen', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    levels = {name: getattr(module.QrCode.Ecc, name.upper())
              for name in ['low', 'medium', 'quartile', 'high']}
    cases = []
    inputs = [
        ('empty', '', 'low', 4),
        ('numeric', '314159265358979323846264338327950288419716939937510', 'low', 4),
        ('alphanumeric', 'HELLO WORLD 1234 $%*+-./:', 'medium', 4),
        ('url', 'https://www.nayuki.io/page/qr-code-generator-library', 'quartile', 4),
        ('unicode', 'Hello, 世界! Καλημέρα 🌍', 'high', 4),
        ('xml-characters', '<svg onload="bad">&\'"\\\n\t', 'medium', 4),
        ('composed', 'café', 'low', 4),
        ('decomposed', 'cafe\u0301', 'low', 4),
        ('no-border', 'quiet zone', 'medium', 0),
        ('max-border', 'quiet zone', 'medium', 32),
        ('binary-capacity-low', 'a' * 2953, 'low', 4),
        ('binary-capacity-high', 'a' * 1273, 'high', 4),
        ('numeric-capacity', '1' * 7089, 'low', 4),
    ]
    for level in levels:
        inputs.append(('exact-ecc-' + level, 'Error correction control: ' + 'abcdef0123456789' * 5, level, 4))
    for name, text, level, border in inputs:
        qr = module.QrCode.encode_segments(module.QrSegment.make_segments(text),
            levels[level], minversion=1, maxversion=40, mask=-1, boostecl=False)
        rows = [''.join('1' if qr.get_module(x, y) else '0' for x in range(qr.get_size()))
                for y in range(qr.get_size())]
        matrix = ''.join(rows)
        cases.append({'name': name, 'text': text, 'level': level, 'quietZone': border,
                      'size': qr.get_size(), 'rows': rows, 'mask': qr.get_mask(),
                      'matrixSha256': hashlib.sha256(matrix.encode()).hexdigest()})
    errors = [
        {'name': 'nul', 'text': 'before\0after', 'level': 'low', 'quietZone': 4,
         'error': 'text must not contain NUL'},
        {'name': 'leading-nul', 'text': '\0', 'level': 'high', 'quietZone': 4,
         'error': 'text must not contain NUL'},
        {'name': 'border-too-large', 'text': 'hello', 'level': 'low', 'quietZone': 33,
         'error': 'quiet-zone must be at most 32 modules'},
        {'name': 'border-u32-max', 'text': 'hello', 'level': 'low', 'quietZone': 4294967295,
         'error': 'quiet-zone must be at most 32 modules'},
    ]
    for name, text, level in [('binary-overflow-low', 'a' * 2954, 'low'),
                              ('binary-overflow-high', 'a' * 1274, 'high'),
                              ('numeric-overflow', '1' * 7090, 'low')]:
        try:
            module.QrCode.encode_segments(module.QrSegment.make_segments(text), levels[level], boostecl=False)
        except module.DataTooLongError:
            pass
        else:
            raise AssertionError('upstream accepted expected overflow: ' + name)
        errors.append({'name': name, 'text': text, 'level': level, 'quietZone': 4,
                       'error': 'text does not fit a QR code'})
    data = {'reference': 'Nayuki QR-Code-generator v1.8.0 Python',
            'referenceSha256': hashlib.sha256(path.read_bytes()).hexdigest(),
            'cases': cases, 'errors': errors}
    destination.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps({'referenceCases': len(cases), 'errorCases': len(errors),
                      'referenceSha256': data['referenceSha256']}))


if __name__ == '__main__':
    generate(Path(sys.argv[1]), Path(sys.argv[2]))
