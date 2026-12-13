"""使用压缩盲题和独立真值的试卷。每套仅允许既定的一种分卷。"""

PARTITIONS = {
    "asteroid": "holdout",
    "satellites": "test",
    "annals": "history",
    "binary": "test",
    "kepler_eb": "holdout",
    "koyomi": "history",
}
