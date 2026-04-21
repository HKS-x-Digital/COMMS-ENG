from __future__ import annotations

try:
    from sense_emu import SenseHat
except ImportError:
    # Fallback for environments where the emulator isn't installed
    class _MockStick:
        def get_events(self):
            return []

    class SenseHat:
        def __init__(self):
            self.stick = _MockStick()

        def clear(self, *args, **kwargs):
            pass

        def set_pixel(self, *args, **kwargs):
            pass

        def show_message(self, message, **kwargs):
            print(f'[LED] {message}')