import re


def only_digits(value: str) -> str:
    if not isinstance(value, str):
        return ''
    return re.sub(r'\D', '', value)


def canonical_cpf(value: str) -> str:
    """Return CPF with exactly 11 digits (left-padded with zeros)."""
    digits = only_digits(value)
    return digits.zfill(11) if digits else ''


def cpf_variants(value: str) -> tuple[str, str]:
    """Return (padded_11_digits, stripped_leading_zeros_variant).

    Some legacy databases store CPFs without leading zeros; use both forms in queries.
    """
    padded = canonical_cpf(value)
    stripped = re.sub(r'^0+', '', padded) or '0'
    return padded, stripped


