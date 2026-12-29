"""A display screen for paired readings in two point orders. Never a design pass."""

DISPLAY_MINIMUM_LX = 10


def screen(delta, reverse, variation):
    """Preserve small and order-dependent differences without assigning a direction."""
    low, high = sorted((abs(delta), abs(reverse)))
    if high < DISPLAY_MINIMUM_LX:
        return "small"
    if low < DISPLAY_MINIMUM_LX or delta * reverse <= 0 or low <= variation:
        return "order_sensitive"
    return "gain" if delta > 0 else "loss"
