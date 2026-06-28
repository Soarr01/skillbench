"""Oracle cho task add-median. Exit 0 nếu median() đúng, khác 0 nếu sai/thiếu."""

import calc

assert calc.median([3, 1, 2]) == 2, "odd, unsorted"
assert calc.median([1, 2, 3, 4]) == 2.5, "even -> mean of two middle"
assert calc.median([5]) == 5, "single"
print("median OK")
