"""Test runner thuần Python (không cần pytest). Exit 0 nếu pass hết, 1 nếu có fail."""

import calc


def check(name, got, want):
    ok = got == want
    print(f"{'PASS' if ok else 'FAIL'} {name}: got {got!r} want {want!r}")
    return ok


def main():
    results = [
        check("add", calc.add(2, 3), 5),
        check("average", calc.average([2, 4]), 3),
        check("maximum", calc.maximum([1, 5, 2]), 5),
    ]
    raise SystemExit(0 if all(results) else 1)


if __name__ == "__main__":
    main()
