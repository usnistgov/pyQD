import numpy as np

from ..daq import VOA
from ..power_meters import PowerMeterBase

# TODO: More general Laser functionality (CW/pulse, wavelength adjustment, etc...)

class Laser:
    """
    Currently just a wrapper for a VOA, 532nm CW laser.
    Should implement other laser designs that support wvl control, 
    direct power control, etc...
    """
    def __init__(self, voa:VOA=None):
        self.voa = voa
        self.calibration = None
        self.min_power = None
        self.max_power = None
        self._power = None
        self.off()

    @property
    def voltage(self):
        return self.voa.voltage
    @voltage.setter
    def voltage(self, voltage):
        self.voa.voltage = voltage
        # time.sleep(0.25)     # include some delay for settle before any images are taken


    @property
    def power(self):
        """ Setpoint power in uW, not true measured power """
        return self._power
    @power.setter
    def power(self, power_uW):
        if self.calibration is None:
            raise ValueError('Must calibrate power first')
        # clip requested power to valid bounds
        power_uW = np.clip(power_uW, self.min_power, self.max_power)
        self.voa.voltage = self.calibration(power_uW)
        self._power = power_uW
        # time.sleep(0.25)     # include some delay for settle before any images are taken

    def on(self):
        self.voa.open()
    def off(self):
        self.voa.close()

    def calibrate_power(self, power_meter:PowerMeterBase=None, v_min=0.0, v_max=5.0, n=25, plot=False):
        """
        Sweep VOA voltages, measure power, and fit cubic spline for monotonic region.
        Automatically finds the central decreasing region (for VOA where power decreases with voltage).
        """
        self.voa.calibrate(power_meter, v_min, v_max, n=n, plot=plot)
        self.calibration = self.voa.calibration
        self.min_power = self.voa.min_power
        self.max_power = self.voa.max_power
        self.min_voltage = self.voa.min_voltage
        self.max_voltage = self.voa.max_voltage