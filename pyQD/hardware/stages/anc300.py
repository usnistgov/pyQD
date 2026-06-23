import time
import pyvisa
import numpy as np
import re

#TODO: implement ANC300
class Axis():
    """Axis wrapper for the attocube ANC350 stage
    
    Attributes:
        axn (int): The axis number.
        rm (pyvisa.ResourceManager): The resource manager for VISA instruments.
        resource_name (str): The VISA resource name for the ANC300.

    Properties:
        mode (str): The mode of the axis.
        frequency (float): The frequency used in stepper mode.
        voltage (float): The voltage of the axis.
        offset (float): The offset voltage of the axis. # this is the primary function in our applications
        filter (float): The filter of the axis.
    
    """
    
    def __init__(self, ax_number, resource_manager, resource_name):
        self.axn = ax_number
        self.rm = resource_manager
        self.resource_name = resource_name
        self.query = lambda cmd: query(self.rm, self.resource_name, cmd)
        self.write = lambda cmd: write(self.rm, self.resource_name, cmd)
        self.read = lambda: read(self.rm, self.resource_name)
        self.disable_voltage = True

    @property
    def mode(self):
        """
        Set the mode of the axis.

        Args:
            mode (str): The mode to set the axis to.
        """
        cmd = f'getm {self.axn}'
        return self.query(cmd)

    @mode.setter
    def mode(self, mode:str):
        """
        Set the mode of the axis.

        Args:
            mode (str): The mode to set the axis to. Acceptable modes are 'gnd', 'inp', 'cap', 'stp', 'off', 'stp+', 'stp-'.
        """
        #check if mode is valid
        if mode not in ['gnd', 'inp', 'cap', 'stp', 'off', 'stp+', 'stp-']:
            print("Invalid mode.")
            return
        
        cmd = f'setm {self.axn} {mode}'
        return self.query(cmd)
    
    @property
    def frequency(self):
        """
        Set the frequency of the axis.

        Args:
            frequency (float): The frequency to set the axis to.
        """
        cmd = f'getf {self.axn}'
        result = self.query(cmd)
        return result
    
    @frequency.setter
    def frequency(self, frequency:float):
        """
        Set the frequency of the axis.

        Args:
            frequency (float): The frequency to set the axis to.
        """
        cmd = f'setf {self.axn} {frequency}'
        return self.query(cmd)
    
    @property
    def voltage(self):
        """
        Set the voltage of the axis.

        Args:
            voltage (float): The voltage to set the axis to.
        """
        cmd = f'getv {self.axn}'
        result = self.query(cmd)
        return result
    
    @voltage.setter
    def voltage(self, voltage:float):
        """
        Set the voltage of the axis.

        Args:
            voltage (float): The voltage to set the axis to.
        """
        if not self.disable_voltage:
            cmd = f'setv {self.axn} {voltage}'
            return self.query(cmd)
        else:
            print("Voltage is disabled. Enable voltage to set voltage.")
            return
    
    @property
    def offset(self):
        """
        Set the offset of the axis.
        0<voltage<150 is enforced

        Args:
            offset (float): The offset to set the axis to.
        """
        cmd = f'geta {self.axn}'
        result = self.query(cmd)
        return result
    
    @offset.setter
    def offset(self, offset:float):
        """
        Set the offset of the axis.
        0<voltage<150 is enforced

        Args:
            offset (float): The offset to set the axis to.
        """
        if offset < 0:
            self.offset = 0
            raise ValueError('Offset must be greater than 0. It has been set to 0.')

        elif offset > 150:
            self.offset = 150
            raise ValueError('Offset must be less than 150. It has been set to 150')

        # get the current offset and then linearyly increase to the new offset
        max_step_size = 1
        current_offset = self.offset
        dV = offset - current_offset
        
        cmd = f'seta {self.axn} {offset}'
        self.query(cmd)


    
    @property
    def filter(self):
        """
        Set the filter of the axis.

        Args:
            filter (float): The filter to set the axis to.
        """
        cmd = f'getfil {self.axn}'
        result = self.query(cmd)
        return result
    
    @filter.setter
    def filter(self, filter:float):
        """
        Set the filter of the axis.

        Args:
            filter (float): The filter to set the axis to.
        """
        cmd = f'setfil {self.axn} {filter}'
        return self.query(cmd)




class ANC300():
    """ANC wrapper for the attocube ANC300 stage

    Attributes:
        rm (pyvisa.ResourceManager): The resource manager for VISA instruments.
        resource_name (str): The VISA resource name for the ANC300.
    """
    
    def __init__(self, resource_name = "ASRL3::INSTR", axis_map = {'x': 1, 'y': 2, 'z': 3}):
        """
        Initialize the ANC300 interface.

        Args:
            resource_name (str): The VISA resource name for the ANC300.
        """
        # import variables
        self.rm = pyvisa.ResourceManager()
        self.resource_name = resource_name
        self.axis_map = axis_map

        # import communication functions
        self.query = lambda cmd: query(self.rm, self.resource_name, cmd)
        self.write = lambda cmd: write(self.rm, self.resource_name, cmd)
        self.read = lambda: read(self.rm, self.resource_name)
        self.echo(False)

        # initialize axes
        self.x = Axis(axis_map['x'], self.rm, self.resource_name)
        self.y = Axis(axis_map['y'], self.rm, self.resource_name)
        # self.z = Axis(axis_map['z'], self.rm, self.resource_name)
        self.axes = [self.x, self.y]#, self.z]
        self.initialize_axes()

    def initialize_axes(self, axes = None):
        """
        Initialize the axes.

        Args:
            axes (list): A list of axes to initialize.
        """
        if axes is None:
            axes = self.axes
        
        for ax in axes:
            ax.mode = 'off'
            ax.filter = 16
            ax.offset = 75
            ax.frequency = 25

    def echo(self, bool):
        """
        Enable or disable the echo function.

        Args:
            bool (bool): True to enable echo, False to disable.
        """
        if bool:
            result = self.query("echo on")
        else:
            result = self.query("echo off")

        return result


def query(resource_manager, resource_name, cmd):
    """
    Send a query command to the device and return the response.

    Args:
        cmd (str): The command string to query.

    Returns:
        str: The device's response to the query.
    """
    with resource_manager.open_resource(resource_name) as device:
        response = device.query(cmd)[:-2]
        response = interpret(response)
    return response


def write(resource_manager, resource_name, cmd):
    """
    Send a write command to the device.

    Args:
        cmd (str): The command string to write.
    """
    with resource_manager.open_resource(resource_name) as device:
        device.write(cmd)


def read(resource_manager, resource_name):
    """
    Read a response from the device.

    Returns:
        str: The device's response to the query.
    """
    with resource_manager.open_resource(resource_name) as device:
        response = device.read()
    return response

def interpret(response):
    """
    Interpret the response from the device.
    Converts message like "voltage = 10.000000 V" -> 10.0
    Converts message like "mode = gnd" -> "gnd"
    Converts message like "filter = 16" -> 16

    Args:
        response (str): The response string to interpret.

    Returns:
        interp: The interpreted response.
    """
    #check if there is a number in the response
    if any(char.isdigit() for char in response):
        #check if there is a decimal point in the response
        if '.' in response:
            interp = float(re.findall("\d+\.\d+", response)[0])
        else:
            interp = int(re.findall("\d+", response)[0])
    
    elif response == "OK":
        return response

    elif response == "ERROR":
        raise Exception("ANC300 returned an error.")
        return response
    else:
        interp = response.split('=')[1].strip()
    
    return interp