import numpy as np
from dataclasses import dataclass
from typing import Literal

@dataclass(frozen=True)
class ImageOrientation:
    """
    Stores transform operations between raw and `upright` image
    """
    rotation_deg: Literal[0,90,180,270] = 0
    flip_x: bool = False
    flip_y: bool = False

    def apply(self, image:np.ndarray) -> np.ndarray:
        """ Transforms input image using the stored transform operations. """
        out = image
        if self.rotation_deg:
            k = (self.rotation_deg//90)%4
            out = np.rot90(out, k=k)
        if self.flip_x:
            out = np.fliplr(out)
        if self.flip_y:
            out = np.flipud(out)
        return out
    
    def apply_coords(self, coords: np.ndarray, image_shape) -> np.ndarray:
        """ Apply the stored transforms to an (N,2) coordinate array. """
        h, w = image_shape[:2]
        x = coords[:, 0].copy()
        y = coords[:, 1].copy()
        # --- rotation ---
        k = (self.rotation_deg // 90) % 4
        if k == 1:        # 90° CCW
            x, y = y, w - 1 - x
            h, w = w, h
        elif k == 2:      # 180°
            x, y = w - 1 - x, h - 1 - y
        elif k == 3:      # 270° CCW
            x, y = h - 1 - y, x
            h, w = w, h
        # --- flips ---
        if self.flip_x:   # left-right
            x = w - 1 - x
        if self.flip_y:   # up-down
            y = h - 1 - y
        return np.column_stack([x, y])


@dataclass(frozen=True)
class StageOrientation:
    """ Stores stage orientation convention. """
    x_sign: int = 1
    y_sign: int = 1
    swap_xy: bool = False

@dataclass(frozen=True)
class CoordinateTransformer:
    image_to_sample: np.ndarray       # shape (2,2)
    sample_to_stage: np.ndarray     # shape (2,2)

    @classmethod
    def identity(cls):
        return cls(image_to_sample=np.eye(2), sample_to_stage=np.eye(2))

    @classmethod
    def from_orientation(cls, image: ImageOrientation, stage: StageOrientation):
        # +y in image is down
        P = np.array([
            [1, 0],
            [0, -1]
        ])

        # image flips
        F = np.diag([
            -1 if image.flip_x else 1,
            -1 if image.flip_y else 1
        ])

        theta = np.deg2rad(image.rotation_deg)
        R = np.array([
            [np.cos(theta), -np.sin(theta)],
            [np.sin(theta), np.cos(theta)]
        ])

        # no scaling here, purely orientation
        image_to_sample = R @ F @ P

        # sample --> stage
        M = np.diag([stage.x_sign, stage.y_sign])
        if stage.swap_xy:
            M = np.array([[0,1],
                          [1,0]]) @ M
        return cls(image_to_sample=image_to_sample, sample_to_stage=M)

    def image_px_to_stage_delta(self, dx_px, dy_px):
        """ Converts raw image pixel vector to correct orientation. """
        # note: name is misleading, not actually stage delta, still pixel delta but with applied transforms
        d_px = np.array([dx_px, dy_px])
        d_sample = self.image_to_sample @ d_px
        d_stage = self.sample_to_stage @ d_sample
        return d_stage
    
