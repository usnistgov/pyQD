from abc import ABC, abstractmethod

class CameraBase(ABC):

    @abstractmethod
    def connect(self):
        pass

    @abstractmethod
    def disconnect(self):
        pass

    @abstractmethod
    def set_exposure_time(self, time_ms: float):
        pass

    @abstractmethod
    def get_exposure_time(self):
        pass

    @abstractmethod
    def snap(self,):
        pass
