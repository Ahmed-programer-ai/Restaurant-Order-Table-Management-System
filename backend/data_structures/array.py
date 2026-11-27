"""Array operations intentionally use Python's built-in dynamic list."""


def to_array(values):
    return list(values)


def find_index(values, predicate):
    for index, value in enumerate(values):
        if predicate(value):
            return index
    return -1
