"""Small helper functions for data work."""

print("mytools is being loaded")

def mean(values):
    return sum(values) / len(values)

def normalize(values):
    lo, hi = min(values), max(values)
    return [(v - lo) / (hi - lo) for v in values]

if __name__ == "__main__":
    print("running mytools as a script")
    print(normalize([2, 4, 6]))
