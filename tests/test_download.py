import os
import tempfile
import unittest
from unittest.mock import patch

from download import download_files
from sftp_client import SFTPClient


class DownloadFilesTests(unittest.TestCase):
    def test_reports_file_and_byte_progress(self):
        progress = []
        transfer_progress = []
        logs = []
        clients = []

        class FakeSFTPClient:
            def __init__(self, _cfg):
                self.closed = False
                clients.append(self)

            def connect(self):
                pass

            def download(self, _remote_path, _local_path, callback=None):
                callback(50, 100)
                callback(100, 100)

            def close(self):
                self.closed = True

        with tempfile.TemporaryDirectory() as destination:
            with patch("download.SFTPClient", FakeSFTPClient):
                downloaded = download_files(
                    {},
                    ["/remote/file.csv"],
                    destination,
                    log=logs.append,
                    progress_cb=lambda *args: progress.append(args),
                    transfer_progress_cb=lambda *args: transfer_progress.append(
                        args
                    ),
                )

        self.assertEqual(progress, [(1, 1, "file.csv")])
        self.assertEqual(
            transfer_progress,
            [
                (1, 1, "file.csv", 50, 100),
                (1, 1, "file.csv", 100, 100),
                (1, 1, "file.csv", 100, 100),
            ],
        )
        self.assertEqual(downloaded, [os.path.join(destination, "file.csv")])
        self.assertIn("Download concluído", logs)
        self.assertTrue(clients[0].closed)

    def test_closes_connection_when_connect_fails(self):
        clients = []

        class FailingSFTPClient:
            def __init__(self, _cfg):
                self.closed = False
                clients.append(self)

            def connect(self):
                raise OSError("connection failed")

            def close(self):
                self.closed = True

        with patch("download.SFTPClient", FailingSFTPClient):
            with self.assertRaisesRegex(OSError, "connection failed"):
                download_files({}, ["/remote/file.csv"], tempfile.gettempdir())

        self.assertTrue(clients[0].closed)


class SFTPClientDownloadTests(unittest.TestCase):
    def test_forwards_transfer_callback(self):
        calls = []

        class FakeSFTP:
            def get(self, remote_path, local_path, callback=None):
                calls.append((remote_path, local_path, callback))

        client = SFTPClient({})
        client.sftp = FakeSFTP()
        callback = lambda transferred, total: None

        client.download("/remote/file.csv", "file.csv", callback=callback)

        self.assertEqual(calls, [("/remote/file.csv", "file.csv", callback)])


if __name__ == "__main__":
    unittest.main()
