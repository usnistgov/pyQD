import numpy as np
from skimage import io
from pathlib import Path

from .coordinates import ImageOrientation
from ..hardware.light_sources import Laser, LED
from ..hardware.cameras import CameraBase
from ..hardware.filters import FilterDevice

from typing import Dict

# default exposure times
DEF_EXPOSURES = {
    'vis': {f'{name}': 50 for name in [760,770,780,790]},
    'pl': {f'{name}': 50 for name in [760,770,780,790]},
    'super': {f'{name}': 50 for name in [760,770,780,790]}
}

class ImagingController:
    """ Coordinates illumination and camera control. """
    def __init__(
        self,
        camera: CameraBase = None,
        pl_led: LED = None,
        vis_led: LED = None,
        laser: Laser = None,
        filter_device: FilterDevice | None = None,
        imaging_exposures: Dict = None,
        image_orientation: ImageOrientation = None,
        preview_scale: float = 0.1
    ):
        self.cam = camera
        self.pl_led = pl_led
        self.vis_led = vis_led
        self.laser = laser
        self.filter = filter_device
        self.orientation = image_orientation or ImageOrientation()
        self.exposures = imaging_exposures or DEF_EXPOSURES
        self.preview_scale = preview_scale 

        # default to known, "dark" state when initialized
        self.pl_led.off()
        self.vis_led.off()
        self.laser.off()
        self._light_state = {
            'pl': False,
            'vis': False,
        }
        if self._light_state['pl']:
            self.lighting_pl()
        if self._light_state['vis']:
            self.lighting_vis()
        
    def _set_light(self, pl=None, vis=None):
        """ Sets illumination, checks current state to avoid unnecessary hardware communication. """
        targets = {'pl': pl, 'vis': vis}
        if all(
            val is None or self._light_state[key] == val
            for key, val in targets.items()
        ):
            return
        for key, val in targets.items():
            if val is None:
                continue
            current = self._light_state[key]
            if val and not current:
                getattr(self, f'{key}_led').on()
            elif not val and current:
                getattr(self, f'{key}_led').off()
            self._light_state[key] = val

    def set_bandpass(self, name:str):
        """ Changes bandpass filter (if applicable). """
        if self.filter is None:
            return
            # raise RuntimeError("No filter device configured")
        self.filter.set(name)

    # lighting presets
    def lighting_off(self):
        """ Turns both LEDs off, laser state is unchanged. """
        self._set_light(pl=False, vis=False)

    def lighting_pl(self):
        """ Turns pl_led on, vis_led off. """
        self._set_light(pl=True, vis=False)

    def lighting_vis(self):
        """ Turns vis_led on, pl_led off. """
        self._set_light(pl=False, vis=True)

    def lighting_super(self):
        """ Turns both LEDs on. """
        self._set_light(pl=True, vis=True)

    def snap_pl(self, exposure_time:float=None, raw:bool=True, preview:bool=False)->np.ndarray:
        """
        Snaps PL image. Uses configured exposure time unless specified
        Args:
            exposure_time: ms
            raw: True yields raw orientation, False applies configured transform
            preview: True full exposure time, False scales exposure by `preview_scale`
        Returns:
            PL image (2D np.ndarray)
        """
        self.lighting_pl()
        bpf = self.filter.current
        ms = exposure_time or self.exposures['pl'][bpf]
        if preview:
            ms = ms*self.preview_scale
        self.cam.set_exposure_time(ms)
        image = self.cam.snap()
        if not raw:
            image = self.orientation.apply(image)
        return image
    
    def snap_vis(self, exposure_time:float=None, raw:bool=True, preview:bool=False)->np.ndarray:
        """
        Snaps visible image. Uses configured exposure time unless specified
        Args:
            exposure_time: ms
            raw: True yields raw orientation, False applies configured transform
            preview: True full exposure time, False scales exposure by `preview_scale`
        Returns:
            visible image (2D np.ndarray)
        """
        self.lighting_vis()
        #TODO: fix this
        bpf = self.filter.current
        ms = exposure_time or self.exposures['vis'][bpf]
        if preview:
            ms = ms*self.preview_scale
        self.cam.set_exposure_time(ms)
        image = self.cam.snap()
        if not raw:
            image = self.orientation.apply(image)
        return image
    
    def snap_laser(self, exposure_time:float=None, raw:bool=True, preview:bool=False, voltage:float=None, power:float=None)->np.ndarray:
        """
        Snaps PL image with laser only, turns laser off afterward. Uses configured exposure time unless specified
        Args:
            exposure_time: ms
            raw: True yields raw orientation, False applies configured transform
            preview: True full exposure time, False scales exposure by `preview_scale`
            voltae: VOA voltage
            power: target laser power in uW (this is used over voltage if given)
        Returns:
            laser only PL image (2D np.ndarray)
        """
        self.lighting_off()
        # set based on power if provided
        if power is not None:
            self.laser.power = power
        else:
            self.laser.voltage = voltage
        import time
        time.sleep(0.1)
        bpf = self.filter.current
        ms = exposure_time or self.exposures['pl'][bpf]
        if preview:
            ms = ms*self.preview_scale
        self.cam.set_exposure_time(ms)
        image = self.cam.snap()
        if not raw:
            image = self.orientation.apply(image)
        self.laser.off()
        return image

    def snap_super(self, exposure_time:float=None, raw:bool=True, preview:bool=False) -> np.ndarray:
        """
        Snaps PL + visible image. Uses configured exposure time unless specified
        Args:
            exposure_time: ms
            raw: True yields raw orientation, False applies configured transform
            preview: True full exposure time, False scales exposure by `preview_scale`
            power: target laser power in uW
        Returns:
            PL+visucial image (2D np.ndarray)
        """
        self.lighting_super()
        bpf = self.filter.current
        ms = exposure_time or self.exposures['vis'][bpf]    # use vis exposure to avoid saturation?
        if preview:
            ms = ms*self.preview_scale
        self.cam.set_exposure_time(ms)
        image = self.cam.snap()
        if not raw:
            image = self.orientation.apply(image)
        return image
    
    def save_image(self, image:np.ndarray, save_dir:Path|str, filename:str):
        """ Saves image using skimage.io.imsave(). """
        save_path = Path(save_dir)
        save_path.mkdir(parents=True, exist_ok=True)
        io.imsave(save_path/filename, image, check_contrast=False)



        