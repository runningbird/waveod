"""SysEx MIDI over ALSA on Linux, using python-rtmidi."""
import time

from waveod_studio.usb.midi import PortError, pick

DATA_SEND_DELAY = 0.01


def _rtmidi():
    try:
        import rtmidi
    except (ImportError, OSError) as exc:
        raise RuntimeError('Linux MIDI could not load python-rtmidi: %s. Install it and rebuild the AppImage '
                           '(python -m pip install -e "studio[linux,web]").' % exc) from exc
    return rtmidi


def list_ports():
    """(input names, output names): the ALSA MIDI ports by their RtMidi names"""
    rtmidi = _rtmidi()
    midi_in = midi_out = None
    try:
        midi_in = rtmidi.MidiIn()
        midi_out = rtmidi.MidiOut()
        return midi_in.get_ports(), midi_out.get_ports()
    finally:
        try:
            if midi_out is not None:
                midi_out.delete()
        finally:
            if midi_in is not None:
                midi_in.delete()


class Port:
    """SysEx in/out on the pedal's ALSA MIDI ports"""

    def __init__(self, want=None):
        rtmidi = _rtmidi()
        ins, outs = list_ports()
        self.in_id, self.out_id = pick(ins, want), pick(outs, want)
        self.name = outs[self.out_id]
        self.input = self.output = None
        self.input_open = self.output_open = False
        self.partial = bytearray()
        try:
            self.input = rtmidi.MidiIn()
            self.output = rtmidi.MidiOut()
            self.input.ignore_types(sysex=False, timing=True, active_sense=True)
            self.output.open_port(self.out_id)
            self.output_open = True
            self.input.open_port(self.in_id)
            self.input_open = True
        except Exception as exc:
            try:
                self.close()
            except Exception as cleanup_exc:
                raise PortError('could not open ALSA MIDI port: %s; cleanup failed: %s' %
                                (exc, cleanup_exc)) from exc
            raise PortError('could not open ALSA MIDI port: %s' % exc) from exc

    def send(self, sysex):
        try:
            message = bytes(sysex)
            self.output.send_message(list(message))
            if len(message) > 32:
                time.sleep(DATA_SEND_DELAY)
        except Exception as exc:
            raise PortError('ALSA MIDI send failed: %s' % exc) from exc

    def receive(self):
        """Complete SysEx messages received so far"""
        try:
            while True:
                message = self.input.get_message()
                if message is None:
                    break
                self.partial.extend(message[0])
        except Exception as exc:
            raise PortError('ALSA MIDI receive failed: %s' % exc) from exc
        out = []
        while 0xF7 in self.partial:
            end = self.partial.index(0xF7)
            start = self.partial.rfind(0xF0, 0, end)
            if start >= 0:
                out.append(bytes(self.partial[start:end + 1]))
            del self.partial[:end + 1]
        return out

    def close(self):
        error = None
        for attr, opened_attr in (('input', 'input_open'), ('output', 'output_open')):
            device = getattr(self, attr)
            if device is None:
                continue
            try:
                if getattr(self, opened_attr):
                    device.close_port()
            except Exception as exc:
                error = error or exc
            try:
                device.delete()
            except Exception as exc:
                error = error or exc
            setattr(self, attr, None)
            setattr(self, opened_attr, False)
        if error is not None:
            raise PortError('could not close ALSA MIDI port: %s' % error) from error

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()
