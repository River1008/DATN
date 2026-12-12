from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import subprocess
import tempfile
import threading
import unittest

ROOT = Path(__file__).resolve().parents[2]
POWERSHELL = str(Path(os.environ['WINDIR']) / 'System32/WindowsPowerShell/v1.0/powershell.exe')
REQUIRED = ('inspect', 'enroll', 'enroll_multi', 'verify', 'verify_hybrid', 'liveness/start', 'liveness/frame')


class VerifyInstallationTests(unittest.TestCase):
    def check_server(self, *, missing_api=False, old_ai=False, old_web=False):
        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                if self.path == '/health':
                    data = {'status': 'healthy', 'models_loaded': True, 'service': 'Iris Biometrics Test', 'release': 'old' if old_ai else 'verify-test'}
                elif self.path == '/openapi.json':
                    names = REQUIRED[1:] if missing_api else REQUIRED
                    data = {'paths': {'/api/' + name: {'post': {'responses': {}}} for name in names}}
                elif self.path == '/web_admin/install_status.php':
                    data = {'release': 'old' if old_web else 'verify-test'}
                else:
                    body = (b'<script src="active_liveness.js"></script>' if self.path.endswith('login.php') else b'x' * 150)
                    self.send_response(200)
                    self.send_header('Content-Type', 'text/html')
                    self.end_headers()
                    self.wfile.write(body)
                    return
                self.send_response(200)
                self.send_header('Content-Type', 'application/json')
                self.end_headers()
                self.wfile.write(json.dumps(data).encode())

            def log_message(self, *_args):
                pass

        with tempfile.TemporaryDirectory(prefix='IRIS verify ') as temp:
            (Path(temp) / 'release.json').write_text('{"version":"verify-test"}', encoding='utf-8')
            server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            base = f'http://127.0.0.1:{server.server_port}'
            try:
                return subprocess.run([
                    POWERSHELL, '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File',
                    str(ROOT / 'deployment/Verify-Installation.ps1'), '-Root', temp,
                    '-ApiBaseUrl', base, '-WebBaseUrl', base
                ], capture_output=True, timeout=30)
            finally:
                server.shutdown()
                server.server_close()
                thread.join(timeout=5)

    def test_matching_version_and_all_scan_apis_pass(self):
        result = self.check_server()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_healthy_ai_missing_new_endpoint_is_rejected(self):
        result = self.check_server(missing_api=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(b'/api/inspect', result.stderr)

    def test_old_running_ai_is_rejected(self):
        self.assertNotEqual(self.check_server(old_ai=True).returncode, 0)

    def test_web_running_from_old_release_is_rejected(self):
        self.assertNotEqual(self.check_server(old_web=True).returncode, 0)


if __name__ == '__main__':
    unittest.main(verbosity=2)
