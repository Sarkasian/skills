"""Id columns and the values repeated in them."""


def id_columns(header):
    return [name for name in header if name == "id" or name.endswith("_id")]


def duplicates(header, rows):
    out = {}
    for name in id_columns(header):
        i = header.index(name)
        seen = {}
        for number, row in enumerate(rows, 1):
            if row[i] != "":
                seen.setdefault(row[i], []).append(number)
        out[name] = {value: numbers for value, numbers in seen.items() if len(numbers) > 1}
    return out
