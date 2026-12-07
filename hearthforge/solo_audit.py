"""Inventaire local des decks solo. Usage : python -m hearthforge.solo_audit."""

from collections import Counter, defaultdict
import re

from hearthforge.core.database import Database
from hearthforge.core.catalog_duel import SummonPool
from hearthforge.core.solo_readiness import inspect_deck
from hearthforge.core.models import plain_text


def _effect_signature(text: str) -> str:
    normalized = plain_text(text).casefold().replace("’", "'").replace("\u00a0", " ")
    normalized = re.sub(r"\$#?\d+|#\d+|\{\d+\}", "{n}", normalized)
    normalized = re.sub(r"(?<!\w)\d+(?:/\d+)?(?!\w)", "{n}", normalized)
    return " ".join(normalized.split()) or "(texte absent)"


def build_report(database: Database) -> str:
    decks = database.list_decks()
    catalog = database.all_cards()
    lines = ["Compatibilité des decks solo", ""]
    blocked_decks = 0
    recurring = Counter()
    compiled = {}
    missing_by_deck = Counter()
    direct_missing = set()
    excluded_pool_cards = set()
    excluded_pool_by_deck = {}
    pool_sets: dict[tuple[SummonPool, frozenset[str]], set[str]] = defaultdict(set)
    card_pool_decks: dict[str, set[str]] = defaultdict(set)
    for deck in decks:
        missing_effects = set()
        pool_blockers = {}
        _, issues, _ = inspect_deck(
            deck, catalog, missing_effects=missing_effects, compiled=compiled, pool_blockers=pool_blockers,
        )
        for group, blockers in pool_blockers.items():
            pool_sets[group, frozenset(blockers)].add(deck.name)
            excluded_pool_cards.update(blockers)
            excluded_pool_by_deck.setdefault(deck.id, set()).update(blockers)
            for key in blockers:
                card_pool_decks[key].add(deck.name)
        missing_by_deck.update(missing_effects)
        blocked_decks += bool(issues)
        copies = Counter(deck.card_ids)
        direct = missing_effects.intersection(copies)
        direct_missing.update(direct)
        blocked = sum(copies[key] for key in issues)
        excluded_count = len(excluded_pool_by_deck.get(deck.id, ()))
        lines.append(f"{deck.name} — {blocked}/{len(deck.card_ids)} cartes bloquées; "
                     f"{excluded_count} cartes écartées des générations aléatoires")
        lines.append(f"  Effets manquants dans la liste : {len(direct)}. "
                     f"Cartes non compilées dans les groupes de génération : {len(missing_effects - direct)}.")
        for key, issue in issues.items():
            if key == "deck":
                lines.append(f"  {issue}")
                continue
            card = catalog.get(key)
            lines.append(f"  {copies[key]} × {card.name if card else key} [{key}] — {issue}")
            recurring[key] += 1
        lines.append("")
    lines.extend((
        f"Decks prêts : {len(decks) - blocked_decks}/{len(decks)}",
        f"Cartes distinctes compilées avec succès : {sum(card is not None for card in compiled.values())}.",
        f"Cartes des listes dont l’effet manque : {len(direct_missing)}.",
        f"Cartes écartées des pools aléatoires : {len(excluded_pool_cards)}.",
        f"Occurrences répétées entre les decks et les pools : {missing_by_deck.total() - len(missing_by_deck)}.",
        "", "Blocages communs",
    ))
    for key, count in recurring.most_common():
        if count > 1:
            card = catalog.get(key)
            lines.append(f"  {count} decks — {card.name if card else key} [{key}]")
    lines.extend(("", "Groupes partagés avec le moins d’effets à intégrer"))
    ranked = sorted(pool_sets.items(), key=lambda entry: (len(entry[0][1]), -len(entry[1]), str(entry[0][0])))
    for (group, blockers), affected in ranked[:15]:
        kind, cost = group if isinstance(group, tuple) else ("serviteurs", group)
        examples = ", ".join(sorted(blockers)[:6])
        lines.append(f"  {kind} ({cost}) — {len(blockers)} cartes, {len(affected)} decks — {examples}")
    signatures: dict[str, set[str]] = defaultdict(set)
    for key in missing_by_deck:
        card = catalog.get(key)
        signatures[_effect_signature(card.text if card else "")].add(key)
    lines.extend(("", "Familles d’effets exclues des pools (signatures communes, triées par impact)"))
    ranked_signatures = sorted(
        signatures.items(),
        key=lambda entry: (
            -len(entry[1] & direct_missing),
            -len(set().union(*(card_pool_decks[key] for key in entry[1]))),
            -len(entry[1]), entry[0],
        ),
    )
    for signature, keys in ranked_signatures[:30]:
        affected = set().union(*(card_pool_decks[key] for key in keys))
        examples = ", ".join(sorted(keys)[:5])
        lines.append(
            f"  {len(keys)} cartes — {len(keys & direct_missing)} dans les decks, "
            f"{len(affected)} decks touchés — {signature[:150]} — {examples}"
        )
    return "\n".join(lines)


def main() -> None:
    database = Database(readonly=True)
    try:
        print(build_report(database))
    finally:
        database.close()


if __name__ == "__main__":
    main()
