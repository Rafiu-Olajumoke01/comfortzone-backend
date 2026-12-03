from datetime import time


def opening_hours(day):
    # Monday=0 ... Sunday=6
    if day.weekday() == 6:
        return time(14, 0), time(19, 0)
    return time(9, 0), time(20, 0)