# see here: https://elliptec.readthedocs.io/en/latest/

import elliptec
import contextlib, io
import time
from .base import RotationStageBase

class ELL14(RotationStageBase):
    """
    Elliptec ELL14 rotation mount (for e.g. HWP control).
    """
    _instances = {}

    def __new__(cls, port='COM5', connect=False):
        # singleton per port
        if port in cls._instances:
            return cls._instances[port]

        inst = super(ELL14, cls).__new__(cls)
        cls._instances[port] = inst
        return inst

    def __init__(self, port='COM5', connect=False):

        if getattr(self, "_initialized", False):
            return

        self.port = port
        self._homed = False
        self._connected = False
        self._initialized = True

        if connect:
            self.connect()

    # ----------------------------
    # connection
    # ----------------------------

    def connect(self):
        if not self._connected:
            with contextlib.redirect_stdout(io.StringIO()):
                self.ctrl = elliptec.Controller(self.port)
                self.rotator = elliptec.Rotator(self.ctrl)

            self._connected = True

    def disconnect(self):
        if self._connected:
            self.rotator.close_connection()
            self.ctrl = None
            self.rotator = None

            self._connected = False
            self._homed = False


    def home(self):
        with contextlib.redirect_stdout(io.StringIO()):
            self.rotator.home()

        self._homed = True

    def set_angle(self, angle_deg: float):
        """
        Rotate to absolute angle in degrees.
        """

        if not self._homed:
            self.home()

        with contextlib.redirect_stdout(io.StringIO()):
            self.rotator.set_angle(angle_deg)

    def rotate(self, delta_deg: float):
        """
        Relative rotation.
        """

        if not self._homed:
            self.home()

        with contextlib.redirect_stdout(io.StringIO()):
            self.rotator.shift_angle(delta_deg)


    def get_angle(self, retries=5, delay_s=0.05):
        """
        Query device for current angle.
        """
        import time
        with contextlib.redirect_stdout(io.StringIO()):
            # had to add a retry loop, sometimes the readout would not occur
            for _ in range(retries):
                print('retry')
                angle = self.rotator.get_angle()
                if angle is not None:
                    return angle
                time.sleep(delay_s)
                # return self.rotator.get_angle()