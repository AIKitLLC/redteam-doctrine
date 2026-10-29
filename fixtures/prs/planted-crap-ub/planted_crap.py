"""Planted CRAP fixture: one high-complexity function, deliberately untested."""


def complex_decision(a, b, c, d):
    total = 0
    if a > 0 and b > 0:
        total += 1
    elif a > 0 or c > 0:
        total += 2
    else:
        total -= 1
    if b < 10 and c < 10:
        total += 3
    elif b < 10 or d < 10:
        total += 4
    for i in range(a):
        if i % 2 == 0 and i > 3:
            total += i
        elif i % 3 == 0 or i == 1:
            total -= i
        else:
            total += 1
    while d > 0:
        if d % 2 == 0 and total > 0:
            total += d
        elif d % 5 == 0 or total < 0:
            total -= d
        d -= 1
    if total > 100 and a > 5:
        total = total * 2
    elif total > 50 or b > 5:
        total = total + 10
    if total < 0 and c > 0:
        total = 0
    elif total == 0 or d == 0:
        total = 1
    return total
