"""
Abstract base class for a spectrometer.
Essentially a blueprint for any specific hardware backends
(e.g., they must all contain the following methods)
"""

import numpy as np
from typing import List, Dict
from abc import ABC, abstractmethod

#TODO:: add docstrings

class SpectrometerBase(ABC):

    @abstractmethod
    def connect(self)->None:
        pass
    @abstractmethod
    def disconnect(self)->None:
        pass

    @abstractmethod
    def set_center_wavelength(self, wavelength_nm: float)->None:
        pass
    @abstractmethod
    def get_center_wavelength(self)->float:
        pass

    @abstractmethod
    def set_integration_time(self, time_ms: float)->None:
        pass
    @abstractmethod
    def get_integration_time(self)->float:
        pass

    @abstractmethod
    def set_grating(self, idx)->None:
        pass
    @abstractmethod
    def get_current_grating(self)->Dict:
        pass
    @abstractmethod
    def get_all_gratings(self)->List[Dict[str, float]]:
        pass

    @abstractmethod
    def acquire(self)->np.ndarray:
        pass

    @abstractmethod
    def get_wavelength_axis()->np.ndarray:
        pass


