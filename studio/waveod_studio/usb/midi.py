"""Shared MIDI port selection and errors for platform transports."""


class PortError(RuntimeError):
    """The MIDI port itself failed (opening, sending): the pedal may be gone."""


PORT_HINTS = ('matribox', 'qme', 'sonicake')


def pick(names, want):
    if want is not None:
        if str(want).isdigit():
            return int(want)
        hits = [i for i, name in enumerate(names) if str(want).lower() in name.lower()]
    else:
        hits = [i for i, name in enumerate(names) if any(hint in name.lower() for hint in PORT_HINTS)]
    if len(hits) != 1:
        raise RuntimeError('MIDI port not found (%s); available: %s' % (want or '/'.join(PORT_HINTS), names))
    return hits[0]
