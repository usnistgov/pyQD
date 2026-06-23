import time
from pyanc350.v4 import Positioner
from .base import StickSlipStageBase, EncodedStageMixin
from .connection_monitor import ConnectionMonitor

class Axis:
    """Axis wrapper for the attocube ANC350"""
    def __init__(
        self,
        positioner,
        ax_number,
        connection_monitor,
        target_range=0.15e-6,
        frequency=100,
        amplitude=45
    ):
        self.positioner = positioner
        self.ax_number = ax_number
        self.connection_monitor = connection_monitor

        # Store desired initial values
        self._target_range = target_range
        self._frequency = frequency
        self._amplitude = amplitude

    def _update_activity(self):
        if self.connection_monitor:
            self.connection_monitor.update_activity()

    # Axis control
    def enable(self):
        self._update_activity()
        self.positioner.setAxisOutput(self.ax_number, 1, 0)

    def disable(self):
        self._update_activity()
        self.positioner.setAxisOutput(self.ax_number, 0, 0)

    # Properties
    @property
    def target_range(self):
        self._update_activity()
        return self.positioner.getTargetRange(self.ax_number)

    @target_range.setter
    def target_range(self, value):
        self._update_activity()
        self._target_range = value
        self.positioner.setTargetRange(self.ax_number, value)

    @property
    def frequency(self):
        self._update_activity()
        return self.positioner.getFrequency(self.ax_number)

    @frequency.setter
    def frequency(self, value):
        self._update_activity()
        self._frequency = value
        self.positioner.setFrequency(self.ax_number, value)

    @property
    def amplitude(self):
        self._update_activity()
        return self.positioner.getAmplitude(self.ax_number)

    @amplitude.setter
    def amplitude(self, value):
        self._update_activity()
        self._amplitude = value
        self.positioner.setAmplitude(self.ax_number, value)

    @property
    def position(self):
        self._update_activity()
        return self.positioner.getPosition(self.ax_number) * 1e6  # meters -> μm

    # @position.setter
    # def position(self, value_um):
    #     self._update_activity()
    #     self.go_to(value_um)

    # Motion methods
    def step(self, n=1):
        self._update_activity()
        for _ in range(abs(n)):
            self.positioner.startSingleStep(self.ax_number, backward=n<0)
            time.sleep(0.03)

    def go_to(self, position_um):
        """
        Move the axis to the target position in microns with a safety retry loop.
        """
        try:
            self._update_activity()
            position_m = float(position_um) * 1e-6
            self.positioner.setAxisOutput(self.ax_number, 1, 0)
            self.positioner.startAutoMove(self.ax_number, 1, 1)
            self.positioner.setTargetPosition(self.ax_number, position_m)
            # wait until axis reports done
            while not self.positioner.getAxisStatus(self.ax_number)[3]:
                time.sleep(0.05)
            # if we get here, move succeeded
            return
        except KeyboardInterrupt:
            self.positioner.startAutoMove(self.ax_number, 0, 0)
            print("Move interrupted by user")
            raise

        # should we do this or silently fail?
        except Exception as e:
            print(f"Attempt failed: {e}")
            raise RuntimeError(f"Failed to move axis {self.ax_number} to {position_um} µm")

    def displace(self, delta_um):
        self.go_to(self.position + delta_um)

class ANC350(StickSlipStageBase, EncodedStageMixin):
    """Refactored ANC350 wrapper"""
    def __init__(self, axis_config=None, connect=False, timeout=10):
        self.anc = None
        self._connected = False
        self._timeout = timeout
        self.axis_config = axis_config or {"x":0, "y":1, "z":2}
        self.connection_monitor = None

        # Optional dict for dynamic access
        self.axes = {}#{'x': self.x, 'y': self.y, 'z': self.z}
        self.axis_defaults = {
            name: {"target_range":0.15e-6, "frequency":100, "amplitude":45}
            for name in self.axis_config
        }
        # Do not connect anything on init unless desired
        if connect:
            self.connect()

    def connect(self):
        if self._connected:
            return
        self.anc = Positioner()
        time.sleep(0.25)    # need this?
        try:
            self.anc.connect()
            self._connected = True
        except Exception as e:
            if str(e) == "Error: device locked":
                self._connected = True  # device already open in this process
            else:
                self._connected = False
                raise e
        # Start the monitor
        self.connection_monitor = ConnectionMonitor(
            timeout = self._timeout,
            disconnect_callback=self.disconnect,
            reconnect_callback=self.reconnect
        )
        self.connection_monitor.start()
        # Create Axis objects now that we have a valid connection
        self.axes = {
            name: Axis(
                self.anc,
                ax_num,
                self.connection_monitor,
                **self.axis_defaults[name]
            )
            for name, ax_num in self.axis_config.items()
        }

        # Apply initial axis settings to hardware
        for ax in self.axes.values():
            ax.target_range = ax._target_range
            ax.frequency = ax._frequency
            ax.amplitude = ax._amplitude

        # small delay if reading invalid positions
        self._wait_for_initial_position(timeout=1.0)

    def reconnect(self):
        """Reconnect without reinitializing axes"""
        if self.anc and not self._connected:
            try:
                self.anc.connect()
                self._connected = True
            except Exception as e:
                print(f"Reconnect failed: {e}")

    def _wait_for_initial_position(self, timeout=1.0):
        start = time.time()
        while time.time()-start < timeout:
            pos = self.position
            if any(p!=0.0 for p in pos):
                break
            time.sleep(0.01)

    def disconnect(self):
        if self.connection_monitor:
            self.connection_monitor.stop()
        if self.anc:
            try:
                self.anc.disconnect()
            except Exception as e:
                print(f"Error during disconnect: {e}")
        self._connected = False

    # Convenience
    def enable(self):
        for ax in self.axes.values():
            ax.enable()

    def disable(self):
        for ax in self.axes.values():
            ax.disable()

    def get_axis(self, name):
        return self.axes[name]

    @property
    def x(self):
        return self.axes['x']
    
    @property
    def y(self):
        return self.axes['y']
    
    @property
    def z(self):
        return self.axes['z']

    @property
    def position(self):
        # return tuple(ax.position for ax in (self.x, self.y, self.z))
        return tuple(self.get_position(axis) for axis in self.axes)

    @position.setter
    def position(self, position):
        # assuming (x,y,z)
        for ax, val in zip(self.axes.values(), position):
            ax.go_to(val)

    def get_position(self, axis):
        return self.axes[axis].position
    
    def set_frequency(self, axis, value_hz):
        self.axes[axis].frequency = value_hz

    def set_amplitude(self, axis, value):
        self.axes[axis].amplitude = value

    def set_position(self, axis, value_um):
        self.axes[axis].go_to(value_um)

    def step(self, axis, n):
        self.axes[axis].step(n)


    # TODO: implement per-axis changes? We need to use correct mapping here (which ax# is which axis in image coords?)
    def set_speed_by_pixel_displacement(self, dx, dy):
        """ Adjusts x/y stage amplitude and frequency depending on distance to travel in each direction. """
        # very empirical, maybe a nicer way to adjust this?
        import numpy as np
        dx = np.abs(dx)
        dy = np.abs(dy)
        dist_px = np.hypot(dx,dy)
        # for ax, dist_px in zip(['x', 'y'],[dx, dy]):

        # # GOOD FOR E102
        if dist_px > 100:
            V, f = 60, 100
        elif dist_px > 50:
            V, f = 60, 50
        elif dist_px > 2:
            V, f = 45, 50
        else:
            V, f = 30, 30
        for ax in ['x', 'y']:
            self.set_amplitude(ax, V)
            self.set_frequency(ax, f)
        return V, f

        # GOOD FOR E107
        # if dist_px > 100:
        #    V, f = 60, 100
        # elif dist_px > 50:
        #    V, f = 45, 50
        # elif dist_px > 2:
        #    V, f = 25, 50
        # else:
        #    V, f = 15, 30
        # for ax in ['x', 'y']:
        #    self.set_amplitude(ax, V)
        #    self.set_frequency(ax, f)
        # return V, f

