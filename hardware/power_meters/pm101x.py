import time
import pyvisa
import numpy as np
from .base import PowerMeterBase
# https://seltokphotonics.com/upload/iblock/335/335304ced8d98dfcc57ee450bb04af4a.pdf
# https://seltokphotonics.com/upload/iblock/fcc/fcc3769cad7a275b7f3bd9d9213b693e.pdf

class PM101x(PowerMeterBase):
    """
    Interface for controlling and querying the PM101x power meter.
    Attributes:
        rm (pyvisa.ResourceManager): The resource manager for VISA instruments.
        resource_name (str): The VISA resource name for the PM100D.
    """
    _instances = {}
    def __new__(cls, *args, resource_name="USB0::0x1313::0x8076::M01072951::INSTR", **kwargs):
        if resource_name in cls._instances:
            inst = cls._instances[resource_name]
            if not inst._connected and kwargs.get('connect', False):
                inst.connect()
            return inst
        inst = super().__new__(cls)
        cls._instances[resource_name] = inst
        return inst
    
    def __init__(
            self,
            connect=False,
            resource_name="USB0::0x1313::0x8076::M01072951::INSTR",
            timeout = 5
        ):
        self._connected = False   # always define first
        self.device = None
        self.resource_name = resource_name
        self.timeout = timeout
        try:
            self.rm = pyvisa.ResourceManager()
        except Exception as e:
            raise RuntimeError(f"Failed to initialize VISA ResourceManager: {e}")
        if connect:
            # self._check_connection()
            self.connect()
        self._initialized = True

    def _check_connection(self):
        if self.device is not None:
            self._connected = True
        if not self._connected:
            raise ConnectionError('PM101x backend is not connected')

    def connect(self):
        if self._connected:
            print(f"PM101x at {self.resource_name} already connected.")
            return
        self.device = self.rm.open_resource(self.resource_name)
        self._connected = True
        self.device.timeout = self.timeout*1e3
        # keep this off to preserve consistent units
        self.set_autorange('OFF')

    def disconnect(self):
        if self._connected and self.device is not None:
            try:
                self.device.close()
            finally:
                self.device = None
                self._connected = False

    def query(self, cmd):
        """
        Send a query command to the device and return the response.
        Args:
            cmd (str): The command string to query.

        Returns:
            str: The device's response to the query.
        """
        self._check_connection()
        return self.device.query(cmd)

    def write(self, cmd):
        """
        Send a command to the device.

        Args:
            cmd (str): The command string to write.
        """
        self._check_connection()
        self.device.write(cmd)

    def measure_power(self, n=5, delay_s=0.01):
        """
        Returns average of n consectuve power measurements.
        Args:
            delay_s (float): pre-measurement delay (e.g., to allow settle time after changing laser or LED power)
        Returns:
            float: The measured power value.
        """
        power = []
        time.sleep(delay_s)
        for i in range(n):
            try:
                power.append(float(self.query("MEASURE:SCALAR:POWER?")))
            except:
                pass
        return np.mean(power)

    def set_autorange(self, state):
        """
        Set the autoranging function.

        Args:
            state (str): The state of the autoranging function. Valid states are ['ON', 'OFF', '1', '0'].

        Raises:
            ValueError: If an invalid state is provided.
        """
        valid_states = ['ON', 'OFF', '1', '0']
        if state not in valid_states:
            raise ValueError(f"Invalid autorange state: {state}. Valid states are {valid_states}")
        self.write(f"POWER:DC:RANGE:AUTO {state}")

    def get_autorange(self):
        """
        Query the autoranging function state.

        Returns:
            str: The state of the autoranging function.
        """
        try:
            resp = self.query("POWER:DC:RANGE:AUTO?")
            resp = resp.strip().upper()
            if resp not in ["ON", "OFF", "1", "0"]:
                raise RuntimeError(f'Unexpected autorange response: {resp}')
            return resp
        except pyvisa.VisaIOError:
            print("Warning: could not read autorange")
            return None

    def set_wavelength(self, wavelength_nm):
        """
        Set the operation wavelength.

        Args:
            wavelength_nm (float): The wavelength in nanometers.
        """
        self.write(f"SENSE:CORRECTION:WAVELENGTH {wavelength_nm}")

    def get_wavelength(self):
        """
        Query the operation wavelength.

        Returns:
            float: The operation wavelength in nanometers.
        """
        return float(self.query("SENSE:CORRECTION:WAVELENGTH?"))

    def set_averaging_rate(self, value):
        """
        Set the averaging rate of the power meter.

        Args:
            value (int): Averaging rate value.
        """
        self.write(f"SENS:AVER:COUNT {value}")

    def get_averaging_rate(self):
        """
        Get the averaging rate of the power meter.

        Returns:
            int: Averaging rate value.
        """
        return int(self.query("SENS:AVER:COUNT?"))
