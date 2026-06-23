from pymeasure.instruments.newport import ESP300 as ESP
from pymeasure.adapters import VISAAdapter
import time

from .base import RotationStageBase

class ESP300(RotationStageBase):
    """ 
    Interface for controlling and querying the ESP300 motion controller.

    Attributes:
        resource_name (str): The VISA resource name for the ESP300.
    """
    def __init__(self, resource_name="ASRL1::INSTR", baud_rate=19200):
        """
        Initialize the ESP300 interface.

        Args:
            resource_name (str): The VISA resource name for the ESP300. Default is "ASRL1::INSTR".
        """
        self.adapter = VISAAdapter(resource_name, baud_rate=baud_rate)
        self.esp = ESP(self.adapter)
        self.esp.clear_errors()
    
        # sets the axis named "phi" to motor position 1
        self.esp.phi.axis = "1"
        self.esp.phi.units = "degree"
        
    def get_angle(self):
        return self.esp.phi.position
    
    def set_angle(self, angle_deg):
        self.esp.phi.position = angle_deg
        time.sleep(0.1)
        # self.esp.phi.wait_for_stop()
        # self.esp.phi.write("WS%d" % (100)) # enables wait_stop + 100ms. 
        try:
            while not self.esp.phi.motion_done:
                time.sleep(0.1) # if the polarizer is still moving, wait
        except KeyboardInterrupt:
            print("Keyboard interrupt detected. Stopping polarizer rotation.")
    
    def zero(self):
        self.esp.phi.zero()
    
    def set_velocity(self, velocity):
        """
        Sets the velocity of the axis.

        :param velocity: The desired velocity value.
        """
        self.esp.phi.write("VA%f" % velocity)

    def rotate(self, delta_deg):
        return

    def home(self):
        self.set_angle(0)
    