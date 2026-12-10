"""Disaster scenarios: timed failure actions relative to the moment they are triggered."""

SCENARIOS = {
    "earthquake": {
        "label": "Earthquake, central district",
        "summary": "The central core switch s5 collapses and the s2-s3 fibre is cut.",
        "actions": [(0.0, "fail_switch", ("s5",)), (0.0, "fail_link", ("s2", "s3"))],
    },
    "flood": {
        "label": "Flood, southern zone",
        "summary": "Two southern ring links go under water; s5-s7 and s4-s7 run degraded and lossy.",
        "actions": [
            (0.0, "fail_link", ("s7", "s8")),
            (0.0, "fail_link", ("s8", "s9")),
            (0.0, "degrade_link", ("s5", "s7", 0.12, 3.0)),
            (0.0, "degrade_link", ("s4", "s7", 0.01, 1.5)),
        ],
    },
    "power": {
        "label": "Power outage, east grid",
        "summary": "Links s3-s6 and s5-s6 lose power; the data center hangs on a single ring link.",
        "actions": [(0.0, "fail_link", ("s3", "s6")), (0.0, "fail_link", ("s5", "s6"))],
    },
    "cascade": {
        "label": "Cascading failures",
        "summary": "Four links fail one after another, 1.5 s apart.",
        "actions": [
            (0.0, "fail_link", ("s2", "s5")),
            (1.5, "fail_link", ("s5", "s9")),
            (3.0, "fail_link", ("s4", "s5")),
            (4.5, "fail_link", ("s1", "s4")),
        ],
    },
}
