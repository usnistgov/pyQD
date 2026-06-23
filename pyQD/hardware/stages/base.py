from abc import ABC, abstractmethod

class StickSlipStageBase(ABC):
    """
    Base class for stick-slip nanopositioners (e.g., Attocube's ANPx101, or Montana Instrument's Rook)
    """
    @abstractmethod
    def connect(self) -> None:
        pass

    @abstractmethod
    def disconnect(self) -> None:
        pass

    @abstractmethod
    def enable(self) -> None:
        pass

    @abstractmethod
    def disable(self) -> None:
        pass

    @abstractmethod
    def set_amplitude(self, axis: str, value: int) -> None:
        pass

    @abstractmethod
    def set_frequency(self, axis: str, value_hz: int) -> None:
        pass

    @abstractmethod
    def step(self, axis: str, n: int) -> None:
        pass

    @abstractmethod
    def set_speed_by_pixel_displacement(self, dist_px):
        pass

class EncodedStageMixin(ABC):
    """ Mix-in for stages with position encoders. """
    @abstractmethod
    def get_position(self, axis:str) -> float:
        pass

    @abstractmethod
    def set_position(self, axis:str, value_um):
        pass


class IndexedPositionerBase(ABC):
    """ for things like filter sliders/wheels """

    @abstractmethod
    def set_slot(self, idx):
        pass

    @abstractmethod
    def get_position(self):
        pass

    @abstractmethod
    def home(self):
        pass


class RotationStageBase(ABC):

    @abstractmethod
    def home(self):
        pass

    @abstractmethod
    def set_angle(self, angle_deg: float):
        pass

    @abstractmethod
    def rotate(self, delta_deg: float):
        pass

    @abstractmethod
    def get_angle(self):
        pass



