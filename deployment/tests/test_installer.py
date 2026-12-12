import ctypes
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

EXE = Path(sys.argv.pop(1)).resolve()
PROJECT = Path(__file__).resolve().parents[2]
POWERSHELL = str(Path(os.environ['WINDIR']) / 'System32/WindowsPowerShell/v1.0/powershell.exe')


class InstallerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory(prefix='IRIS bo cai thu nghiem ')
        cls.base = Path(cls.temp.name)
        cls.payload = cls.base / 'extracted'
        result = subprocess.run([str(EXE), '--extract', str(cls.payload)], timeout=30)
        if result.returncode:
            raise RuntimeError('EXE extraction failed')
        cls.manifest = json.loads((cls.payload / 'install-manifest.json').read_text(encoding='utf-8'))

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def target(self):
        return self.base / ('Máy đích dữ liệu cũ ' + self._testMethodName)

    def update(self, target, source=None):
        return subprocess.run([
            POWERSHELL, '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File',
            str(self.payload / 'deployment/Apply-Update.ps1'), '-SourceDirectory',
            str(source or self.payload), '-Destination', str(target), '-ApplyOnly'
        ], capture_output=True, encoding='utf-8', errors='replace', timeout=90)

    def old_install(self, target):
        (target / 'ai_service').mkdir(parents=True)
        (target / 'web_admin').mkdir()
        (target / 'ai_service/main.py').write_bytes(b'old AI code')
        (target / 'web_admin/login.php').write_bytes(b'old login code')

    def assert_payload(self, target):
        for entry in self.manifest['files']:
            self.assertEqual(hashlib.sha256((target / entry['path']).read_bytes()).hexdigest(), entry['sha256'], entry['path'])

    def test_package_is_complete_and_excludes_user_data(self):
        self.assertGreater(len(self.manifest['files']), 60)
        self.assert_payload(self.payload)
        packaged = {entry['path'] for entry in self.manifest['files']}
        self.assertIn('ai_service/models/face_mesh_192.onnx', packaged)
        self.assertIn('ai_service/models/face_mesh_LICENSE.txt', packaged)
        self.assertIn('ai_service/models/face_mesh_SOURCE.txt', packaged)
        for entry in self.manifest['files']:
            path = entry['path']
            self.assertNotIn('iris_database', path)
            self.assertFalse(path.startswith(('.env', '.runtime/', 'python/', 'database/', '.git/')))
        self.assertFalse((self.payload / '.env').exists())
        self.assertEqual((self.payload / 'deployment/Apply-Update.ps1').read_bytes(), (PROJECT / 'deployment/Apply-Update.ps1').read_bytes())
        for name in ('Service-Control.ps1', 'Setup.ps1', 'Verify-Installation.ps1'):
            self.assertEqual((self.payload / 'deployment' / name).read_bytes(), (PROJECT / 'deployment' / name).read_bytes())

    def test_install_into_empty_unicode_path(self):
        target = self.target()
        result = self.update(target)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assert_payload(target)
        state = json.loads((target / '.runtime/installed-release.json').read_text(encoding='utf-8'))
        self.assertEqual(state['state'], 'code_installed')
        self.assertFalse((target / 'ai_service/iris_database.json').exists())

    def test_existing_data_settings_and_unrelated_files_survive_repeat_updates(self):
        target = self.target()
        self.old_install(target)
        preserved = {
            '.runtime/config.json': b'{"DB_USER":"keep-local-user","BIOMETRIC_FILE":".runtime/iris_database.json"}',
            '.runtime/iris_database.json': b'{"existing-employee":[1,2,3]}',
            'ai_service/iris_database.json': b'{"legacy-employee":[4,5,6]}',
            '.env': b'GEMINI_API_KEY=local-test-sentinel',
            '.runtime/mysql-data/sentinel.ibd': b'database must survive',
            'python/sentinel': b'python must survive',
            'web_admin/uploads/portrait.png': b'portrait must survive',
            'personal-note.txt': b'unrelated file'
        }
        for name, contents in preserved.items():
            file = target / name
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_bytes(contents)
        for _ in range(2):
            result = self.update(target)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assert_payload(target)
            for name, contents in preserved.items():
                self.assertEqual((target / name).read_bytes(), contents, name)
        backups = sorted((target / '.runtime/backups').iterdir())
        self.assertEqual(len(backups), 2)
        self.assertEqual((backups[0] / 'files/ai_service/main.py').read_bytes(), b'old AI code')

    def test_legacy_literal_database_configuration_is_migrated(self):
        target = self.target()
        self.old_install(target)
        (target / 'web_admin/config.php').write_text("<?php define('DB_HOST','127.0.0.1'); define('DB_PORT',3307); define('DB_USER','local-test'); define('DB_PASS','test-pass'); define('DB_NAME','local_iris');", encoding='utf-8')
        result = self.update(target)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        config = json.loads((target / '.runtime/config.json').read_text(encoding='utf-8'))
        self.assertEqual(config['DB_USER'], 'local-test')
        self.assertEqual(config['DB_PASS'], 'test-pass')
        self.assertEqual(str(config['DB_PORT']), '3307')

    def test_readonly_code_can_be_updated_and_attributes_are_preserved(self):
        target = self.target()
        self.old_install(target)
        main = target / 'ai_service/main.py'
        main.chmod(0o444)
        try:
            result = self.update(target)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assert_payload(target)
            attrs = ctypes.windll.kernel32.GetFileAttributesW(str(main))
            self.assertTrue(attrs & 1, 'original ReadOnly attribute should be preserved')
        finally:
            main.chmod(0o666)

    def test_file_open_without_delete_sharing_uses_safe_copy_fallback(self):
        target = self.target()
        self.old_install(target)
        kernel = ctypes.WinDLL('kernel32', use_last_error=True)
        kernel.CreateFileW.argtypes = [ctypes.c_wchar_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p]
        kernel.CreateFileW.restype = ctypes.c_void_p
        kernel.CloseHandle.argtypes = [ctypes.c_void_p]
        handle = kernel.CreateFileW(str(target / 'web_admin/login.php'), 0x80000000, 3, None, 3, 0, None)
        self.assertNotEqual(handle, ctypes.c_void_p(-1).value)
        try:
            result = self.update(target)
        finally:
            kernel.CloseHandle(handle)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('Ghi de noi dung da sao luu', result.stdout)
        self.assert_payload(target)

    def test_identical_locked_file_is_skipped_on_repeat_update(self):
        target = self.target()
        self.old_install(target)
        first = self.update(target)
        self.assertEqual(first.returncode, 0, first.stdout + first.stderr)
        kernel = ctypes.WinDLL('kernel32', use_last_error=True)
        kernel.CreateFileW.argtypes = [ctypes.c_wchar_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p]
        kernel.CreateFileW.restype = ctypes.c_void_p
        kernel.CloseHandle.argtypes = [ctypes.c_void_p]
        handle = kernel.CreateFileW(str(target / 'web_admin/login.php'), 0x80000000, 1, None, 3, 0, None)
        self.assertNotEqual(handle, ctypes.c_void_p(-1).value)
        try:
            result = self.update(target)
        finally:
            kernel.CloseHandle(handle)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('cap nhat 0 file', result.stdout)
        self.assert_payload(target)

    def test_wrong_nonempty_folder_is_untouched(self):
        target = self.target()
        target.mkdir()
        (target / 'sentinel').write_bytes(b'leave alone')
        result = self.update(target)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(sorted(p.name for p in target.iterdir()), ['sentinel'])

    def test_missing_or_corrupt_payload_is_rejected_before_any_write(self):
        for corruption in ('missing', 'changed'):
            target = self.target() / corruption
            self.old_install(target)
            source = self.base / ('broken-payload-' + corruption)
            shutil.copytree(self.payload, source)
            victim = source / 'ai_service/core/active_liveness.py'
            if corruption == 'missing':
                victim.unlink()
            else:
                victim.write_bytes(b'corrupted in transit')
            result = self.update(target, source)
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual((target / 'ai_service/main.py').read_bytes(), b'old AI code')
            self.assertFalse((target / '.runtime').exists())

    def test_path_traversal_payload_is_rejected(self):
        target = self.target()
        source = self.base / 'traversal-payload'
        shutil.copytree(self.payload, source)
        manifest_file = source / 'install-manifest.json'
        data = json.loads(manifest_file.read_text(encoding='utf-8'))
        data['files'][0]['path'] = '../outside-file'
        manifest_file.write_text(json.dumps(data), encoding='utf-8')
        result = self.update(target, source)
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(target.exists())
        self.assertFalse((self.base / 'outside-file').exists())

    def test_locked_destination_triggers_code_rollback(self):
        target = self.target()
        self.old_install(target)
        main = target / 'ai_service/main.py'
        main.chmod(0o444)
        kernel = ctypes.WinDLL('kernel32', use_last_error=True)
        kernel.CreateFileW.argtypes = [ctypes.c_wchar_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p]
        kernel.CreateFileW.restype = ctypes.c_void_p
        kernel.CloseHandle.argtypes = [ctypes.c_void_p]
        handle = kernel.CreateFileW(str(target / 'web_admin/login.php'), 0x80000000, 1, None, 3, 0, None)
        self.assertNotEqual(handle, ctypes.c_void_p(-1).value)
        try:
            result = self.update(target)
        finally:
            kernel.CloseHandle(handle)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual((target / 'ai_service/main.py').read_bytes(), b'old AI code')
        self.assertEqual((target / 'web_admin/login.php').read_bytes(), b'old login code')
        self.assertFalse((target / 'release.json').exists())
        self.assertIn('Da phuc hoi code cu', result.stdout)
        self.assertIn('web_admin/login.php', result.stdout)
        self.assertIn('Win32', result.stdout)
        self.assertTrue(ctypes.windll.kernel32.GetFileAttributesW(str(main)) & 1)
        main.chmod(0o666)

    def test_only_services_from_selected_installation_are_stopped(self):
        target = self.target()
        other = self.base / 'unrelated installation'
        self.old_install(target)
        self.old_install(other)
        for root in (target, other):
            (root / 'ai_service/main.py').write_text('import time; time.sleep(90)', encoding='utf-8')
        processes = [subprocess.Popen([str(PROJECT / 'python/python.exe'), str(root / 'ai_service/main.py')], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) for root in (target, other)]
        try:
            result = self.update(target)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIsNotNone(processes[0].poll())
            self.assertIsNone(processes[1].poll(), 'updater stopped an unrelated service')
        finally:
            for process in processes:
                if process.poll() is None:
                    process.terminate()
                process.wait(timeout=10)


if __name__ == '__main__':
    unittest.main(verbosity=2)
