"""Operation cases for units-golden, with expectations from an exact oracle (Python fractions) over vocabulary/si.json.
Usage: python3 tools/operations.py <units-golden root> <out.jsonl>"""
import json, sys, itertools
from fractions import Fraction as F

root, out = sys.argv[1], sys.argv[2]
voc = json.load(open(f"{root}/vocabulary/si.json"))["vocabulary"]

def parse_dim(t):
    if t == "1": return {}
    d = {}
    for part in t.split("·"):
        name, _, e = part.partition("^")
        d[name] = d.get(name, 0) + (int(e) if e else 1)
    return {k: v for k, v in d.items() if v}

def dim_text(d):
    d = {k: v for k, v in d.items() if v}
    if not d: return "1"
    return "·".join(k if v == 1 else f"{k}^{v}" for k, v in sorted(d.items()))

def factor(f): return F(10) ** f if isinstance(f, int) else F(f)

# symbol -> (dimension, factor to the base unit)
units = {}
for entry in voc:
    dim = parse_dim(entry["dimension"])
    if len(dim) == 1 and list(dim.values())[0] == 1 and entry["dimension"] in dim:
        units[entry["dimension"]] = (dim, F(1))
    for sym, f in entry["units"]:
        units[sym] = (dim, factor(f))
units[""] = ({}, F(1))

def q(text):
    """A quantity as the plain codec reads `amount symbol`: (dimension, exact value in the base unit)."""
    amount, _, sym = text.partition(" ")
    dim, f = units[sym]
    return dim, F(amount) * f

def decimal(v):
    """Whether a rational has a finite decimal form."""
    d = v.denominator
    for p in (2, 5):
        while d % p == 0: d //= p
    return d == 1

def val(dim, v): return {"dimension": dim_text(dim), "value": str(v.numerator) if v.denominator == 1 else f"{v.numerator}/{v.denominator}"}

def round_mode(x, mode):
    """`x` rounded to an integer by a mode."""
    fl = x.numerator // x.denominator
    if x == fl: return fl
    ce = fl + 1
    if mode == "floor": return fl
    if mode == "ceil": return ce
    if mode == "to-zero": return fl if x > 0 else ce
    if mode == "from-zero": return ce if x > 0 else fl
    diff = x - fl
    if diff < F(1, 2): return fl
    if diff > F(1, 2): return ce
    return {"half-ceil": ce, "half-floor": fl, "half-to-zero": fl if x > 0 else ce, "half-from-zero": ce if x > 0 else fl,
            "half-even": fl if fl % 2 == 0 else ce, "half-odd": fl if fl % 2 != 0 else ce}[mode]

def mul_dim(a, b, s=1): return {k: a.get(k, 0) + s * b.get(k, 0) for k in set(a) | set(b)}

cases = []
def case(about, op, args, expect, **extra):
    cases.append({"about": about, "op": op, "args": args, **extra, "features": ["operations"], "expect": expect})

def same(a, b): return dim_text(a[0]) == dim_text(b[0])

# sums and differences
for a, b in [("1 km", "500 m"), ("1 mi", "1 ft"), ("1 h", "30 min"), ("1 lb", "1 kg"), ("-2.5 km", "2500 m"), ("0 m", "3 nm"),
             ("1e-900 m", "1 m"), ("1 m", "1 s"), ("1.5 N", "2 J")]:
    x, y = q(a), q(b)
    case(f"{a} + {b}", "sum", [a, b], val(x[0], x[1] + y[1]) if same(x, y) else "refused")
    case(f"{a} - {b}", "subtract", [a, b], val(x[0], x[1] - y[1]) if same(x, y) else "refused")
# products and quotients
for a, b in [("2 m", "3 m"), ("1.5 km", "2 h"), ("3 N", "2 m"), ("4 s", "2 Hz"), ("1 mi", "1 ft"), ("0 m", "5 s")]:
    x, y = q(a), q(b)
    case(f"{a} × {b}", "multiply", [a, b], val(mul_dim(x[0], y[0]), x[1] * y[1]))
for a, b in [("6 m", "3 s"), ("1 km", "4 h"), ("1 m", "3 s"), ("1 m", "0 s"), ("0 m", "2 s"), ("1 mi", "1 h"), ("1 km", "3 min"), ("3 km", "3 h")]:
    x, y = q(a), q(b)
    # exact for every divisor but zero: what has no finite decimal goes into the unit's factor
    e = "division-by-zero" if y[1] == 0 else val(mul_dim(x[0], y[0], -1), x[1] / y[1])
    case(f"{a} ÷ {b}", "divide", [a, b], e)
# quotients and powers converted into a unit: exact where the amount there is a decimal, whatever the arguments' units
def unit_of(u):
    """A unit's dimension and factor: a symbol, or a quotient of two (`km/h`)."""
    if "/" not in u: return units[u]
    (nd, nf), (dd, df) = (units[p] for p in u.split("/"))
    return mul_dim(nd, dd, -1), nf / df

def converted(dim, v, u):
    ud, uf = unit_of(u)
    if dim_text(ud) != dim_text(dim): return "refused"
    return val(dim, v) if decimal(v / uf) else "non-terminating"
for a, b, u in [("1 km", "3 min", "km/h"), ("1000 m", "180 s", "km/h"), ("1 km", "3 min", "m/s"), ("1 mi", "1 h", "km/h"),
                ("100 km", "2 h", "km/h"), ("1 km", "4 h", "m/s"), ("1 km", "0 h", "km/h")]:
    x, y = q(a), q(b)
    e = "division-by-zero" if y[1] == 0 else converted(mul_dim(x[0], y[0], -1), x[1] / y[1], u)
    case(f"{a} ÷ {b} in {u}", "divide", [a, b], e, unit=u)
for a, n, u in [("3 min", -1, "Hz"), ("180 s", -1, "Hz"), ("4 ms", -1, "kHz"), ("7 min", -1, "Hz")]:
    x = q(a)
    case(f"{a} to the power {n} in {u}", "pow", [a], converted({k: v * n for k, v in x[0].items()}, x[1] ** n, u), n=n, unit=u)
# conversion, exact and rounded
for a, u in [("1 mi", "km"), ("1 h", "min"), ("90 min", "h"), ("1 m", "ft"), ("1 kg", "lb"), ("1 m", "s"), ("2.5 km", "m")]:
    x, (ud, uf) = q(a), units[u]
    if dim_text(ud) != dim_text(x[0]): e = "refused"
    else: e = val(x[0], x[1]) if decimal(x[1] / uf) else "non-terminating"
    case(f"{a} in {u}", "convert", [a], e, unit=u)
for a, u, s, m in [("1 m", "ft", 2, "half-even"), ("1 m", "ft", 0, "floor"), ("1 m", "ft", 0, "ceil"), ("-1 m", "ft", 1, "to-zero"),
                   ("-1 m", "ft", 1, "from-zero"), ("2.5 m", "m", 0, "half-even"), ("3.5 m", "m", 0, "half-even"),
                   ("2.5 m", "m", 0, "half-odd"), ("-2.5 m", "m", 0, "half-ceil"), ("-2.5 m", "m", 0, "half-floor"),
                   ("-2.5 m", "m", 0, "half-to-zero"), ("-2.5 m", "m", 0, "half-from-zero"), ("1 kg", "lb", 3, "half-even")]:
    x, (ud, uf) = q(a), units[u]
    n = round_mode(x[1] / uf * F(10) ** s, m)
    case(f"{a} in {u} to {s} decimals, {m}", "convertRounded", [a], val(x[0], F(n, 10 ** s) * uf), unit=u, scale=s, mode=m)
# comparison, min and max
for a, b in [("1 km", "999 m"), ("1 ft", "0.3048 m"), ("-1 mi", "-1 km"), ("0 m", "0 km"), ("1 h", "3601 s"), ("1 m", "1 s")]:
    x, y = q(a), q(b)
    if not same(x, y):
        case(f"compare {a} with {b}", "compare", [a, b], "refused"); continue
    case(f"compare {a} with {b}", "compare", [a, b], (x[1] > y[1]) - (x[1] < y[1]))
    case(f"min of {a} and {b}", "min", [a, b], val(x[0], min(x[1], y[1])))
    case(f"max of {a} and {b}", "max", [a, b], val(x[0], max(x[1], y[1])))
# ratios: dimensionless results
for a, b in [("1 km", "250 m"), ("1 m", "3 m"), ("1 m", "0 m"), ("1 mi", "1 km"), ("1 h", "1 min"), ("1 m", "1 s")]:
    x, y = q(a), q(b)
    if not same(x, y): e = "refused"
    elif y[1] == 0: e = "division-by-zero"
    else: e = val({}, x[1] / y[1]) if decimal(x[1] / y[1]) else "non-terminating"
    case(f"{a} / {b}", "ratio", [a, b], e)
# powers
for a, n in [("2 m", 3), ("2 m", -1), ("3 m", -1), ("0 m", -1), ("0 m", 0), ("1.5 km", 2), ("5 s", 0), ("2 h", -1), ("3 h", -1), ("1 mi", 2)]:
    x = q(a)
    if x[1] == 0 and n < 0: e = "division-by-zero"
    else:
        # exact as divide: what has no finite decimal goes into the unit's factor
        e = val({k: v * n for k, v in x[0].items()}, x[1] ** n)
    case(f"{a} to the power {n}", "pow", [a], e, n=n)
# rounding to a quantum
for a, qu, m in [("1.234 m", "0.01 m", "half-even"), ("1.235 m", "0.01 m", "half-even"), ("1.245 m", "0.01 m", "half-even"),
                 ("-1.235 m", "0.01 m", "half-from-zero"), ("17 min", "5 min", "floor"), ("17 min", "0.25 h", "ceil"),
                 ("1 m", "0 m", "half-even"), ("1 m", "-1 cm", "half-even"), ("1 m", "1 s", "floor")]:
    x, y = q(a), q(qu)
    if not same(x, y): e = "refused"
    elif y[1] <= 0: e = "out-of-domain"
    else: e = val(x[0], round_mode(x[1] / y[1], m) * y[1])
    case(f"{a} rounded to {qu}, {m}", "round", [a, qu], e, mode=m)

def largest_remainder(size, ws):
    total = sum(ws)
    floors = [size * w // total for w in ws]
    rests = [size * w % total for w in ws]
    order = sorted(range(len(ws)), key=lambda i: (-rests[i], i))
    for i in order[: size - sum(floors)]: floors[i] += 1
    return floors

def allocation(x, qu, ratios):
    if not same(x, qu): return "refused"
    if qu[1] <= 0: return "out-of-domain"
    n = x[1] / qu[1]
    if n.denominator != 1: return "out-of-domain"
    # all-zero weights are an invalid parameter (a zero divisor is a quantity): out-of-domain, like a zero quantum
    if sum(ratios) == 0: return "out-of-domain"
    sign = -1 if n < 0 else 1
    return [val(x[0], sign * s * qu[1]) for s in largest_remainder(abs(n.numerator), ratios)]
for a, qu, rs in [("1 m", "1 mm", [1, 1, 1]), ("-1 m", "1 mm", [1, 1, 1]), ("100 m", "1 cm", [1, 2, 3, 4]), ("1 km", "1 m", [0, 3, 0]),
                  ("10 m", "3 m", [1, 1]), ("1 m", "1 mm", [0, 0]), ("1 h", "1 min", [2, 1]), ("0 m", "1 mm", [1, 1])]:
    case(f"{a} allocated by {rs} in quanta of {qu}", "allocate", [a, qu], allocation(q(a), q(qu), rs), ratios=rs)
for a, qu, n in [("1 m", "1 mm", 3), ("10 m", "1 m", 4), ("1 h", "1 s", 7), ("-10 m", "1 m", 3)]:
    case(f"{a} split in {n} parts in quanta of {qu}", "split", [a, qu], allocation(q(a), q(qu), [1] * n), parts=n)
# sums of several terms: the same outcome in every order
for terms in [["1 km", "1 m", "1 mm"], ["1e-900 m", "1 m", "-1e-900 m"], ["1 h", "-60 min", "1 s"], ["1 mi", "1 ft", "1 in", "1 yd"],
              ["1 m", "1 s", "1 m"]]:
    xs = [q(t) for t in terms]
    e = val(xs[0][0], sum(x[1] for x in xs)) if all(same(xs[0], x) for x in xs) else "refused"
    case(f"sum of {terms}, in every order", "sumAll", terms, e)

# Equal values, same outcome: each case again with its quantities written in other units of their dimension.
by_dimension = {}
for sym, (dim, f) in units.items():
    if sym: by_dimension.setdefault(dim_text(dim), []).append((sym, f))

def decimal_text(v):
    """A rational with a finite decimal form, written as a decimal; None past 30 digits."""
    if not decimal(v): return None
    k = 0
    while (v * 10 ** k).denominator != 1: k += 1
    n = v * 10 ** k
    digits = str(abs(n.numerator)).rjust(k + 1, "0")
    if len(digits) > 30: return None
    whole, frac = digits[: len(digits) - k], digits[len(digits) - k :]
    t = whole + ("." + frac if k else "")
    if k: t = t.rstrip("0").rstrip(".")
    return ("-" if n < 0 else "") + t

def rewritings(text):
    """Other writings of a quantity's value, in other units of its dimension, in vocabulary order."""
    amount, _, sym = text.partition(" ")
    dim, v = q(text)
    out = []
    for other, f in by_dimension.get(dim_text(dim), []):
        if other == sym: continue
        t = decimal_text(v / f)
        if t is not None: out.append(f"{t} {other}")
    return out

variants = []
for c in cases:
    options = [rewritings(a) for a in c["args"]]
    # the plainest other writing of each argument, then a second one: two variants a case at most
    for i in range(2):
        args = [o[min(i, len(o) - 1)] if o else a for a, o in zip(c["args"], options)]
        if args == c["args"] or any(args == v["args"] for v in variants if v["about"].startswith(c["about"] + ",")): continue
        variants.append({**c, "about": f"{c['about']}, written {' and '.join(args)}", "args": args})
cases += variants

with open(out, "w") as f:
    for c in cases: f.write(json.dumps(c, ensure_ascii=False) + "\n")
print(len(cases), "cases")
