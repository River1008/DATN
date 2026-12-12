import argparse
import hashlib
import json
import os
from pathlib import Path
import socket
import subprocess
import tempfile
import time
import unittest
import urllib.error
import urllib.request

PROJECT = Path(__file__).resolve().parents[2]
PYTHON = PROJECT / 'python/python.exe'
PS = Path(os.environ['WINDIR']) / 'System32/WindowsPowerShell/v1.0/powershell.exe'
INSTALLER = None

SERVER = '''import hashlib, os, sys
from fastapi import FastAPI
import uvicorn
app = FastAPI()
root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
mode = os.getenv('IRIS_SERVICE_TEST_MODE', 'old')
@app.get('/health')
def health():
    data = dict(status='healthy', models_loaded=True, service='Iris Biometrics Test', release='new' if mode == 'new' else 'old')
    if mode == 'unrelated': data['service'] = 'Unrelated application'
    if mode in ('new', 'other-id'):
        data['installation_id'] = hashlib.sha256(os.path.normcase(root).replace('\\\\','/').encode()).hexdigest()
        if mode == 'other-id': data['installation_id'] = 'different-installation'
    return data
def endpoint(): return {'ok': True}
names = ('enroll', 'verify') if mode != 'new' else ('inspect', 'enroll', 'enroll_multi', 'verify', 'verify_hybrid', 'liveness/start', 'liveness/frame')
for name in names: app.add_api_route('/api/' + name, endpoint, methods=['GET'] if mode == 'wrong-method' else ['POST'])
if __name__ == '__main__': uvicorn.run(app, host='127.0.0.1', port=int(sys.argv[1]))
'''


def free_port():
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        return sock.getsockname()[1]


class ServiceControlTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.deployment = PROJECT / 'deployment'
        if INSTALLER:
            cls.package = tempfile.TemporaryDirectory(prefix='IRIS packaged service tests ')
            cls.addClassCleanup(cls.package.cleanup)
            payload = Path(cls.package.name) / 'payload'
            subprocess.run([str(INSTALLER), '--extract', str(payload)], check=True, timeout=30)
            cls.deployment = payload / 'deployment'

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='IRIS service thu nghiem ')
        self.base = Path(self.temp.name)
        self.root = self.make_root('selected installation')
        self.servers = []
        self.cleanup_pids = []

    def make_root(self, name):
        root = self.base / name
        (root / 'ai_service').mkdir(parents=True)
        (root / 'ai_service/main.py').write_text(SERVER, encoding='utf-8')
        (root / 'release.json').write_text('{"version":"new"}', encoding='utf-8')
        return root

    def start(self, *, root=None, mode='old', absolute=False, reload=False, launcher='main'):
        root = root or self.root
        port = free_port()
        env = dict(os.environ, IRIS_SERVICE_TEST_MODE=mode, PYTHONUTF8='1')
        if reload:
            command = [str(PYTHON), '-m', 'uvicorn', 'main:app', '--host', '127.0.0.1', '--port', str(port), '--reload', '--reload-dir', str(root / 'ai_service')]
        elif launcher in ('custom', 'inline'):
            filename = root / 'ai_service/legacy_security_server.py'
            filename.write_text(SERVER, encoding='utf-8')
            if launcher == 'inline':
                command = [str(PYTHON), '-c', "import runpy; runpy.run_path('legacy_security_server.py', run_name='__main__')", str(port)]
            else:
                command = [str(PYTHON), str(filename) if absolute else filename.name, str(port)]
        else:
            command = [str(PYTHON), str(root / 'ai_service/main.py') if absolute else 'main.py', str(port)]
        process = subprocess.Popen(command, cwd=root / 'ai_service', env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.servers.append(process)
        deadline = time.monotonic() + 20
        while time.monotonic() < deadline:
            try:
                urllib.request.urlopen(f'http://127.0.0.1:{port}/health', timeout=.5).close()
                return process, port
            except OSError:
                time.sleep(.1)
        self.fail('test server did not start')

    def ps(self, function, port, root=None, hide_command_pid=None):
        root = root or self.root
        quote = lambda value: "'" + str(value).replace("'", "''") + "'"
        script = "$ErrorActionPreference='Stop'; . " + quote(self.deployment / 'Service-Control.ps1') + '; '
        if hide_command_pid is not None:
            script += '''function Get-CimInstance {
                [CmdletBinding()]param([string]$ClassName,[string]$Filter)
                $items=CimCmdlets\\Get-CimInstance @PSBoundParameters
                foreach($item in $items) {
                    if($item.ProcessId -eq __PID__) {
                        $view=$item | Select-Object ProcessId,ParentProcessId,Name,ExecutablePath,CreationDate,CommandLine
                        $view.CommandLine=$null
                        $view
                    } else { $item }
                }
            }; '''.replace('__PID__', str(hide_command_pid))
        if function == 'Ensure-IrisAIReady':
            script += "$env:IRIS_SERVICE_TEST_MODE='new'; "
            arguments = '"' + str(root / 'ai_service/main.py') + '" ' + str(port)
            script += f'Ensure-IrisAIReady -Root {quote(root)} -Python {quote(PYTHON)} -Port {port} -StartupTimeout 20 -Arguments {quote(arguments)}'
        else:
            script += f'Stop-IrisAIListener -Root {quote(root)} -Port {port}'
        result = subprocess.run([str(PS), '-NoProfile', '-ExecutionPolicy', 'Bypass', '-Command', script], capture_output=True, timeout=50)
        pid_file = root / '.runtime/ai.pid'
        if pid_file.exists():
            self.cleanup_pids.append(int(pid_file.read_text(encoding='utf-8-sig').strip()))
        return result

    def tearDown(self):
        for pid in self.cleanup_pids:
            subprocess.run([str(PS), '-NoProfile', '-Command', f'Stop-Process -Id {pid} -ErrorAction SilentlyContinue'], capture_output=True, timeout=10)
        for process in self.servers:
            if process.poll() is None:
                process.terminate()
            process.wait(timeout=10)
        self.temp.cleanup()

    def test_relative_legacy_server_is_replaced_and_new_liveness_apis_are_ready(self):
        old, port = self.start()
        result = self.ps('Ensure-IrisAIReady', port)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIsNotNone(old.poll())
        health = json.load(urllib.request.urlopen(f'http://127.0.0.1:{port}/health'))
        self.assertEqual(health['release'], 'new')
        expected = hashlib.sha256(os.path.normcase(str(self.root)).replace('\\', '/').encode()).hexdigest()
        self.assertEqual(health['installation_id'], expected)
        schema = json.load(urllib.request.urlopen(f'http://127.0.0.1:{port}/openapi.json'))
        self.assertIn('/api/liveness/start', schema['paths'])
        self.assertIn('/api/liveness/frame', schema['paths'])

    def test_legacy_custom_script_is_replaced_even_without_a_known_entrypoint(self):
        old, port = self.start(launcher='custom')
        result = self.ps('Ensure-IrisAIReady', port)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIsNotNone(old.poll())
        diagnostic = json.loads((self.root / '.runtime/logs/ai-startup-diagnostic.json').read_text(encoding='utf-8'))
        self.assertEqual(diagnostic['decision'], 'verified_legacy_iris_python_listener')
        self.assertNotIn('command_line', diagnostic['processes'][0])

    def test_inline_legacy_python_launcher_is_replaced(self):
        old, port = self.start(launcher='inline')
        result = self.ps('Ensure-IrisAIReady', port)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIsNotNone(old.poll())

    def test_missing_command_metadata_does_not_block_verified_legacy_iris(self):
        old, port = self.start(launcher='custom')
        result = self.ps('Ensure-IrisAIReady', port, hide_command_pid=old.pid)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIsNotNone(old.poll())
        health = json.load(urllib.request.urlopen(f'http://127.0.0.1:{port}/health'))
        self.assertEqual(health['release'], 'new')
        diagnostic = json.loads((self.root / '.runtime/logs/ai-startup-diagnostic.json').read_text(encoding='utf-8'))
        self.assertFalse(diagnostic['processes'][0]['command_available'])

    def test_already_current_service_is_reused(self):
        current, port = self.start(mode='new')
        result = self.ps('Ensure-IrisAIReady', port)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIsNone(current.poll())
        self.assertFalse((self.root / '.runtime/ai.pid').exists())

    def test_unrelated_application_is_not_stopped(self):
        process, port = self.start(mode='unrelated')
        result = self.ps('Stop-IrisAIListener', port)
        self.assertNotEqual(result.returncode, 0)
        self.assertIsNone(process.poll())

    def test_explicit_other_installation_is_not_stopped(self):
        other = self.make_root('other installation')
        process, port = self.start(root=other, absolute=True)
        result = self.ps('Stop-IrisAIListener', port)
        self.assertNotEqual(result.returncode, 0)
        self.assertIsNone(process.poll())

    def test_other_absolute_custom_script_is_not_stopped(self):
        other = self.make_root('other custom installation')
        process, port = self.start(root=other, absolute=True, launcher='custom')
        result = self.ps('Stop-IrisAIListener', port)
        self.assertNotEqual(result.returncode, 0)
        self.assertIsNone(process.poll())

    def test_iris_named_service_without_correct_post_signature_is_not_stopped(self):
        process, port = self.start(mode='wrong-method', launcher='custom')
        result = self.ps('Stop-IrisAIListener', port)
        self.assertNotEqual(result.returncode, 0)
        self.assertIsNone(process.poll())

    def test_other_installation_identity_is_not_stopped(self):
        process, port = self.start(mode='other-id')
        result = self.ps('Stop-IrisAIListener', port)
        self.assertNotEqual(result.returncode, 0)
        self.assertIsNone(process.poll())

    def test_uvicorn_reload_supervisor_and_worker_release_the_port(self):
        process, port = self.start(reload=True)
        result = self.ps('Stop-IrisAIListener', port)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIsNotNone(process.poll())
        with self.assertRaises(OSError):
            urllib.request.urlopen(f'http://127.0.0.1:{port}/health', timeout=1)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__, add_help=False)
    parser.add_argument('--installer', type=Path, help='Test Service-Control.ps1 embedded in this EXE')
    options, remaining = parser.parse_known_args()
    INSTALLER = options.installer.resolve() if options.installer else None
    unittest.main(argv=[__file__, *remaining], verbosity=2)
