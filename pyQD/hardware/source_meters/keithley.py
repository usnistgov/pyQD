import pyvisa
from .base import SourceMeterBase
from pyvisa.constants import Parity, StopBits, VI_ASRL_FLOW_NONE


# TODO: ABC implementation for other source meters
class Keithley2400(SourceMeterBase):
    """
    Minimal controller for Keithley 2400 SourceMeter.
    Designed for RS-232 via pyVISA
    """
    def __init__(self, resource='ASRL1::INSTR', timeout=3000, connect=False):
        self.resource=resource
        self.timeout=timeout
        self.rm = None
        self.inst = None
        self.mode = None

        if connect:
            self.connect()

    def connect(self):
        self.rm = pyvisa.ResourceManager()
        self.inst = self.rm.open_resource(self.resource)
        # Serial config (Keithley 2400 RS-232)
        self.inst.baud_rate = 9600
        self.inst.data_bits = 8
        self.inst.parity = Parity.none
        self.inst.stop_bits = StopBits.one
        self.inst.flow_control = VI_ASRL_FLOW_NONE
        self.inst.write_termination = '\r'
        self.inst.read_termination = '\r'
        self.inst.timeout = self.timeout
        # Known safe state
        self.inst.write("*RST")
        self.inst.write("SYST:REM")
        self.inst.write("OUTP OFF")
        return self
    

    def disconnect(self):
        """Turn output off and close connection."""
        if self.inst is not None:
            try:
                self.inst.write("OUTP OFF")
            except Exception:
                pass
            self.inst.close()

        if self.rm is not None:
            self.rm.close()
        self.inst = None
        self.rm = None

    def set_voltage_source(self, compliance_current=40e-3):
        """
        Configure as voltage source, current measurement.
        """
        self._ensure_connected()
        self.inst.write("SOUR:FUNC VOLT")
        self.inst.write("SOUR:VOLT:MODE FIX")
        self.inst.write("SENS:FUNC 'CURR'")
        self.inst.write(f"SENS:CURR:PROT {compliance_current}")
        self.inst.write("FORM:ELEM CURR")
        self.mode = "VOLT"


    def set_current_source(self, compliance_voltage=10.0):
        """
        Configure as current source, voltage measurement.
        """
        self._ensure_connected()
        self.inst.write("SOUR:FUNC CURR")
        self.inst.write("SOUR:CURR:MODE FIX")
        self.inst.write("SENS:FUNC 'VOLT'")
        self.inst.write(f"SENS:VOLT:PROT {compliance_voltage}")
        self.inst.write("FORM:ELEM VOLT")
        self.mode = "CURR"

    def output_on(self):
        self._ensure_connected()
        self.inst.write("OUTP ON")

    def output_off(self):
        self._ensure_connected()
        self.inst.write("OUTP OFF")

    # Some setters and getters
    def set_voltage(self, voltage):
        """Set source voltage (V)."""
        self._ensure_mode("VOLT")
        self.inst.write(f"SOUR:VOLT {voltage}")
        self.read()

    def get_voltage(self):
        """Query source voltage (V)."""
        self._ensure_mode("VOLT")
        return float(self.inst.query("SOUR:VOLT?"))

    def set_current(self, current):
        """Set source current (A)."""
        self._ensure_mode("CURR")
        self.inst.write(f"SOUR:CURR {current}")
        self.read()

    def get_current(self):
        """Query source current (A)."""
        self._ensure_mode("CURR")
        return float(self.inst.query("SOUR:CURR?"))
    
    def read(self):
        """
        Read measured value:
        - current if voltage source
        - voltage if current source
        """
        self._ensure_connected()
        return float(self.inst.query("READ?"))
    

    def idn(self):
        self._ensure_connected()
        return self.inst.query("*IDN?").strip()

    def _ensure_connected(self):
        if self.inst is None:
            raise RuntimeError("Keithley not connected")

    def _ensure_mode(self, mode):
        self._ensure_connected()
        if self.mode != mode:
            raise RuntimeError(
                f"Keithley is in {self.mode} mode, expected {mode}"
            )