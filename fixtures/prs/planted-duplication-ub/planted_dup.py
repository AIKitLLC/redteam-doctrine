"""Planted duplication fixture: two structurally identical functions.

Only local names, literals, and the compared threshold differ; the call
names, operators, and tree shape are identical, so dryer should score
the pair at (or near) 1.0.
"""


def summarize_orders(rows):
    total = 0
    count = 0
    running = []
    for row in rows:
        if row > 10:
            total = total + row
            count = count + 1
            running.append(total)
        else:
            running.append(0)
    average = total / count if count > 0 else 0
    label = "orders"
    summary = (label, running, average)
    return summary


def summarize_refunds(entries):
    amount = 0
    seen = 0
    history = []
    for entry in entries:
        if entry > 99:
            amount = amount + entry
            seen = seen + 1
            history.append(amount)
        else:
            history.append(0)
    mean = amount / seen if seen > 0 else 0
    kind = "refunds"
    packet = (kind, history, mean)
    return packet
