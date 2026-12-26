CLASSES = ("letter", "small", "large")


def classify(weight_g, longest_cm):
    if weight_g <= 0 or longest_cm <= 0:
        raise ValueError("weight and length must be positive")
    if weight_g <= 100 and longest_cm <= 35:
        return "letter"
    if weight_g <= 2000 and longest_cm <= 60:
        return "small"
    return "large"
