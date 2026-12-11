# Test filesystem safety using temporary directories.
import tempfile
import unittest
from pathlib import Path
from modules import PathUtils as paths


class TestPathUtils(unittest.TestCase):
    def test_source_safety(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            destination = root / 'destination'
            destination.mkdir()
            source = root / 'source'
            source.mkdir()
            self.assertEqual(paths.validate_source(source, destination, [], 'CopyLogs'), source)
            with self.assertRaises(ValueError):
                paths.validate_source(root, destination, [], 'CopyLogs')
            with self.assertRaises(ValueError):
                paths.validate_source(source, destination, [source], 'CopyLogs')
            link = root / 'link'
            link.symlink_to(source)
            with self.assertRaises(ValueError):
                paths.validate_source(link, destination, [], 'CopyLogs')
            target = destination / source.name
            target.symlink_to(source)
            with self.assertRaises(ValueError):
                paths.validate_source(source, destination, [], 'CopyLogs')

    def test_tree_safety(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / 'source'
            source.mkdir()
            file = source / 'file'
            file.touch()
            paths.validate_copy_tree(source, root / 'target')
            link = source / 'link'
            link.symlink_to(file)
            with self.assertRaises(ValueError):
                paths.validate_copy_tree(source, root / 'target')
