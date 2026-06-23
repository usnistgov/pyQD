from abc import ABC, abstractmethod

class PowerMeterBase(ABC):

    @abstractmethod
    def connect(self):
        pass

    @abstractmethod
    def disconnect(self):
        pass

    @abstractmethod
    def measure_power(self, n: int = 5) -> float:
        """Measure optical power, optionally averaging multiple readings."""
        pass

    @abstractmethod
    def set_wavelength(self, wavelength_nm: float):
        pass

    @abstractmethod
    def get_wavelength(self) -> float:
        pass

    # @abstractmethod
    # def set_averaging_rate(self, value: int):
    #     pass
    # @abstractmethod
    # def get_averaging_rate(self) -> int:
    #     pass

    # @abstractmethod
    # def set_autorange(self, state: bool):
    #     """Enable or disable auto-ranging if supported."""
    #     pass

    # @abstractmethod
    # def get_autorange(self) -> bool:
    #     pass
