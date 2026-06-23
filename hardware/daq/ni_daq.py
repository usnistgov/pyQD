"""
Controlling NI-DAQ board analog and digital outputs
"""

import nidaqmx as ni

class AnalogOutput:
    def __init__(self, channel: str):
        self.channel = channel

    def write(self, voltage: float):
        with ni.Task() as task:
            task.ao_channels.add_ao_voltage_chan(self.channel)
            task.write(float(voltage))

class DigitalOutput:
    def __init__(self, channel: str):
        self.channel = channel

    def write(self, state: bool):
        with ni.Task() as task:
            task.do_channels.add_do_chan(self.channel)
            task.write(state)


