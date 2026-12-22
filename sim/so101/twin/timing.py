"""Sample dense simulated encoder angles with delayed observation timestamps."""

import numpy as np

from .gravity_fit import MOVING_READS, STEPS_PER_READ


def sample_motion(angles_deg, delays_ms):
    """Return 50 readings per probe from a 2 ms trajectory, before count rounding.

    A positive delay means the encoder value is observed earlier than its nominal
    10 ms sample time. All six joints share each observation timestamp.
    """
    angles = np.asarray(angles_deg, dtype=float)
    delays = np.asarray(delays_ms, dtype=float)
    if (angles.ndim != 3 or angles.shape[1:] != (MOVING_READS * STEPS_PER_READ + 1, 6)
            or angles.shape[0] == 0 or delays.shape != (angles.shape[0], MOVING_READS)):
        raise ValueError("Expected dense angles (n, 251, 6) and delays (n, 50)")
    if not np.isfinite(angles).all() or not np.isfinite(delays).all():
        raise ValueError("Angles and delays must be finite")

    # Express observation times in 2 ms grid steps. The first grid point is t=0.
    steps = np.arange(1, MOVING_READS + 1)[None, :] * STEPS_PER_READ - delays / 2.0
    if (np.any(steps < 0) or np.any(steps > MOVING_READS * STEPS_PER_READ)
            or np.any(np.diff(steps, axis=1) <= 0)):
        raise ValueError("Sample times must be in range and strictly increasing")
    earlier = np.floor(steps).astype(int)
    later = np.minimum(earlier + 1, MOVING_READS * STEPS_PER_READ)
    fraction = (steps - earlier)[..., None]
    probes = np.arange(len(angles))[:, None]
    return angles[probes, earlier] * (1 - fraction) + angles[probes, later] * fraction
