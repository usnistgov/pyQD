import time
import pandas as pd
import numpy as np
from ..hardware import (
    SpectrometerBase,
    Laser,
    PowerMeterBase,
    SourceMeterBase,
    RotationStageBase
)

from typing import Iterable

class Spectrometer:
    """
    Handles common measurements for a spectrometer using convenient pd.DataFrame output format
    e.g., single spectra, power series, polarization series, step-and-glue, and live-display
    """
    def __init__(
        self,
        spec_base: SpectrometerBase,
        laser: Laser,
        pm: PowerMeterBase = None,
        sm: SourceMeterBase = None,
        hwp: RotationStageBase = None,
    ):
        self.spec_base = spec_base
        self.laser = laser
        self.pm = pm
        self.sm = sm
        self.hwp = hwp

    def disconnect(self,):
        """ Closes spectrometer hardware communication. """
        self.spec_base.disconnect()

    def acquire(self, time_ms:float=1e3, wavelength_nm:float=780) -> pd.DataFrame:
        """ Acquires single spectra with given integration time and center wavelength. """
        self.spec_base.set_center_wavelength(wavelength_nm)
        self.spec_base.set_integration_time(time_ms)
        # IMPORTANT: acquire first to wavelength axis is internally updated
        counts = self.spec_base.acquire()
        wvl = self.spec_base.get_wavelength_axis()
        df = pd.DataFrame.from_dict({'wavelength':wvl, 'counts':counts})
        return df

    def auto_center(
        self,
        center_nm: float,
        span_nm: float,
        step_nm: float,
        time_ms: float,
        power_uW: float = 1.0,
    ):
        """
        Performs a sweep to choose center wavelength based on max counts
        e.g., for narrower-range gratings, this can help prevent missing peaks
        """
        # we should start from BPF center and scan near boundaries
        current_center = center_nm#self.spec_base.get_center_wavelength()
        self.laser.power = power_uW
        half_span = span_nm/2
        centers = np.arange(
            current_center-half_span,
            current_center+half_span+step_nm,
            step_nm
        )
        best_peak_counts = -np.inf
        best_peak_wavelength = current_center
        for c in centers:
            df = self.acquire(time_ms=time_ms, wavelength_nm=c)
            counts = df["counts"].values
            wvl = df["wavelength"].values
            idx = np.argmax(counts)
            # peak_counts = counts[idx]
            # percentile to avoid cosmic rays
            peak_counts = np.percentile(counts, 99.5)
            if peak_counts > best_peak_counts:
                best_peak_counts = peak_counts
                best_peak_wavelength = wvl[idx]
        # Now center exactly on peak wavelength
        self.spec_base.set_center_wavelength(best_peak_wavelength)
        return float(best_peak_wavelength)

    def step_and_glue(self, time_ms:float, wavelength_min:float, wavelength_max:float, overlap_nm=0.1) -> pd.DataFrame:
        """
        Acquires step-and-glue spectrum using the wavelength limits and specified overlap.
        Note: stiching is performed to preserve the native spectrometer wavelength resolution
        """
        self.spec_base.set_integration_time(time_ms)
        # get native spectrometer resolution (wavelength spacing)
        wvl_axis = self.spec_base.get_wavelength_axis()
        window_width = wvl_axis[-1] - wvl_axis[0]
        delta_wvl = np.median(np.diff(wvl_axis))
        # Compute center wavelengths to cover the range
        centers = []
        start = wavelength_min + window_width / 2
        while start < wavelength_max:
            centers.append(start)
            start += window_width - overlap_nm
        # Ensure last center covers wavelength_max
        if centers[-1] + window_width/2 < wavelength_max:
            centers.append(wavelength_max - window_width / 2)
        all_dfs = []
        for center in centers:
            df = self.acquire(time_ms, center)
            all_dfs.append(df)
        # Glue using bins with native wavelength spacing
        full_df = pd.concat(all_dfs).sort_values('wavelength')
        bin_edges = np.arange(full_df['wavelength'].min(), 
                            full_df['wavelength'].max() + delta_wvl,
                            delta_wvl)
        # Assign points to bins
        bin_idx = np.digitize(full_df['wavelength'], bin_edges)
        glued_wvl = []
        glued_cts = []
        for b in np.unique(bin_idx):
            mask = bin_idx == b
            glued_wvl.append(full_df['wavelength'][mask].mean())  # average wavelengths
            glued_cts.append(full_df['counts'][mask].mean())      # average counts
        glued_df = pd.DataFrame({'wavelength': glued_wvl, 'counts': glued_cts})
        glued_df = glued_df[glued_df['wavelength'].between(wavelength_min, wavelength_max)]
        glued_df.reset_index(drop=True, inplace=True)
        return glued_df

    def power_series(self, powers:Iterable, time_ms:float=1.0, wavelength_nm:float=780, power_scale: float=1.0) -> pd.DataFrame:
        """ Acquires spectrum for all powers provided. """
        all_data = []
        for p in powers:
            self.laser.power = p
            df = self.acquire(time_ms, wavelength_nm)
            df['power_uW'] = self.pm.measure_power(n=5, delay_s=0)*1e6
            all_data.append(df)
        df = pd.concat(all_data)
        df['power_uW'] = df['power_uW']*power_scale
        return df
    
    def polarization_series(self, hwp_angles:Iterable, time_ms:float, wavelength_nm:float) -> pd.DataFrame:
        all_data = []
        self.hwp.home() # do this before as well
        for phi in hwp_angles:
            self.hwp.set_angle(angle_deg=phi)
            df = self.acquire(time_ms, wavelength_nm)
            df['power_uW'] = self.pm.measure_power(n=5, delay_s=0)*1e6
            df['hwp_angle'] = self.hwp.get_angle()
            all_data.append(df)
        df = pd.concat(all_data)
        # just for consistency, re-home after each acquisition
        self.hwp.home()
        return df
    
    # what was the process here...
    # do we enable output once upfront, or during loop?
    def voltage_series(
        self,
        voltages:Iterable,
        time_ms:float,
        wavelength_nm:float,
        compliance_current:float=40e-3,
        power_uW: float=1
    ) -> pd.DataFrame:
        """ Acquire a voltage/bias series spectrum """
        all_data = []
        self.sm.set_voltage_source(compliance_current=compliance_current)
        self.sm.output_on()
        self.laser.power = power_uW
        for v in voltages:
            self.sm.set_voltage(v)
            time.sleep(0.1)
            df = self.acquire(time_ms, wavelength_nm)
            # can't read voltage, so record setpoint and measure current
            df['voltage'] = v
            df['current'] = self.sm.read()
            all_data.append(df)
        df = pd.concat(all_data)
        # disable output once done?
        self.sm.output_off()
        return df
    # do we need a current series too?
            

    def display_live(self, time_ms:float, wavelength_nm:float):
        # live spectra demo
        from IPython import display
        import matplotlib.pyplot as plt
        fig,ax = plt.subplots(1,1)
        hdisplay = display.display("", display_id=True)
        ax.set_xlabel('wavelength')
        ax.set_ylabel('counts')
        self.spec_base.set_center_wavelength(wavelength_nm)
        self.spec_base.set_integration_time(time_ms)
        wvl = self.spec_base.get_wavelength_axis()
        try:
            while True:
                cts = self.spec_base.acquire()
                if ax.lines:
                    for line in ax.lines:
                        line.set_xdata(wvl)
                        line.set_ydata(cts)
                        ax.set_ylim(np.min(cts)-10, np.max(cts)+10)
                else:
                    ax.plot(wvl, cts)
                hdisplay.update(fig)
                time.sleep(0.01)  # allows reading interrupt input

        except KeyboardInterrupt:
            print('stopped')
        plt.close(fig)
    