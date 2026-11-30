"""Linux ALSA MIDI transport behavior, without a pedal or ALSA device.

    python tests/test_alsa.py
"""
import os
import sys
import types
import unittest
from unittest.mock import patch

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..'))

from waveod_studio.usb import alsamidi, htmidi, qmeupdate  # noqa: E402


class FakeMidiIn:
    ports = ['Matribox II PRO MIDI 1']
    messages = []
    deleted = 0

    def __init__(self):
        self.opened = None

    def get_ports(self):
        return self.ports

    def ignore_types(self, **_):
        pass

    def open_port(self, port):
        self.opened = port

    def get_message(self):
        return self.messages.pop(0) if self.messages else None

    def close_port(self):
        self.opened = None

    def delete(self):
        type(self).deleted += 1


class FakeMidiOut:
    ports = ['Matribox II PRO MIDI 1']
    sent = []
    deleted = 0

    def get_ports(self):
        return self.ports

    def open_port(self, _):
        pass

    def send_message(self, message):
        self.sent.append(message)

    def close_port(self):
        pass

    def delete(self):
        type(self).deleted += 1


class AlsaMidiTests(unittest.TestCase):
    def setUp(self):
        self.previous = sys.modules.get('rtmidi')
        sys.modules['rtmidi'] = types.SimpleNamespace(MidiIn=FakeMidiIn, MidiOut=FakeMidiOut)
        FakeMidiIn.messages = []
        FakeMidiOut.sent = []
        FakeMidiIn.deleted = 0
        FakeMidiOut.deleted = 0

    def tearDown(self):
        if self.previous is None:
            del sys.modules['rtmidi']
        else:
            sys.modules['rtmidi'] = self.previous

    def test_lists_and_opens_pedal_ports(self):
        self.assertEqual(alsamidi.list_ports(), (FakeMidiIn.ports, FakeMidiOut.ports))
        self.assertEqual((FakeMidiIn.deleted, FakeMidiOut.deleted), (1, 1))
        with alsamidi.Port() as port:
            self.assertEqual(port.name, FakeMidiOut.ports[0])
        self.assertEqual((FakeMidiIn.deleted, FakeMidiOut.deleted), (3, 3))

    def test_releases_input_if_output_construction_fails(self):
        class FailingMidiOut(FakeMidiOut):
            constructions = 0
            fail_at = 1

            def __init__(self):
                type(self).constructions += 1
                if type(self).constructions == type(self).fail_at:
                    raise RuntimeError('output initialization failed')

        sys.modules['rtmidi'] = types.SimpleNamespace(MidiIn=FakeMidiIn, MidiOut=FailingMidiOut)
        with self.assertRaisesRegex(RuntimeError, 'output initialization failed'):
            alsamidi.list_ports()
        self.assertEqual(FakeMidiIn.deleted, 1)

        FakeMidiIn.deleted = 0
        FailingMidiOut.deleted = 0
        FailingMidiOut.constructions = 0
        FailingMidiOut.fail_at = 2
        with self.assertRaisesRegex(RuntimeError, 'output initialization failed'):
            alsamidi.Port()
        self.assertEqual((FakeMidiIn.deleted, FailingMidiOut.deleted), (2, 1))

    def test_sends_and_reassembles_sysex(self):
        packet = bytes((0xF0, 0x21, 0x25, 0xF7))
        FakeMidiIn.messages = [(list(packet[:2]), 0.0), (list(packet[2:]), 0.0)]
        with alsamidi.Port() as port:
            port.send(packet)
            self.assertEqual(port.receive(), [packet])
        self.assertEqual(FakeMidiOut.sent, [list(packet)])

    def test_paces_long_alsa_sysex_writes(self):
        long_packet = b'\xF0' + bytes(40) + b'\xF7'
        with alsamidi.Port() as port, patch.object(alsamidi.time, 'sleep') as sleep:
            port.send(b'\xF0\x7E\x48\x01\xF7')
            port.send(long_packet)
        sleep.assert_called_once_with(alsamidi.DATA_SEND_DELAY)

    def test_nak_retry_is_logged_and_delayed(self):
        sent, logs, delays = [], [], []
        image = types.SimpleNamespace(sections={loc: b'\0' for loc in qmeupdate.ORDER})
        updater = qmeupdate.Updater(image, sent.append, log=logs.append, sleep=delays.append)
        updater.state = qmeupdate.S_DATA
        updater.loc = qmeupdate.LOC_MCU
        updater.idx = 0
        updater.pkt = 1
        updater.count[qmeupdate.LOC_MCU] = 1

        updater.on_message(qmeupdate.MSG_NAK)

        self.assertEqual(delays, [qmeupdate.NAK_RETRY_DELAY])
        self.assertEqual(len(sent), 1)
        self.assertIn('pacote 0', logs[-2])
        self.assertIn('tentativa 1/', logs[-2])
        self.assertIn('após 50 ms', logs[-1])

    def test_missing_port_reports_available_names(self):
        FakeMidiIn.ports = ['Other input']
        try:
            with self.assertRaisesRegex(RuntimeError, 'Other input'):
                alsamidi.Port()
        finally:
            FakeMidiIn.ports = ['Matribox II PRO MIDI 1']

    def test_missing_rtmidi_explains_how_to_install(self):
        sys.modules['rtmidi'] = None
        with self.assertRaisesRegex(RuntimeError, 'could not load python-rtmidi.*studio\\[linux,web\\]'):
            alsamidi.list_ports()


if __name__ == '__main__':
    unittest.main()
