# see here: https://elliptec.readthedocs.io/en/latest/

import elliptec
import contextlib, io
from .base import IndexedPositionerBase

# default_filters = {'none': 1, '770nm':2, '780nm':3, '790nm':4}

class ELL9(IndexedPositionerBase):
    _instances = {}
    def __new__(cls, port='COM4', connect=False):
        # Return existing instance if it exists for this port
        if port in cls._instances:
            return cls._instances[port]
        inst = super().__new__(cls)
        cls._instances[port] = inst
        return inst
    
    def __init__(self, port='COM4', connect=True):
        if getattr(self, '_initialized', False):
            return
        self.port = port
        self._homed = False
        self._connected = False
        self._initialized = True
        if connect:
            self.connect()

    def connect(self):
        if not self._connected:
            with contextlib.redirect_stdout(io.StringIO()):
                self.ctrl = elliptec.Controller(self.port)
                self.slider = elliptec.Slider(self.ctrl)
            self._connected = True

    def disconnect(self):
        if self._connected:
            self.slider.close_connection()
            self.ctrl = None
            self.slider = None
            self._connected = False
            self._homed = False

    def home(self):
        with contextlib.redirect_stdout(io.StringIO()):
            self.slider.home()
        self._homed = True

    def set_slot(self, slot:int):
        if not self._homed:
            self.home()
        # if given the name, extract slot idx
        with contextlib.redirect_stdout(io.StringIO()):
            if self.get_position()==slot:
                return  # no-op
            self.slider.set_slot(slot)

    def get_position(self):
        # always query device in case changed manually
        with contextlib.redirect_stdout(io.StringIO()):
            return self.slider.get_slot()



