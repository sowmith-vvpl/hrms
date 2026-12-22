"""Rupee amounts for letters: Indian digit grouping and words, in the wording the company uses.

    328000 -> "3,28,000"  and  "Three Lakh and Twenty-Eight Thousand Only"
"""

_ONES = (
    "", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine", "Ten", "Eleven", "Twelve",
    "Thirteen", "Fourteen", "Fifteen", "Sixteen", "Seventeen", "Eighteen", "Nineteen",
)
_TENS = ("", "", "Twenty", "Thirty", "Forty", "Fifty", "Sixty", "Seventy", "Eighty", "Ninety")

# Indian place values, largest first: crore, lakh, thousand, then the last three digits
_GROUPS = ((10_000_000, "Crore"), (100_000, "Lakh"), (1_000, "Thousand"))

MAX_AMOUNT = 999_99_99_999  # 99 crore 99 lakh ... keeps the words readable on one line


def _below_hundred(n: int) -> str:
    if n < 20:
        return _ONES[n]
    tens, ones = divmod(n, 10)
    return _TENS[tens] + (f"-{_ONES[ones]}" if ones else "")


def _below_thousand(n: int) -> str:
    hundreds, rest = divmod(n, 100)
    parts = []
    if hundreds:
        parts.append(f"{_ONES[hundreds]} Hundred")
    if rest:
        parts.append(_below_hundred(rest))
    return " ".join(parts)


def format_indian(amount: int) -> str:
    """328000 -> '3,28,000'"""
    digits = str(int(amount))
    if len(digits) <= 3:
        return digits
    head, tail = digits[:-3], digits[-3:]
    groups = []
    while len(head) > 2:
        groups.insert(0, head[-2:])
        head = head[:-2]
    if head:
        groups.insert(0, head)
    return ",".join(groups + [tail])


def amount_in_words(amount: int) -> str:
    """328000 -> 'Three Lakh and Twenty-Eight Thousand Only'.

    The place values (crore / lakh / thousand / the rest) are joined with spaces and "and" goes
    before the last one, so 500000 is 'Five Lakh Only' and 328500 is
    'Three Lakh Twenty-Eight Thousand and Five Hundred Only'.
    """
    amount = int(amount)
    if amount <= 0 or amount > MAX_AMOUNT:
        raise ValueError("The amount is outside the range that can be written in words")

    parts = []
    remaining = amount
    for size, name in _GROUPS:
        count, remaining = divmod(remaining, size)
        if count:
            parts.append(f"{_below_hundred(count)} {name}")
    if remaining:
        parts.append(_below_thousand(remaining))

    if len(parts) > 1:
        parts[-1] = f"and {parts[-1]}"
    return " ".join(parts) + " Only"
