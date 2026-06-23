from abc import ABC, abstractmethod

class SourceMeterBase(ABC):
    @abstractmethod
    def connect(self)->None:
        return
    
    @abstractmethod
    def disconnect(self)->None:
        return
    
    @abstractmethod
    def set_voltage_source(self, compliance_current=1e-6):
        return
    @abstractmethod
    def set_current_source(self, compliance_voltage=10.0):
        return
    
    @abstractmethod
    def output_on(self):
        return
    
    @abstractmethod
    def output_off(self):
        return
    
    @abstractmethod
    def set_voltage(self, voltage):
        return
    
    @abstractmethod
    def get_voltage(self):
        return
    
    @abstractmethod
    def set_current(self, current):
        return
    
    @abstractmethod
    def get_current(self):
        return
        
    @abstractmethod
    def read(self):
        return
    