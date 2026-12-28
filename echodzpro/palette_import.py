"""Validated, non-executable 256-entry RGB palette interchange and storage."""
import csv
import io
import json
import os
from pathlib import Path
import re
import tempfile

import numpy as np

MAX_BYTES = 1024 * 1024


def _colors(rows):
    if not isinstance(rows, list) or len(rows) != 256:
        raise ValueError('A palette must contain exactly 256 RGB entries.')
    if any(not isinstance(row, list) or len(row) != 3 or any(type(x) is not int or not 0 <= x <= 255 for x in row) for row in rows):
        raise ValueError('Each color must contain three integer RGB values from 0 to 255.')
    return np.asarray(rows, dtype=np.uint8)


def read_palette(path):
    """Read JSON RGB arrays or CSV rows (optional index and header)."""
    path = Path(path)
    if path.stat().st_size > MAX_BYTES:
        raise ValueError('Palette file is too large.')
    data = path.read_bytes()
    if len(data) > MAX_BYTES:
        raise ValueError('Palette file is too large.')
    text = data.decode('utf-8-sig')
    if path.suffix.lower() == '.json':
        obj = json.loads(text)
        return _colors(obj.get('colors') if isinstance(obj, dict) else obj)
    if path.suffix.lower() == '.csv':
        rows = [r for r in csv.reader(io.StringIO(text)) if r and any(x.strip() for x in r)]
        if rows and any(not x.strip().lstrip('+-').isdigit() for x in rows[0]):
            rows.pop(0)
        parsed = []
        for i, row in enumerate(rows):
            vals = [int(x.strip()) for x in row]
            if len(vals) == 4:
                if vals[0] != i:
                    raise ValueError('CSV indices must run from 0 to 255.')
                vals = vals[1:]
            parsed.append(vals)
        return _colors(parsed)
    raise ValueError('Choose a JSON or CSV palette.')


def save_palette(directory, name, colors):
    """Publish without overwriting; name is a safe single filename stem."""
    if (not isinstance(name, str) or not re.fullmatch(r'[^\W_][\w -]{0,63}', name, flags=re.UNICODE)
            or name.rstrip(' .') != name or name.upper() in {'CON','PRN','AUX','NUL',
                *(f'COM{i}' for i in range(1,10)), *(f'LPT{i}' for i in range(1,10))}):
        raise ValueError('Use a name of up to 64 letters, numbers, spaces, hyphens or underscores.')
    lut = _colors(np.asarray(colors).tolist())
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    target = directory / (name + '.json')
    payload = json.dumps({'format':'EchoDZPRO RGB palette','version':1,'name':name,'colors':lut.tolist()}, separators=(',', ':')).encode('utf-8')
    with tempfile.TemporaryDirectory(prefix='.palette-', dir=directory) as tmp:
        pending = Path(tmp) / 'palette.json'
        pending.write_bytes(payload)
        os.link(pending, target)
    return target
