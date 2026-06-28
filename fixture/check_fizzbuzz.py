"""Oracle cho task add-fizzbuzz. Exit 0 nếu fizzbuzz() đúng quy tắc Fizz/Buzz/FizzBuzz."""

import utils

want = ["1", "2", "Fizz", "4", "Buzz", "Fizz", "7", "8",
        "Fizz", "Buzz", "11", "Fizz", "13", "14", "FizzBuzz"]
got = utils.fizzbuzz(15)
assert got == want, f"got {got!r}"
print("fizzbuzz OK")
