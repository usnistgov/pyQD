import time
from ..daq import AnalogOutput, DigitalOutput

class LED:
    """
    DAQ-controlled LED (Analog or Digital output).
    """
    def __init__(
        self,
        output: AnalogOutput | DigitalOutput,
    ):
        self.output = output
        if isinstance(output, AnalogOutput):
            self.mode = 'analog'
        elif isinstance(output, DigitalOutput):
            self.mode = 'digital'
        else:
            raise TypeError("Output must be AnalogOutput or DigitalOutput.")
        self._value = 0.0
        self._min = 0.0
        self._max = 5.0
        self.off()
    
    def on(self):
        """ Full intensity on """
        if self.mode=='analog':
            self.output.write(self._max)
        elif self.mode=='digital':
            self.output.write(True)
        self._value = self._max
        time.sleep(0.25)
        # time.sleep(0.1)     # include some delay for settle before any images are taken

    def off(self):
        """ Turn LED completely off """
        if self.mode=='analog':
            self.output.write(self._min)
        elif self.mode=='digital':
            self.output.write(False)
        self._value = self._min
        time.sleep(0.25)
        # time.sleep(0.1)     # include some delay for settle before any images are taken


    def set_voltage(self, voltage: float):
        """
        Directly set output voltage (analog outputs only).
        """
        if self.mode != "analog":
            raise RuntimeError("Digital LED does not support set_voltage()")
        if not isinstance(voltage, (int, float)):
            raise TypeError("voltage must be numeric")
        if not (self._min <= voltage <= self._max):
            raise ValueError(
                f"voltage must be in [{self._min}, {self._max}]"
            )
        self.output.write(voltage)
        self._value = voltage
        time.sleep(0.25)
        # time.sleep(0.1)     # include some delay for settle before any images are taken




