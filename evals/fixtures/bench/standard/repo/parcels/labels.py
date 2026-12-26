LABELS = {"letter": "LETTER", "small": "SMALL PARCEL", "large": "LARGE PARCEL"}


def label(parcel_class):
    return LABELS[parcel_class]
