"""Cartes et decks originaux du duel de la Taverne Arcane."""

from dataclasses import dataclass


@dataclass(frozen=True)
class DuelCard:
    name: str
    cost: int
    description: str
    attack: int = 0
    health: int = 0
    effect: str = ""
    guard: bool = False


CARDS = {
    "runner": DuelCard("Coursière d’étincelles", 1, "Unité", 2, 1),
    "keeper": DuelCard("Gardien de la lanterne", 2, "Garde : les attaques adverses doivent cibler une unité avec Garde.", 2, 3, guard=True),
    "cinder": DuelCard("Cendrier ambulant", 3, "Unité", 4, 2),
    "bell": DuelCard("Cloche de fournaise", 2, "Inflige 3 dégâts à la première unité adverse. Si le plateau adverse est vide, inflige 1 dégât direct.", effect="flare"),
    "smith": DuelCard("Forgeronne du foyer", 2, "Unité", 3, 2),
    "ash": DuelCard("Pacte des cendres", 1, "La première unité de ton plateau gagne 2 points d’attaque.", effect="rally"),
    "watcher": DuelCard("Veilleuse des quais", 1, "Garde : les attaques adverses doivent cibler une unité avec Garde.", 1, 3, guard=True),
    "weaver": DuelCard("Tisseur de brouillard", 2, "Unité", 1, 5),
    "heron": DuelCard("Héron d’argent", 2, "Unité", 3, 2),
    "fog": DuelCard("Nappe mouvante", 1, "La première unité de ton plateau gagne 2 points de vie.", effect="mend"),
    "barge": DuelCard("Sentinelle de la barge", 3, "Unité", 3, 5),
    "spring": DuelCard("Source de minuit", 2, "Récupère 3 points d’endurance, jusqu’au maximum de 20.", effect="restore"),
}


def _deck(neutral: tuple[str, ...], signature: tuple[str, ...]) -> tuple[str, ...]:
    return neutral * 2 + signature * 2


PRESETS = {
    "BRAISE": ("Braise", _deck(("runner", "keeper"), ("cinder", "bell", "smith", "ash", "heron", "spring"))),
    "BRUME": ("Brume", _deck(("runner", "keeper"), ("watcher", "weaver", "heron", "fog", "barge", "spring"))),
}
DUEL_RULES = "taverne"
