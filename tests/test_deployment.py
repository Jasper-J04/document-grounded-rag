import subprocess
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch
from zipfile import ZipFile

from scripts import local_model, start
from scripts._lock import file_lock


class DeploymentTests(unittest.TestCase):
    def test_selects_native_archive_and_executable(self):
        targets = (
            ("Linux", "x86_64", "ubuntu-x64.tar.gz", "llama-server"),
            ("Linux", "aarch64", "ubuntu-arm64.tar.gz", "llama-server"),
            ("Darwin", "arm64", "macos-arm64.tar.gz", "llama-server"),
            ("Windows", "AMD64", "win-cpu-x64.zip", "llama-server.exe"),
            ("Windows", "ARM64", "win-cpu-arm64.zip", "llama-server.exe"),
        )
        for system, machine, suffix, executable in targets:
            with self.subTest(system=system, machine=machine), patch.multiple(
                local_model.platform, system=Mock(return_value=system), machine=Mock(return_value=machine),
            ):
                archive, digest, server = local_model.runtime_files()
                self.assertEqual(archive.name, f"{local_model.RUNTIME}-bin-{suffix}")
                self.assertRegex(digest, r"^[0-9a-f]{64}$")
                self.assertEqual(server.name, executable)

    def test_windows_zip_installs_dlls_beside_executable(self):
        with TemporaryDirectory() as temp:
            cache = Path(temp)
            model = cache / local_model.MODEL.name
            model.write_bytes(b"fixture")

            def download_windows_archive(request, archive, _digest):
                self.assertTrue(request.full_url.endswith("win-cpu-x64.zip"))
                with ZipFile(archive, "w") as bundle:
                    bundle.writestr("llama-server.exe", b"fixture")
                    bundle.writestr("ggml.dll", b"fixture")

            with patch.multiple(local_model, CACHE=cache, MODEL=model), patch.multiple(
                local_model.platform, system=Mock(return_value="Windows"), machine=Mock(return_value="AMD64"),
            ), patch.object(local_model, "download", side_effect=download_windows_archive), patch.object(local_model, "verify_file"):
                local_model.install()
                command = local_model.server_command(8081)
            executable = Path(command[0])
            self.assertTrue(executable.is_file())
            self.assertTrue(executable.with_name("ggml.dll").is_file())
            self.assertIn("8081", command)

    def test_launch_failure_cleans_up_both_models(self):
        model, embedding = Mock(spec=subprocess.Popen), Mock(spec=subprocess.Popen)
        model.poll.return_value = embedding.poll.return_value = None
        with TemporaryDirectory() as temp, patch.multiple(
            start, CACHE=Path(temp), install=Mock(), check_port=Mock(), server_command=Mock(return_value=["server"]),
            wait_ready=Mock(), runtime_files=Mock(),
        ), patch.object(subprocess, "Popen", side_effect=[model, embedding]), patch.object(
            subprocess, "run", side_effect=subprocess.CalledProcessError(1, "index"),
        ) as build:
            with self.assertRaises(subprocess.CalledProcessError):
                start.run(18081, 18082, 23000)
            self.assertEqual(build.call_args.kwargs["env"]["RAG_EMBED_BASE_URL"], "http://127.0.0.1:18082/v1")
        for child in (model, embedding):
            child.terminate.assert_called_once()
            child.wait.assert_called_once_with(timeout=5)

    def test_nonblocking_lock_is_released(self):
        with TemporaryDirectory() as temp:
            path = Path(temp) / "startup.lock"
            with file_lock(path):
                with self.assertRaises(BlockingIOError), file_lock(path, wait=False):
                    self.fail("The same lock was acquired twice.")
            with file_lock(path, wait=False):
                self.assertTrue(path.is_file())
