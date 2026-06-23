import time
import numpy as np
from . import AnalogOutput
from ..power_meters import PowerMeterBase

class VOA:
    """ DAQ-controlled Electronic Variable Optical Attenuator """
    def __init__(self, output:AnalogOutput, vmin=0.0, vmax=5.0):
        self.output = output
        self.calibration = None
        self.min_voltage = vmin
        self.max_voltage = vmax
        self._voltage = 0.0
        self.close()

    @property
    def voltage(self):
        return self._voltage
    @voltage.setter
    def voltage(self, voltage):
        self._voltage = voltage
        self.output.write(voltage)

    def open(self):
        self.output.write(self.min_voltage)
        self._voltage = self.min_voltage
    def close(self):
        self.output.write(self.max_voltage)
        self._voltage = self.max_voltage
    
    def calibrate(self, power_meter:PowerMeterBase=None, v_min=0.0, v_max=5.0, n=25, plot=False):
        from scipy.interpolate import PchipInterpolator
        voltages = np.linspace(v_min,v_max,n)
        powers = []
        for v in voltages:
            self.voltage = v
            p = power_meter.measure_power(n=5, delay_s=0.25)*1e6
            powers.append(p)
            print(f'{v:0.2f}V --> {p:0.3f}uW',end='\r', flush=True)
        powers = np.array(powers)
        # keep only "good" range of powers
        max_idx = np.argmax(powers)
        min_idx = np.argmin(powers)
        i0, i1 = sorted([max_idx, min_idx])
        p_mid = powers[i0:i1]
        v_mid = voltages[i0:i1]
        dp = np.diff(p_mid)
        mono_mask = dp<0
        keep = np.concatenate([[True], mono_mask])
        p_mono = p_mid[keep]
        v_mono = v_mid[keep]

        # sorted by power did not work here
        sort_idx = np.argsort(v_mono)
        p_sorted = p_mono[sort_idx]
        v_sorted = v_mono[sort_idx]

        # uniqueness safeguard
        _, unique = np.unique(p_sorted, return_index=True)
        v_sorted = v_sorted[unique]
        p_sorted = p_sorted[unique]

        power_to_voltage = PchipInterpolator(p_sorted, v_sorted, extrapolate=True)
        self.calibration = power_to_voltage
        self.min_power = p_sorted.min()
        self.max_power = p_sorted.max()
        self.min_voltage = v_sorted.min()#max(v_sorted.min(),v_min)
        self.max_voltage = v_sorted.max()#min(v_sorted.max(),v_max)

        if plot:
            from matplotlib import pyplot as plt
            fig, ax = plt.subplots(1,1, figsize=(6,4))
            ax.plot(voltages, powers, 'k.', label='data')
            p_interp = np.linspace(self.min_power, self.max_power, 5000)
            v_interp = self.calibration(p_interp)
            ax.plot(v_interp, p_interp, 'r-', label='calib')  
            ax.set_xlabel('Voltage (V)')
            ax.set_ylabel('Power (uW)')
            ax.legend()     

    def get_target_voltage(self, power_uW):
        target_voltage = self.calibration(power_uW)
        return target_voltage