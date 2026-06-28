"""Small arithmetic helpers used by the skill-bench fixture."""


def add(a, b):
    return a + b


def average(numbers):
    # BUG: chia cho len(numbers)+1 thay vì len(numbers).
    total = sum(numbers)
    return total / (len(numbers) + 1)


def maximum(numbers):
    best = numbers[0]
    for n in numbers[1:]:
        if n > best:
            best = n
    return best
