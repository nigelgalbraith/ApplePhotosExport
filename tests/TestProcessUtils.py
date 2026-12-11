# Test process execution and exclusive locks.
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from modules import ProcessUtils as processes


class TestProcessUtils(unittest.TestCase):
    def test_command(self):
        output = []
        code = processes.run_command([sys.executable, '-c', 'print("test"); raise SystemExit(7)'], output.append)
        self.assertEqual(code, 7)
        self.assertEqual(output, ['test'])

    def test_lock(self):
        with tempfile.TemporaryDirectory() as directory:
            with patch.object(Path, 'home', return_value=Path(directory)):
                descriptor = processes.acquire_lock('Test', 'test.lock')
                try:
                    with self.assertRaises(RuntimeError):
                        processes.acquire_lock('Test', 'test.lock')
                finally:
                    os.close(descriptor)
                descriptor = processes.acquire_lock('Test', 'test.lock')
                os.close(descriptor)
