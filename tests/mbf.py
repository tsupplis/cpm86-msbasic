"""Exact double-precision MBF multiply and divide, independent of the interpreter.

An MBF double is 7 mantissa bytes (little endian, bit 55 replaced by the
sign) and an exponent byte biased by 128. The value is 0.1m * 2^(e-128).
Exponent 0 is zero. Results round to nearest, ties to even.
"""
from fractions import Fraction
import random

ZERO = bytes(8)


def pack(sign, mantissa, exponent):
    assert 1 << 55 <= mantissa < 1 << 56 and 1 <= exponent <= 255
    data = bytearray(mantissa.to_bytes(7, "little"))
    data[6] = data[6] & 0x7F | sign << 7
    return bytes(data) + bytes([exponent])


def unpack(data):
    """Return (sign, exact magnitude). The magnitude of zero is 0."""
    if data[7] == 0:
        return 0, Fraction(0)
    mantissa = int.from_bytes(data[:7], "little") | 1 << 55
    return data[6] >> 7, Fraction(mantissa) * Fraction(2) ** (data[7] - 184)


def rounded(sign, value):
    """Pack an exact magnitude. Overflow gives the largest magnitude."""
    if value == 0:
        return ZERO
    exponent = 184
    while value >= 1 << 56:
        value /= 2
        exponent += 1
    while value < 1 << 55:
        value *= 2
        exponent -= 1
    mantissa = value.numerator // value.denominator
    rest = value - mantissa
    if rest > Fraction(1, 2) or rest == Fraction(1, 2) and mantissa & 1:
        mantissa += 1
        if mantissa == 1 << 56:
            mantissa >>= 1
            exponent += 1
    if exponent < 1:
        return ZERO
    if exponent > 255:
        return pack(sign, (1 << 56) - 1, 255)
    return pack(sign, mantissa, exponent)


def product(a, b):
    (sa, va), (sb, vb) = unpack(a), unpack(b)
    return rounded(sa ^ sb, va * vb)


def quotient(a, b):
    (sa, va), (sb, vb) = unpack(a), unpack(b)
    return rounded(sa ^ sb, va / vb)


def check(name, pairs, results):
    """Compare RES.DAT of npxpce.py, a product and a quotient per pair."""
    if len(results) != 16 * len(pairs):
        raise SystemExit(f"{name}: {len(results)} result bytes for {len(pairs)} cases")
    for i, (a, b) in enumerate(pairs):
        for op, got, want in (("*", results[16*i:16*i+8], product(a, b)),
                              ("/", results[16*i+8:16*i+16], quotient(a, b))):
            # 3.23 takes the sign of a division overflow from a quotient byte.
            if op == "/" and want[7] == 255:
                got = got[:6] + bytes([got[6] | want[6] & 0x80]) + got[7:]
            # Only the exponent byte of a zero is defined.
            if got != want and (got[7] or want[7]):
                raise SystemExit(f"{name} case {i}: {a.hex()} {op} {b.hex()} = {got.hex()}, "
                                 f"expected {want.hex()}")


def operands(count, seed=1987):
    """Operand pairs: rounding ties, carries, sparse and dense mantissas, range limits."""
    rng = random.Random(seed)
    top, full = 1 << 55, (1 << 56) - 1

    def sparse():
        value = top
        for _ in range(rng.randint(0, 4)):
            value |= 1 << rng.randrange(55)
        return value

    def dense():
        return full ^ (sparse() ^ top)

    def odd(bits):
        """An odd integer of exactly this many bits, as a normalized mantissa."""
        value = rng.getrandbits(bits) | 1 | 1 << bits - 1
        return value << 56 - bits

    def middle():
        return rng.randint(100, 156)

    pairs = []
    # Results at and across both ends of the exponent range.
    for ea, eb in ((1, 1), (1, 128), (1, 129), (2, 128), (128, 255), (129, 255), (255, 255),
                   (255, 1), (1, 255), (64, 64), (64, 65), (65, 65), (192, 192), (192, 193),
                   (128, 1), (129, 1), (127, 255), (255, 127), (255, 128), (1, 127)):
        for ma, mb in ((top, top), (full, full), (top, full), (full, top), (full, top + 1)):
            pairs.append((pack(0, ma, ea), pack(1, mb, eb)))
    while len(pairs) < count:
        kind = len(pairs) % 5
        if kind == 0:
            ma, mb = rng.randrange(top, full + 1), rng.randrange(top, full + 1)
        elif kind == 1:
            ma, mb = sparse(), sparse()
        elif kind == 2:
            ma, mb = dense(), rng.choice((sparse, dense))()
        elif kind == 3:
            # An odd product of 57 or 58 bits: an exact tie or one bit from it.
            bits = rng.randint(2, 55)
            ma, mb = odd(bits), odd(rng.choice((57, 58)) - bits)
        else:
            # A divisor times an exact or near-tie quotient.
            mb = odd(rng.randint(1, 28))
            q = rng.randrange(1 << 27, 1 << 28) | rng.randint(0, 1)
            ma = (mb >> (mb & -mb).bit_length() - 1) * q
            ma <<= 56 - ma.bit_length()
        pairs.append((pack(rng.getrandbits(1), ma, middle()), pack(rng.getrandbits(1), mb, middle())))
    return pairs
