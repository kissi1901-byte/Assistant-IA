r"""Numéro de version de Mon Assistant.

Pour publier une mise à jour : augmenter VERSION, lancer installateur\construire.ps1,
puis créer sur GitHub une « Release » nommée v<VERSION> (ex. v0.1.2) avec le fichier
MonAssistant-Installation.zip. Les PC installés la récupèrent tout seuls.
"""
VERSION = "0.1.1"
DEPOT = "kissi1901-byte/Assistant-IA"  # dépôt GitHub où sont publiées les versions


def as_tuple(v):
    """'v0.1.10' -> (0, 1, 10) ; ce qui n'est pas un numéro compte pour 0."""
    out = []
    for part in str(v).strip().lstrip("vV").split("."):
        digits = "".join(ch for ch in part if ch.isdigit())
        out.append(int(digits) if digits else 0)
    return tuple(out + [0] * (3 - len(out)))
