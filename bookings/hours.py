from datetime import time

WEEK_HOURS = {
    0: (time(8, 0), time(22, 0)),
    1: (time(8, 0), time(22, 0)),
    2: (time(8, 0), time(22, 0)),
    3: (time(8, 0), time(22, 0)),
    4: (time(8, 0), time(22, 0)),
    5: (time(8, 0), time(22, 0)),
    6: (time(9, 0), time(22, 0)),
}

SHORT_NAMES = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
FULL_NAMES = [
    "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday",
]


def opening_hours(day):
    return WEEK_HOURS[day.weekday()]


def clock_label(value):
    hour = value.hour % 12 or 12
    suffix = "AM" if value.hour < 12 else "PM"
    return f"{hour}:{value.minute:02d} {suffix}"


def hours_for_display():
    groups = []
    for index in range(7):
        window = WEEK_HOURS[index]
        if groups and groups[-1]["window"] == window:
            groups[-1]["last"] = index
        else:
            groups.append({"first": index, "last": index, "window": window})

    lines = []
    for group in groups:
        if group["first"] == group["last"]:
            days = FULL_NAMES[group["first"]]
        else:
            days = f"{SHORT_NAMES[group['first']]} - {SHORT_NAMES[group['last']]}"
        opens, closes = group["window"]
        lines.append({"days": days, "time": f"{clock_label(opens)} - {clock_label(closes)}"})
    return lines


def hours_for_week():
    week = []
    for index in range(7):
        opens, closes = WEEK_HOURS[index]
        week.append({
            "dow": (index + 1) % 7,
            "opens": opens.strftime("%H:%M"),
            "closes": closes.strftime("%H:%M"),
        })
    return week