
import sys as _sys

for _stream in (_sys.stdout, _sys.stderr):
    if hasattr(_stream, 'reconfigure'):
        _stream.reconfigure(encoding='utf-8', errors='replace')
