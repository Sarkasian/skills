from basket import pricing


def invoice_total(lines):
    return pricing.compute_total([l["amount"] for l in lines], 0.0)
