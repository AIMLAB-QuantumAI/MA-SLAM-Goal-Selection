import numpy as np

from analyze_logs import moving_average


def test_moving_average_does_not_drag_the_ends_toward_zero():
    """A zero-padded mode="same" convolution made a flat 0.42 curve end at ~0.24, so a finished run looked like it
    collapsed on its last update."""
    flat = np.full(50, 0.42)
    out = moving_average(flat, 7)
    assert out.shape == flat.shape
    assert np.allclose(out, 0.42)


def test_moving_average_interior_is_the_plain_window_mean():
    values = np.arange(20, dtype=float)
    out = moving_average(values, 5)
    assert np.isclose(out[10], np.mean(values[8:13]))
    assert np.isclose(out[0], np.mean(values[0:3]))  # edge: mean of the samples actually inside the window
    assert np.isclose(out[-1], np.mean(values[-3:]))


def test_moving_average_passes_short_or_unsmoothed_input_through():
    values = np.array([1.0, 2.0, 3.0])
    assert np.array_equal(moving_average(values, 1), values)
    assert np.allclose(moving_average(values, 10), [1.5, 2.0, 2.5])  # window clipped to the series length
