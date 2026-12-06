from datetime import time


def opening_hours(day):
    if day.weekday() == 6:
        return time(9, 0), time(23, 59)
    return time(9, 0), time(23, 59)