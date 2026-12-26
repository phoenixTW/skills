from parcels.rules import CLASSES, classify


def summarize(parcels):
    counts = {name: 0 for name in CLASSES}
    for weight_g, longest_cm in parcels:
        counts[classify(weight_g, longest_cm)] += 1
    return counts
