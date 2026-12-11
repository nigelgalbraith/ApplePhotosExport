# Test copy modes and simulated copy sessions.
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from applications import FileFolderCopy as app
from modules.SessionUtils import read_session


class TestFileFolderCopy(unittest.TestCase):
    def test_modes(self):
        for mode, flag in zip(app.COPY_OPTIONS, ['--ignore-existing', None, '--ignore-times']):
            arguments = app.build_copy_arguments(mode)
            self.assertEqual('--ignore-existing' in arguments, flag == '--ignore-existing')
            self.assertEqual('--ignore-times' in arguments, flag == '--ignore-times')
            self.assertNotIn('--delete', arguments)
        with self.assertRaises(ValueError):
            app.build_copy_arguments('invalid')

    def test_legacy_session(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / 'source.txt'
            source.touch()
            destination = root / 'destination'
            destination.mkdir()
            data = dict(destination=str(destination), copy_mode=app.COPY_OPTIONS[0], source_count='1', source_0=str(source))
            self.assertEqual(app.restore_sources(data, destination), [source])
            data['sources'] = [str(source)]
            self.assertEqual(app.restore_sources(data, destination), [source])

    def test_simulated_copy(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / 'source.txt'
            source.write_text('original')
            for code, expected in [(0, 'COMPLETED'), (23, 'FAILED'), (130, 'INTERRUPTED')]:
                destination = root / str(code)
                destination.mkdir()
                with patch.object(app, 'select_paths', return_value=[str(destination)]), patch.object(app, 'select_sources', return_value=[source]), patch.object(app, 'select_options', return_value=app.COPY_OPTIONS[0]), patch.object(app, 'show_dialog', return_value='Start Copy'), patch.object(app, 'run_command', return_value=code) as command:
                    result = app.execute_copy()
                self.assertEqual(result, code)
                args = command.call_args.args[0]
                self.assertEqual(args[-2:], [str(source), str(destination) + '/'])
                self.assertIn('--ignore-existing', args)
                data = read_session(destination / 'CopyLogs/CopySession.json')
                self.assertEqual(data['status'], expected)
                self.assertEqual(source.read_text(), 'original')
