"""Circuit-SAT discriminator for independent sign pins and exogenous A waveforms."""
from itertools import product


def satisfiable(first, second):
    # Two unit clauses, each sign bit independently negates its literal.
    return any((x ^ first) and (x ^ second) for x in (0, 1))


def main():
    inputs = list(product((0, 1), repeat=2))
    signs = {tuple(row[i] for row in inputs) for i in (0, 1)}
    reach = signs.copy()
    while True:
        extended = reach.copy()
        for b in reach:
            for a in (0, 1):
                extended.add(tuple(1 - (a & bit) for bit in b))
                extended.add(tuple(1 - (a | bit) for bit in b))
                extended.add((1 - a,) * len(inputs))
        if extended == reach:
            break
        reach = extended
    target = tuple(map(int, (satisfiable(*row) for row in inputs)))
    assert target == (1, 0, 0, 1)
    assert len(reach) == 6 and target not in reach
    for pin in (0, 1):
        pair = next((p, q) for p, q in product(range(4), repeat=2)
                    if inputs[p][pin] == inputs[q][pin] and target[p] != target[q])
        print("pin", pin, "cannot distinguish", inputs[pair[0]], inputs[pair[1]])
    print("Reachable tables:", sorted(reach), "required SAT table:", target)


if __name__ == "__main__":
    main()
