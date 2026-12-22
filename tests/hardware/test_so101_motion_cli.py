"""One-shot motion entry point with every external boundary replaced."""

from contextlib import contextmanager, redirect_stderr, redirect_stdout
from io import StringIO
import json
from pathlib import Path
import tempfile
from unittest import TestCase
from unittest.mock import patch

from adapters.hardware import so101, so101_motion as motion, so101_control as control
from interfaces.commands.so101 import Request
from sim.so101.serial_bus import Bus


class Terminal(StringIO):
    def isatty(self):
        return True


class MotionCliTests(TestCase):
    def setUp(self):
        self.arm = so101.reference()
        self.saved = Path(self.enterContext(tempfile.TemporaryDirectory())) / 'observations'
        self.enterContext(patch.object(so101, 'OBSERVATIONS', self.saved))
        self.enterContext(patch.object(motion.so101_read, 'usb_ports', side_effect=AssertionError('real port listing')))
        self.open = self.enterContext(patch.object(motion.so101_read, 'open_port', side_effect=AssertionError('real port open')))
        self.publish = self.enterContext(patch.object(motion.so101_training, 'finish', side_effect=AssertionError('real publication')))
        self.enterContext(patch.object(motion.so101_publish, 'destination', return_value='local-test'))
        self.enterContext(patch.object(motion.so101_publish, 'git', return_value='a' * 40))
        self.enterContext(patch.object(motion.so101_publish, 'publish', side_effect=AssertionError('real Git publication')))

    def test_default_and_request_are_simulated_without_publication(self):
        for args in ([], ['demo', '--request', json.dumps({'op': 'request_step', 'joint': 'gripper', 'delta_deg': 1})]):
            with self.subTest(args=args), redirect_stdout(StringIO()) as output:
                self.assertEqual(motion.main(args), 0)
            record = json.loads(output.getvalue())
            self.assertTrue(record['simulation'])
            self.assertEqual(record['outcome'], 'complete')
            self.assertEqual(record['release'], 'verified-off')
            self.assertNotIn('trace', record)
        self.open.assert_not_called()
        self.publish.assert_not_called()

    def test_malformed_request_or_missing_live_flags_cannot_open_port(self):
        for args in (['demo', '--request', '{'],
                     ['demo', '--request', '{"op":"request_step","joint":"elbow_flex","delta_deg":1}'],
                     ['live', '--port', '/dev/cu.fake', '--request', '{}']):
            with self.subTest(args=args), redirect_stdout(StringIO()), redirect_stderr(StringIO()):
                with self.assertRaises((ValueError, json.JSONDecodeError, SystemExit)):
                    motion.main(args)
        self.open.assert_not_called()
        self.publish.assert_not_called()

    def test_nonce_acceptance_and_rejection(self):
        request = Request('gripper', 'stop-test', 1)
        record = control.capture(self.arm, request, simulation=False)
        record.update(start_counts=2047, target_counts=2058)
        self.enterContext(patch.object(motion.secrets, 'token_hex', return_value='a1b2'))
        self.enterContext(patch.object(motion.select, 'select', return_value=([object()], [], [])))
        for answer, expected in [('A1B2\n', True), ('WRONG\n', False)]:
            with self.subTest(answer=answer), patch.object(motion.sys, 'stdin', Terminal(answer)), redirect_stderr(StringIO()):
                self.assertIs(motion._approve(record, lambda: False, None), expected)
        with redirect_stderr(StringIO()):
            self.assertFalse(motion._approve(record, lambda: True, None))

    def fake_live(self, *, approve=True, fail_open=False, pending=False):
        bus = Bus(self.arm)
        closed = []

        @contextmanager
        def fake_open(port, baud):
            self.assertEqual((port, baud), ('/dev/cu.fake', 1_000_000))
            if fail_open:
                raise OSError('synthetic open failure')
            try:
                yield bus
            finally:
                closed.append(True)

        self.open.side_effect = fake_open
        self.enterContext(patch.object(motion.sys, 'stdin', Terminal('')))
        self.enterContext(patch.object(motion, '_approve', return_value=approve))
        original = control.Session

        def session(stream, arm, request, record, **kwargs):
            return original(stream, arm, request, record, now=bus.now, sleep=bus.sleep,
                            cancelled=kwargs['cancelled'])

        self.enterContext(patch.object(motion.control, 'Session', side_effect=session))
        self.publish.side_effect = None

        def finish(folder, arm):
            self.assertTrue(closed or fail_open, 'publisher ran before port close')
            capture = so101.load(folder / 'capture.json')
            self.assertFalse(capture['simulation'])
            self.assertEqual(capture['kind'], 'physical-motion')
            return {'state': 'pending' if pending else 'published', 'session': 'local-test'}

        self.publish.side_effect = finish
        return closed

    def test_live_stop_test_closes_port_then_records_success(self):
        closed = self.fake_live()
        with redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            result = motion._live(self.arm, Request('gripper', 'stop-test', 1), '/dev/cu.fake')
        self.assertEqual(result['outcome'], 'complete')
        self.assertEqual(result['release'], 'verified-off')
        self.assertTrue(closed)
        self.publish.assert_called_once()
        self.assertEqual(len(list(self.saved.glob('motion-*/capture.json'))), 1)

    def test_rejected_consent_and_failed_open_are_recorded(self):
        for fail_open in (False, True):
            with self.subTest(fail_open=fail_open):
                self.publish.reset_mock()
                self.fake_live(approve=False, fail_open=fail_open)
                with redirect_stdout(StringIO()), redirect_stderr(StringIO()):
                    result = motion._live(self.arm, Request('gripper', 'stop-test', 1), '/dev/cu.fake')
                self.assertNotEqual(result['outcome'], 'complete')
                self.publish.assert_called_once()

    def test_pending_exit_and_prior_stop_gate(self):
        self.fake_live(pending=True)
        with patch.object(motion, '_stop_evidence', return_value='session-id'), redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            code = motion.main(['live', '--port', '/dev/cu.fake', '--supported', '--approve-read',
                                '--request', json.dumps({'op': 'request_step', 'joint': 'gripper', 'delta_deg': 1})])
        self.assertEqual(code, 3)
        with self.assertRaisesRegex(ValueError, 'restrained stop test'):
            motion._stop_evidence(self.arm, 'wrist_roll')

    def test_stop_gate_accepts_latest_verified_record_and_rejects_later_failure(self):
        from datetime import datetime, timezone
        folder = self.saved / 'motion-one'
        folder.mkdir(parents=True)
        complete = control.capture(self.arm, Request('gripper', 'stop-test', 1), simulation=False)
        complete.update(outcome='complete', reason='stop-tested', release='verified-off',
                        displacement_counts=4, peak_speed_raw=32, trace=[{'private': 'x'}])
        motion.so101_training._save(folder / 'capture.json', complete)
        with patch.object(motion.so101_training, '_record',
                          return_value=({'capture_sha256': 'a' * 40},
                                        datetime(2026, 12, 22, tzinfo=timezone.utc),
                                        {'kind': 'motion'})):
            self.assertEqual(motion._stop_evidence(self.arm, 'gripper'), 'a' * 20)
        failure = self.saved / 'motion-two'
        failure.mkdir()
        failed = dict(complete, outcome='failed', reason='tracking')
        motion.so101_training._save(failure / 'capture.json', failed)
        def records(path, _):
            stamp = datetime(2026, 12, 23 if path == failure else 22, tzinfo=timezone.utc)
            return {'capture_sha256': 'b' * 40}, stamp, {'kind': 'motion'}
        with patch.object(motion.so101_training, '_record', side_effect=records):
            with self.assertRaisesRegex(ValueError, 'restrained stop test'):
                motion._stop_evidence(self.arm, 'gripper')

    def test_operator_stop_during_motion_is_recorded_after_release(self):
        original = control.Session
        self.fake_live()
        # A synthetic stop is raised after the first position packet.
        def cancelling_session(stream, arm, request, record, **kwargs):
            def stopped():
                return any(packet[4] == 3 and packet[5] == 42 for packet in stream.packets)
            return original(stream, arm, request, record, now=stream.now, sleep=stream.sleep,
                            cancelled=stopped)
        motion.control.Session.side_effect = cancelling_session
        with redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            result = motion._live(self.arm, Request('gripper', 'stop-test', 1), '/dev/cu.fake')
        self.assertEqual(result['outcome'], 'stopped', result['issues'])
        self.assertEqual(result['reason'], 'cancelled')
        self.assertEqual(result['release'], 'verified-off')
        self.publish.assert_called_once()
