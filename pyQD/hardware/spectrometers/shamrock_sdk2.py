import os
import time
from pathlib import Path
from .base import SpectrometerBase


# ignore package deprecation warning for "setuptool"
import warnings
warnings.filterwarnings("ignore", category=UserWarning, message='pkg_resources is deprecated')
import pylablib as pll

class ShamrockSpectrometer(SpectrometerBase):
    """
    Backend for Andor spectrometer + Andor SDK2 camera (iDus)
    """

    _instance = None   # class-level cache
    def __new__(cls, *args, **kwargs):
        # If an instance already exists, return it
        if cls._instance is not None:
            return cls._instance
        # Otherwise create and cache a new one
        instance = super().__new__(cls)
        cls._instance = instance
        return instance

    def __init__(
        self,
        shamrock_sdk_path: str | None = None,
        sdk2_path: str | None = None,
        temperature: float = -70,
        fan_mode: str = 'full',
        read_mode: int = 0,
        camera_index: int = 0,
        connect = False
    ):
        if getattr(self, "_initialized", False):
            return
        self._initialized = True
        super().__init__()


        self.default_grating = 3
        self.cam = None
        self.spec = None
        self.temperature = temperature
        self.fan_mode = fan_mode
        self.read_mode = read_mode
        self.camera_index = camera_index
        self._wavelength_axis = None
        self._center_wavelength = None
        self._integration_time = None
        self._connected = False
        self._timeout = 5   #5s default?

        # Shamrock SDK path
        if shamrock_sdk_path is None:
            shamrock_sdk_path = os.environ.get("ANDOR_SHAMROCK_SDK")
        if shamrock_sdk_path is None:
            possible_paths = [
                r"C:\Program Files\Andor SDK\Shamrock64",
                r"C:\Program Files (x86)\Andor SDK\Shamrock64"
            ]
            shamrock_sdk_path = next((p for p in possible_paths if Path(p).exists()), None)
        if shamrock_sdk_path is None:
            raise RuntimeError("Could not find Andor Shamrock SDK. Please specify 'shamrock_sdk_path'.")
        pll.par["devices/dlls/andor_shamrock"] = shamrock_sdk_path

        # SDK2 path
        if sdk2_path is None:
            sdk2_path = os.environ.get("ANDOR_SDK2")
        if sdk2_path is None:
            possible_paths = [
                r"C:\Program Files\Andor SDK",
                r"C:\Program Files (x86)\Andor SDK"
            ]
            sdk2_path = next((p for p in possible_paths if Path(p).exists()), None)
        if sdk2_path is None:
            raise RuntimeError("Could not find Andor SDK2. Please specify 'sdk2_path'.")
        pll.par["devices/dlls/andor_sdk2"] = sdk2_path

        if connect:
            self.connect()

    def connect(self):
        if self._connected:
            return
        # connect to detector
        from pylablib.devices import Andor
        self.cam = Andor.AndorSDK2Camera(
                idx=self.camera_index,
                temperature=self.temperature,
                fan_mode=self.fan_mode
            )
        self.cam.set_read_mode(self.read_mode)   # full vertical binning
        self.cam.set_temperature(self.temperature)  # manually set this
        # connect to spectrometer
        self.spec = Andor.ShamrockSpectrograph()
        self.spec.setup_pixels_from_camera(self.cam)
        self.spec.set_grating(self.default_grating)
        self._connected = True

    def set_grating(self, idx: int):
        self.spec.set_grating(idx)

    def get_all_gratings(self):
        n_g = self.spec.get_gratings_number()
        gratings = [self.spec.get_grating_info(i+1) for i in range(n_g)]
        return gratings

    def get_current_grating(self):
        return self.spec.get_grating_info()

    def set_center_wavelength(self, wavelength_nm: float):
        if self._center_wavelength==wavelength_nm:
            return
        # ensure attrs are updated if we have to move grating
        self.spec.set_wavelength(wavelength_nm*1e-9)
        self._center_wavelength = wavelength_nm
        self._wavelength_axis = self.spec.get_calibration()*1e9

    def get_center_wavelength(self):
        if self._center_wavelength is not None:
            return self._center_wavelength
        return self.spec.get_wavelength()*1e9

    def set_integration_time(self, time_ms: float):
        time_s = time_ms*1e-3
        self._timeout = time_s+5.0
        if self._integration_time==time_ms:
            return
        self.cam.set_exposure(time_s)
        self._integration_time = time_ms

    def get_integration_time(self):
        if self._integration_time is not None:
            return self._integration_time
        time_ms = self.cam.get_exposure()*1e3
        return time_ms
    
    def acquire(self, max_retries=3):
        from pylablib.devices.Andor.AndorSDK2 import AndorTimeoutError
        for attempt in range(max_retries+1):
            try:
                frame = self.cam.snap(timeout=self._timeout)
                return frame.squeeze()
            except AndorTimeoutError:
                if attempt == max_retries:
                    raise
                time.sleep(0.5)
        return frame.squeeze()
    
    def get_wavelength_axis(self):
        if self._wavelength_axis is not None:
            return self._wavelength_axis
        return self.spec.get_calibration()*1e9
        # return self._wavelength_axis

    def disconnect(self):
        if self.spec is not None:
            self.spec.close()
            self.spec = None
        if self.cam is not None:
            self.cam.close()
            self.cam = None
        self._connected = False
        # allow a fresh instance next time
        type(self)._instance = None
        self._initialized = False