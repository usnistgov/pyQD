"""
Backend control from Teledyne TriVista spectrometer.
Note: vistacontrol software must be running the TCP/IP server
"""

import json
import socket
import pandas as pd

from .base import SpectrometerBase
from .trivista_protocol import VistaControlClient

class TriVistaSpectrometer(SpectrometerBase):
    def __init__(self, host:str='localhost', port:int=8001, connect=False):
        self.host = host
        self.port = port
        self.vc = None
        self._connected = False
        self._timeout = 10.0
        self._wavelength_axis = None
        self._integration_time = None
        if connect:
            self.connect()

    def connect(self):
        if self._connected:
            return
        self.vc = VistaControlClient()
        # we pass host and port for cross-lab usage
        connection_message = self.vc.connect(self.port, self.host, timeout_s=self._timeout)
        if "ok" in connection_message:
            self._connected = True
        else:
            raise ConnectionError
    
    def disconnect(self):
        if self._connected and self.vc is not None:
            self.vc.close()
            self.vc = None
            self._connected = False

    def _check_connected(self):
        if not self._connected or self.vc is None:
            # print('here')
            self.connect()
            # raise ConnectionError("Not connected to TriVista spectrometer.")
        
    def _send_command(self, command: str) -> str:
        self._check_connected()
        try:
            return self.vc.command(command)
        except socket.timeout:
            raise TimeoutError(f"TriVista command '{command}' timed out after {self._timeout} s.")
        except KeyboardInterrupt:
            self.vc.close()
            self._connected = False
            raise

    def get_center_wavelength(self) -> float:
        response = self._send_command("get wavelength")
        wvl = float(response)
        return wvl
    
    def set_center_wavelength(self, wavelength_nm: float):
        """ when setting center wavelength, we should run a dry acquire to get the wavelength axis """
        self._send_command(f'set wavelength {wavelength_nm:.0f}')
        # self._update_wavelength_axis()
        # self.set_integration_time(0.1)


    def set_integration_time(self, time_ms: float):
        self._check_connected()
        self._send_command(f'set detector.exposuretime {time_ms:.0f}')
        self._integration_time = time_ms
        # this needs set depending on cosmic ray removal
        # remove doubles effective acq. time, just double and add some pad
        timeout_s = 2*time_ms*1e-3+5
        self.vc.set_timeout(timeout_s)
        self._timeout = timeout_s

    def get_integration_time(self) -> float:
        self._check_connected()
        response = self._send_command('get detector.exposuretime')
        return float(response)
    
    @staticmethod
    def _frame_to_dataframe(frame) -> pd.DataFrame:
        df = pd.DataFrame(columns=["wavelength", "counts"])
        df["counts"] = frame.data
        df["wavelength"] = frame.xCalibValues
        return df
    
    @staticmethod
    def _custom_frame_decoder(dict):
        from collections import namedtuple
        Frame = namedtuple('Frame', dict.keys())
        frame = Frame(**dict)
        return TriVistaSpectrometer._frame_to_dataframe(frame)
    
    def acquire(self):
        self._check_connected()
        if not hasattr(self, "_integration_time"):
            raise RuntimeError("Integration time not set. Please set integration time before acquiring data.")
        self._send_command('acq.stop')
        self._send_command('acq.open')
        self._send_command(f'set detector.numframes 1')
        self._send_command('acq.start')
        json_string = self._send_command('acq.getframe 0')
        frame_df = json.loads(json_string, object_hook=self._custom_frame_decoder)
        # updated cached wavelength axis
        self._wavelength_axis = frame_df['wavelength'].to_numpy()
        return frame_df['counts'].to_numpy()
    
    def get_wavelength_axis(self):
        """ Returns internally cached wavelength array"""
        if self._wavelength_axis is None:
            self.set_integration_time(0.1)
            self._send_command('acq.stop')
            self._send_command('acq.open')
            self._send_command(f'set detector.numframes 1')
            self._send_command('acq.start')
            json_string = self._send_command('acq.getframe 0')
            frame_df = json.loads(json_string, object_hook=self._custom_frame_decoder)
            self._wavelength_axis = frame_df['wavelength'].to_numpy()
        return self._wavelength_axis
    
    def _update_wavelength_axis(self):
        """ runs a dry exposure to update the cached wavelength axis"""
        self.set_integration_time(0.1)
        self._send_command('acq.stop')
        self._send_command('acq.open')
        self._send_command(f'set detector.numframes 1')
        self._send_command('acq.start')
        json_string = self._send_command('acq.getframe 0')
        frame_df = json.loads(json_string, object_hook=self._custom_frame_decoder)
        self._wavelength_axis = frame_df['wavelength'].to_numpy()
        return self._wavelength_axis
    
    # I don't know if these exist. Gratings are setup in the GUI
    def get_all_gratings(self):
        return []

    def get_current_grating(self):
        return None

    def set_grating(self, idx: int):
        raise NotImplementedError(
            "TriVista grating selection is not supported via the remote API. Configure gratings in VistaControl."
        )