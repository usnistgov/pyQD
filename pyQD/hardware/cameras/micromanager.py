import time
import numpy as np
from pycromanager import Core, Studio
from .base import CameraBase

# operating through MM, no camera-specific backend class is needed.
# instead, a generic MM camera class handles communication
class MicroManagerCamera(CameraBase):
    '''
    A wrapper class for pycromanager to handle camera acquisitions.
    Note: this isn't truly generic as property names may vary between specific camera models...
    '''
    def __init__(self, connect=False):
        '''Initialize the camera by setting up the Core of micromanager.'''
        self.name = None
        self.core = None
        self.studio = None
        self.live = None
        self._connected = False
        self._exposure_time = None
        self._shape = None
        if connect:
            self.connect()
    

    @property
    def properties(self):
        """
        Returns dict of property metadata for current MM camera        
        """
        self._check_connected()
        return self.get_camera_properties()

    def connect(self, init_snap=True):
        if self._connected:
            return
        self.core = Core()
        self.studio = Studio()
        self.live = self.studio.live()
        self.name = self.core.get_camera_device()
        self._connected = True
        # perform a quick initialization snap to get image height/width
        if init_snap:
            self.set_exposure_time(10)
            self.snap()

    def disconnect(self):
        """ we can't fully disconnect, just stop live and release references """
        if self.live is not None:
            try:
                self.live.set_live_mode_on(False)
            except Exception:
                pass
        self.live = None
        self.studio = None
        self.core = None
        self.name = None
        self.properties = None
        self._connected = False

    def _get_property_names(self):
        """
        Helper to convert property pyjavaz.bridge.mmcorej_StrVector to a list of property names    
        """
        v = self.core.get_device_property_names(self.name)
        return [v.get(i) for i in range(v.size())]

    def _check_connected(self):
        if not self._connected or self.core is None:
            raise RuntimeError("MM camera backend not connected.")

    def get_property(self, property_name):
        """
        Generic property getter for MM camera        
        """
        self._check_connected()
        return self.core.get_property(self.name, property_name)

    def set_property(self, property_name, value):
        """
        Generic property setter for MM camera
        """
        self._check_connected()
        self.core.set_property(self.name, property_name, value)

    def set_exposure_time(self, time_ms): 
        '''Set the exposure time of the camera.
        Args:
            time_ms (float): Exposure time in milliseconds.
        '''
        self._check_connected()
        # avoid querying the instrument each time?
        if time_ms == self._exposure_time:
            return        
        self.core.set_exposure(time_ms)
        self._exposure_time = time_ms
        # we don't need this!!
        # time.sleep(time_ms/1e3 + 0.25)
        # self._refresh_live()

    def get_exposure_time(self):
        '''Get the exposure time of the camera.
        Returns:
            float: Exposure time in milliseconds.
        '''
        self._check_connected()
        return self.core.get_exposure()#*1e-3

    def get_camera_properties(self):
        """ Returns all properties+values for camera """
        self._check_connected()
        return  {n:self.core.get_property(self.name, n) for n in self._get_property_names()}

    def stop_live(self):
        self.live.set_live_mode_on(False)

    def start_live(self):
        self.live.set_live_mode_on(True)

    def _refresh_live(self):
        self.stop_live()
        time.sleep(0.05)
        self.start_live()

    def snap(self):
        '''Capture a single image. No rescaling.
        Returns:
            numpy.ndarray: Captured image.
        '''
        self._check_connected()
        # ensure live is disabled for image acquisition
        if self.live.is_live_mode_on():
            self.stop_live()
        image = self.live.snap(True).get(0)
        if self._shape is None:
            self._shape = (image.get_height(), image.get_width())
        image = np.array(image.get_raw_pixels()).reshape(self._shape)
        return image
    
    # TODO: verify this actually works
    # def acquire_series(self, num_frames:int):
    #     from pycromanager import Acquisition
    #     self._check_connected()
    #     images = []
    #     with Acquisition(
    #         directory = None,
    #         name="time_series",
    #         show_display = False,
    #         image_process_fn = lambda img, md: images.append(img)
    #     ) as acq:
    #         acq.acquire(
    #             events = [
    #                 {'axes': {'time':i}, "exposure": self.get_exposure_time()}
    #                 for i in range(num_frames)
    #             ]
    #         )
    #     return images
    
    # @property
    # def temperature(self) -> float:
    #     return self.cam.get_temperature()
    
    # @temperature.setter
    # def temperature(self, value: float=-70):
    #     self.cam.set_temperature(value)
    
    # @contextmanager
    # def fast_acquisition(self):
    #     """
    #     Disables live mode, locks lighting and exposure changes for
    #     fast repeated acquisitions (autofocus, template matching)
    #     """
    #     self._sync_live_cache()
    #     restore_live = self._is_live
    #     if restore_live:
    #         self.stop_live()
    #         time.sleep(0.02)
    #     try:
    #         yield
    #     finally:
    #         if restore_live:
    #             self.start_live()
