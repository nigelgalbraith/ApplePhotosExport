# Test export settings, results and simulated sessions.
import itertools
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from applications import ApplePhotosExport as app
from modules.SessionUtils import read_session, write_session


class TestApplePhotosExport(unittest.TestCase):
    def test_argument_combinations(self):
        organisations = [ ['--directory', '{album}', '--in-album'], ['--directory', '{folder_album}', '--in-album'], ['--directory', '{created.year}'], ['--directory', '{created.year}/{created.mm}'], ['--directory', '{created.year}/{created.mm}/{created.dd}'], [], ['--not-in-album'] ]
        versions = [['--skip-edited'], ['--skip-original-if-edited'], []]
        media = [[], ['--only-photos', '--skip-live'], ['--only-movies']]
        for i, j, k, cloud, update in itertools.product(range(7), range(3), range(3), (False, True), (False, True)):
            data = dict(organisation=list(app.ORGANISATION_OPTIONS)[i], versions=list(app.VERSION_OPTIONS)[j], media=list(app.MEDIA_OPTIONS)[k], download_missing='Enabled' if cloud else 'Disabled', incremental_export='Enabled' if update else 'Disabled')
            expected = organisations[i] + versions[j] + media[k]
            if cloud:
                expected += ['--download-missing', '--use-photokit']
            if update:
                expected += ['--update']
            with self.subTest(settings=data):
                self.assertEqual(app.build_export_arguments(data), expected)

    def test_status(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            progress, report = root / 'progress', root / 'report'
            report.write_text('header\n')
            for message, expected in [('Processed: 4, missing: 0, error: 0', 'COMPLETED'), ('Processed: 4, missing: 2, error: 0', 'COMPLETED WITH ERRORS'), ('no summary', 'FINISHED - CHECK REPORT')]:
                progress.write_text(message)
                status, summary = app.export_status(progress, report)
                self.assertEqual(status, expected)
            report.unlink()
            progress.write_text('Processed: 4, missing: 0, error: 0')
            self.assertEqual(app.export_status(progress, report)[0], 'FINISHED - CHECK REPORT')

    def test_resume(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            session = root / 'session.json'
            data = dict(organisation='By Album', versions='Originals Only', media='Photos and Videos', download_missing='Disabled', incremental_export='Disabled', status='RUNNING', started_at='start', last_run='last')
            write_session(session, data)
            with patch.object(app, 'show_dialog', return_value='Resume Export'):
                restored = app.select_settings(root, session)
            self.assertEqual(restored['incremental_export'], 'Enabled')
            self.assertEqual(restored['previous_run'], 'start')

    def test_simulated_export(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for code, expected in [(0, 'COMPLETED'), (1, 'FAILED'), (130, 'INTERRUPTED')]:
                with self.subTest(code=code):
                    destination = root / str(code)
                    destination.mkdir()
                    def simulate(target, arguments, report, log):
                        report.write_text('header\n')
                        log('Processed: 4, missing: 0, error: 0')
                        return code
                    with patch.object(app, 'select_folder', return_value=str(destination)), patch.object(app, 'select_options', side_effect=['By Album', 'Originals Only', 'Photos and Videos', []]), patch.object(app, 'show_dialog', return_value='Start Export'), patch.object(app, 'run_export', side_effect=simulate):
                        result = app.execute_export()
                    self.assertEqual(result, code)
                    session = read_session(destination / 'ExportLogs/ExportSession.json')
                    self.assertEqual(session['status'], expected)
