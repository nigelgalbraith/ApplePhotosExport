# Test JSON persistence and invalid sessions.
import tempfile
import unittest
from pathlib import Path
from modules.SessionUtils import read_session, write_session


class TestSessionUtils(unittest.TestCase):
    def test_round_trip(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'session.json'
            data = {'sources': ['Māori', 'folder with spaces'], 'status': 'RUNNING'}
            write_session(path, data)
            self.assertEqual(read_session(path), data)
            data['status'] = 'COMPLETED'
            write_session(path, data)
            self.assertEqual(read_session(path), data)
            self.assertEqual(list(path.parent.iterdir()), [path])

    def test_invalid(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'session.json'
            for content in ('[]', 'invalid JSON'):
                path.write_text(content)
                with self.assertRaises(ValueError):
                    read_session(path)
