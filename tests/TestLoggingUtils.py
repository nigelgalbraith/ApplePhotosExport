# Test progress and audit logging.
import tempfile
import unittest
from pathlib import Path
from modules.LoggingUtils import log_paths, write_log


class TestLoggingUtils(unittest.TestCase):
    def test_filter(self):
        with tempfile.TemporaryDirectory() as directory:
            progress, audit, suffix = log_paths(Path(directory), 'Copy')
            write_log('ordinary progress', progress, audit, 'error')
            write_log('ERROR: simulated', progress, audit, 'error')
            self.assertEqual(progress.read_text(), 'ordinary progress\nERROR: simulated\n')
            self.assertEqual(audit.read_text(), 'ERROR: simulated\n')
