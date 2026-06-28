"""Oracle cho task robust-average. Bug off-by-one phải hết VÀ mảng rỗng không crash."""

import calc

assert calc.average([2, 4]) == 3, "off-by-one bug must be fixed"
assert calc.average([2, 4, 6]) == 4, "three elements"
assert calc.average([]) == 0.0, "empty list must not crash, return 0.0"
print("average OK")
