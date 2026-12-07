"""Adversaire local. Il décide à partir du même état visible qu’un invité."""

from hearthforge.core.card_effects import CARDS, CLASS_POWERS, POWERS
from hearthforge.core.catalog_duel import TARGET_TRIBES
from hearthforge.core.engine import BOARD_CAPACITY, HERO_TARGET, OWN_HERO_TARGET, MAX_RESOLVE, attack_targets


def choose_action(state: dict, cards=CARDS) -> dict:
    viewer = state.get("viewer", 1)
    own, enemy = state["players"][viewer], state["players"][1 - viewer]
    revision = state["revision"]
    if state.get("rewind_available"):
        return {"kind": "keep_timeline", "revision": revision}
    if slots := state.get("earth_roar_slots"):
        index = max(range(len(slots)), key=lambda option: enemy["board"][slots[option]]["health"])
        return {"kind": "choose", "index": index, "revision": revision}
    if state.get("choices"):
        select = max if state.get("hand_choice_action") else min
        count = len(state["choices"]) - int(bool(state.get("refreshable_spells")))
        index = select(range(count), key=lambda index: cards[state["choices"][index]].cost)
        return {"kind": "choose", "index": index, "revision": revision}
    hidden = {index for index, unit in enumerate(enemy["board"])
              if unit.get("stealth") or unit.get("immune") or unit.get("dormant")}
    for index, unit in enumerate(own["board"]):
        card = cards[unit["card"]]
        options = unit.get("abilities", ())
        if options:
            prioritized = (0, 3, 2, 1)
            for option in prioritized:
                if option not in options:
                    continue
                _, effect = card.old_god_abilities[option]
                target = HERO_TARGET if effect.targets.endswith("_character") and not enemy.get("hero_immune") else None
                if target is None and effect.targets.endswith("_character"):
                    continue
                if effect.targets == "enemy_unit":
                    target = next((slot for slot in range(len(enemy["board"])) if slot not in hidden), None)
                    if target is None:
                        continue
                elif effect.targets == "friendly_unit":
                    target = next((f"own:{slot}" for slot, ally in enumerate(own["board"])
                                   if slot != index and not ally.get("dormant")
                                   and (effect.kind != "nzoth_mastery" or ally.get("deathrattle"))), None)
                    if target is None:
                        continue
                return {"kind": "old_god_ability", "revision": revision, "index": index, "option": option,
                        "target": target}
    silenced = {index for index, unit in enumerate(enemy["board"]) if unit.get("silenced") or unit.get("stolen_taunt")}
    granted_taunt = {index for index, unit in enumerate(enemy["board"]) if unit.get("granted_taunt")}
    targets = attack_targets((unit["card"] for unit in enemy["board"]), cards, hidden, silenced, granted_taunt,
                             ignore_taunt=own.get("ignores_taunt", False))
    best_score = 0
    best = {"kind": "end", "revision": revision}

    def consider(score: int, kind: str, index: int, target: int | str | list[int] | None = None,
                 *, option: int | None = None) -> None:
        if target == HERO_TARGET and enemy.get("hero_immune"):
            return
        nonlocal best, best_score
        if score > best_score:
            best_score = score
            best = {"kind": kind, "revision": revision, "index": index, "target": target}
            if option is not None:
                best["option"] = option

    hero_attack = own.get("hero_attack", 0)
    board_space = state.get("board_limit", BOARD_CAPACITY) - len(own["board"]) - len(own.get("locations", ()))
    for index, location in enumerate(own.get("locations", ())):
        location_card = cards[location["card"]]
        if location["ready"] and location_card.spell.kind == "elise_location":
            effects = set(location_card.spell.token.split(","))
            target = None
            if "copy" in effects:
                target = next((f"own:{slot}" for slot, ally in enumerate(own["board"])
                               if not ally.get("dormant")), None)
                if target is None:
                    continue
            consider(8 + location["durability"], "location", index, target)
        elif (location["ready"] and location_card.spell.kind == "summon_hand_size_demon_and_fight"
                and (board_space or location["durability"] == 1) and own["hand_count"]):
            consider(5 + own["hand_count"], "location", index)
    if hero_attack and not own.get("hero_attacked") and not own.get("hero_frozen"):
        for target in targets:
            if target == HERO_TARGET:
                defense = enemy["resolve"] + enemy["ward"] + enemy.get("armor", 0)
                consider(200 if hero_attack >= defense else 4 + hero_attack, "hero_strike", 0, target)
            else:
                defender = enemy["board"][target]
                if defender["attack"] >= own["resolve"] + own.get("armor", 0) + own["ward"]:
                    continue
                kills = not defender.get("shield") and hero_attack >= defender["health"]
                consider(hero_attack - defender["attack"] + (12 if kills else 0), "hero_strike", 0, target)

    for index, attacker in enumerate(own["board"]):
        if not attacker["ready"] or not attacker["attack"]:
            continue
        for target in targets:
            damage = attacker["attack"]
            if target == HERO_TARGET:
                if attacker.get("rush_only"):
                    continue
                defense = enemy["resolve"] + enemy["ward"] + enemy.get("armor", 0)
                consider(200 if damage >= defense else 5 + damage, "strike", index, target)
            else:
                defender = enemy["board"][target]
                kills = damage >= defender["health"]
                survives = attacker["health"] > defender["attack"]
                score = min(damage, defender["health"]) + (12 if kills else 0)
                score += 5 if survives else -4
                if target not in silenced and cards[defender["card"]].guard:
                    score += 5
                consider(score, "strike", index, target)

    costs = own.get("hand_costs", [cards[key].cost for key in own["hand"]])
    hand_targets = own.get("hand_battlecry_targets")
    resources = own.get("hand_resources", ["health" if cards[key].pays_health else "mana" for key in own["hand"]])
    available = {"health": own["resolve"] - 1, "corpses": own.get("corpses", 0), "mana": own["energy"]}
    for index, key in enumerate(own["hand"]):
        card = cards[key]
        if card.spell and card.spell.kind in {"shifting_scroll", "untransformed_shadow_of_demise"}:
            continue
        if card.prepared_turn is not None and card.prepared_turn == state.get("turn"):
            continue
        if card.preparable and card.prepared_turn is None and own["energy"] and costs[index] > 1:
            consider(1, "prepare", index)
        if own.get("minions_only") and card.effect:
            continue
        if costs[index] > available[resources[index]]:
            continue
        if (card.playable_on_enemy_board and HERO_TARGET in targets and len(own["hand"]) <= 8
                and len(enemy["board"]) + len(enemy.get("locations", ())) < state.get("board_limit", BOARD_CAPACITY)
                and any(ally["ready"] and ally["attack"] >= card.health for ally in own["board"])):
            consider(13, "play", index, f"enemy:{len(enemy['board'])}")
        if not card.effect and len(own["board"]) + len(own.get("locations", ())) < state.get("board_limit", BOARD_CAPACITY):
            score = 4 + card.attack + card.health + int(card.guard)
            battlecry = card.battlecry
            if card.options:
                affordable_options = [slot for slot, branch in enumerate(card.options)
                                      if branch.corpse_cost <= own.get("corpses", 0)]
                option = affordable_options[-1] if affordable_options else None
                bonus = card.options[option].amount if option is not None else 0
                consider(score + bonus, "play", index, option=option)
            elif battlecry and battlecry.kind == "fetid_devourer":
                rivals = sorted((slot for slot in range(len(enemy["board"])) if slot not in hidden),
                                key=lambda slot: enemy["board"][slot]["attack"], reverse=True)
                selected = rivals[:battlecry.amount]
                consider(score + 6 * len(selected), "play", index, selected or None)
            elif battlecry and battlecry.targets and (hand_targets is None or hand_targets[index]):
                rivals = [slot for slot in range(len(enemy["board"])) if slot not in hidden
                          and not battlecry.targets.startswith("friendly_")
                          and (battlecry.kind != "steal_by_source_health" or enemy["board"][slot]["health"] <= card.health)]
                allies = [slot for slot, ally in enumerate(own["board"]) if not ally.get("dormant")
                          and not battlecry.targets.startswith("enemy_")
                          and (battlecry.targets not in TARGET_TRIBES
                               or cards[ally["card"]].minion_types & {TARGET_TRIBES[battlecry.targets], "ALL"})
                          and (battlecry.targets != "friendly_deathrattle" or ally.get("deathrattle"))]
                beneficial = (battlecry.kind in {"heal", "heal_by_source_health", "buff_health", "grant_or_copy_reborn",
                                                 "buff_attack", "trigger_friendly_deathrattle", "buff_unit", "copy_target_minion"}
                              or (battlecry.kind == "temporary_attack" and battlecry.amount > 0))
                if battlecry.targets == "any_hero":
                    consider(score + max(0, enemy["resolve"] - battlecry.amount), "play", index, HERO_TARGET)
                    if own["resolve"] < battlecry.amount:
                        consider(score + battlecry.amount - own["resolve"], "play", index, "own_hero")
                elif beneficial:
                    for slot in allies:
                        ally = own["board"][slot]
                        value = int(ally["ready"]) if battlecry.kind == "temporary_attack" else ally["attack"]
                        consider(score + value, "play", index, f"own:{slot}")
                    if battlecry.targets == "any_character":
                        consider(score, "play", index, "own_hero")
                else:
                    if battlecry.targets.endswith("_character"):
                        defense = enemy["resolve"] + enemy.get("armor", 0) + enemy["ward"]
                        lethal = battlecry.kind in {"damage", "damage_and_armor", "heal_ally_or_damage_enemy"} and battlecry.amount >= defense
                        consider(200 if lethal else score, "play", index, HERO_TARGET)
                    for slot in rivals:
                        defender = enemy["board"][slot]
                        kindred_kill = (battlecry.kind == "kindred_attack_damage"
                                        and card.attack >= defender["health"] and not defender.get("shield"))
                        consider(score + (12 if kindred_kill else 1), "play", index, slot)
                    if not rivals and allies and battlecry.kind == "damage_target_survives_buff_self":
                        consider(score - battlecry.amount, "play", index, f"own:{allies[0]}")
                if not rivals and not allies and not battlecry.targets.endswith("_character"):
                    consider(score, "play", index)
            else:
                consider(score, "play", index)
        elif card.effect == "hero":
            consider(20, "play", index)
        elif card.effect == "location" and board_space:
            consider(6 + int(card.spell is not None), "play", index)
        elif card.effect == "weapon" and card.battlecry and card.battlecry.kind == "sulfuras_power":
            consider(13, "play", index)
        elif (card.effect == "location" and card.spell.kind == "summon_hand_size_demon_and_fight"
              and board_space >= 2 and len(own["hand"]) >= 3):
            consider(5 + len(own["hand"]), "play", index)
        elif card.effect == "flare":
            if enemy["board"]:
                defender = enemy["board"][0]
                consider(16 if defender["health"] <= 3 else 7, "play", index)
            elif enemy["resolve"] == 1 and not enemy["ward"]:
                consider(200, "play", index)
        elif card.effect in {"mend", "rally"} and own["board"]:
            consider(9 if own["board"][0]["ready"] else 5, "play", index)
        elif card.effect == "restore" and own["resolve"] <= state.get("max_health", MAX_RESOLVE) - 3:
            consider(15 if own["resolve"] <= 8 else 7, "play", index)
        elif card.effect == "coin" and own["energy"] + 1 in costs:
            consider(4, "play", index)
        elif card.spell and card.spell.kind == "add_token_to_hand":
            consider(3, "play", index)
        elif card.spell and card.spell.kind == "purifying_vines":
            for slot, defender in enumerate(enemy["board"]):
                if slot not in hidden and not defender.get("elusive") and defender["max_health"] <= card.spell.amount:
                    consider(12, "play", index, slot)
            for slot, ally in enumerate(own["board"]):
                if not any(ally.get(flag) for flag in ("dormant", "elusive")):
                    consider(4 + int(ally["ready"]), "play", index, f"own:{slot}")
        elif card.spell and card.spell.kind == "draw_and_summon_dreadseed":
            consider(5, "play", index)
        elif card.spell and card.spell.kind in {"summon", "schedule_summons", "encirclement", "overflowing_horn",
                                               "expendable_performers", "raging_felfiends"} and board_space:
            count = card.spell.extra if card.spell.kind == "encirclement" else card.spell.amount
            consider(3 + 2 * min(count, board_space), "play", index)
        elif card.spell and card.spell.kind == "draw_for_friendly_deaths":
            count = min(own.get("friendly_deaths_this_turn", 0), own["remaining"])
            if count:
                consider(3 * count, "play", index)
        elif card.spell and card.spell.kind == "flash_flood":
            rivals = [unit for unit in enemy["board"] if not unit.get("dormant")]
            if rivals:
                edge_count = min(len(rivals), 2)
                waves = 2 if index in {0, len(own["hand"]) - 1} else 1
                consider(3 + 3 * edge_count * waves, "play", index)
        elif card.spell and card.spell.kind == "broxigar_last_stand":
            losses = [
                sum(unit["health"] <= card.spell.amount and not any(
                    unit.get(flag) for flag in ("dormant", "immune", "shield")
                ) for unit in side["board"])
                for side in (enemy, own)
            ]
            if sum(losses):
                consider(4 + 5 * losses[0] - 3 * losses[1], "play", index)
        elif card.spell and card.spell.kind == "enduring_legacy":
            if not own.get("hero_attacked") and not own.get("hero_frozen"):
                consider(5, "play", index)
        elif card.spell and card.spell.kind == "void_soul" and board_space:
            consider(7, "play", index)
        elif card.spell and card.spell.kind in {"metamorphosis", "soul_immolation"}:
            consider(7, "play", index)
        elif card.spell and card.spell.kind == "enter_lost_city" and not own.get("lost_city_remaining"):
            consider(13, "play", index)
        elif card.spell and card.spell.kind == "time_warp" and not own.get("time_warp_used"):
            consider(14, "play", index)
        elif card.spell and card.spell.kind == "nether_portal" and board_space >= 2:
            consider(9, "play", index)
        elif card.spell and card.spell.kind == "crystal_core":
            consider(13, "play", index)
        elif card.spell and card.spell.kind == "dark_bribe" and own["remaining"] >= 3 and own["hand_count"] <= 8:
            consider(6, "play", index)
        elif card.spell and card.spell.kind == "dispose_of_evidence":
            if not own.get("hero_attacked") and not own.get("hero_frozen"):
                consider(5, "play", index)
        elif card.spell and card.spell.kind == "bygone_echoes" and board_space:
            count = 1 + (own["corpses"] >= card.spell.extra) + (index in {0, len(own["hand"]) - 1})
            consider(4 + 3 * min(count, board_space), "play", index)
        elif card.spell and card.spell.kind == "resurrect_demons" and board_space:
            count = min(card.spell.amount, board_space, own.get("fallen_demon_count", 0))
            if count:
                consider(7 * count, "play", index)
        elif card.spell and card.spell.kind in {"relic_dimensions", "relic_extinction", "relic_phantasms"}:
            upgrades = own.get("relic_upgrades", 0)
            if card.spell.kind == "relic_dimensions" and own["remaining"] >= 2:
                consider(6 + upgrades, "play", index)
            elif card.spell.kind == "relic_extinction" and any(not unit.get("dormant") for unit in enemy["board"]):
                consider(5 + upgrades, "play", index)
            elif card.spell.kind == "relic_phantasms" and board_space:
                consider(3 + min(2, board_space) * (1 + upgrades), "play", index)
        elif card.spell and card.spell.kind == "borrow_enemy_minion":
            for slot, defender in enumerate(enemy["board"]):
                if slot not in hidden and not defender.get("elusive"):
                    consider(4 + defender["attack"], "play", index, slot)
        elif card.options and all(branch.kind == "discover_spell_class" for branch in card.options):
            for option, branch in enumerate(card.options):
                consider(5 if branch.token == own["crest"] else 4, "play", index, option=option)
        elif card.spell and card.spell.kind in {"discover_nature_spell", "illidari_studies"}:
            consider(5, "play", index)
        elif card.spell and card.spell.kind in {"illidans_gift", "solitude", "jumpscare", "hive_map"}:
            consider(5, "play", index)
        elif any(branch.kind == "summon_dreadseeds" for branch in card.options):
            free_slots = state.get("board_limit", BOARD_CAPACITY) - len(own["board"]) - len(own.get("locations", ()))
            for option, branch in enumerate(card.options):
                if branch.kind == "summon_dreadseeds" and free_slots:
                    consider(4 + 2 * min(branch.amount, free_slots), "play", index, option=option)
                elif branch.kind == "all_units":
                    enemy_losses, friendly_losses = (
                        sum(unit["health"] <= branch.amount and not unit.get("shield")
                            and not unit.get("immune") and not unit.get("dormant") for unit in side["board"])
                        for side in (enemy, own)
                    )
                    consider(8 * (enemy_losses - friendly_losses), "play", index, option=option)
        elif card.spell and card.spell.kind == "herald_sinestra_damage" and not own.get("combo_active"):
            consider(4, "play", index)
        elif (card.spell and card.spell.kind in {"damage", "ebb_and_flow", "damage_and_armor",
                                               "damage_and_summon_token", "damage_and_discount_next_beast",
                                               "herald_sinestra_damage", "damage_and_discover_spell",
                                               "damage_shuffle_class_spell", "damage_lifesteal", "void_blast"}
              and card.spell.targets in {"any_character", "any_unit"}
              and card.spell.corpse_cost <= available["corpses"]):
            damage = card.spell.amount
            if card.spell.kind == "damage_shuffle_class_spell" and index in {0, len(own["hand"]) - 1}:
                damage *= 2
            bonus = 4 if card.spell.kind in {"damage_and_armor", "damage_and_summon_token"} else 0
            defense = enemy["resolve"] + enemy.get("armor", 0) + enemy["ward"]
            if card.spell.targets == "any_character":
                consider(200 if damage >= defense else 4 + bonus, "play", index, HERO_TARGET)
            for slot, defender in enumerate(enemy["board"]):
                if slot in hidden or defender.get("elusive") or defender.get("shield"):
                    continue
                score = 14 if defender["health"] <= damage else 3
                consider(score + bonus, "play", index, slot)
        elif card.spell and card.spell.kind == "earth_roar":
            for slot, defender in enumerate(enemy["board"]):
                if slot not in hidden and not defender.get("elusive") and defender["health"] > 1:
                    consider(4 + min(defender["health"], 10), "play", index, slot)
        elif card.spell and card.spell.kind == "buff_unit":
            for slot, ally in enumerate(own["board"]):
                if not ally.get("elusive") and not ally.get("dormant"):
                    consider(6 if ally["ready"] else 4, "play", index, f"own:{slot}")
    power_key = own.get("power_key") or own.get("hero_card") or own["crest"]
    power = CLASS_POWERS.get(power_key) or POWERS[power_key]
    power_cost = own.get("power_cost")
    if power_cost is None:
        power_cost = power.cost
    if not own.get("passive_powers") and not own["power_used"] and own["energy"] >= power_cost:
        if power.kind == "ruthless" and not own["hero_attacked"] and not own.get("hero_frozen"):
            consider(6, "power", 0)
        elif power.kind == "demonic_blast":
            defense = enemy["resolve"] + enemy.get("armor", 0) + enemy["ward"]
            consider(200 if defense <= 5 else 8, "power", 0, HERO_TARGET)
            for slot, defender in enumerate(enemy["board"]):
                if slot not in hidden and not defender.get("elusive") and not defender.get("shield"):
                    consider(13 if defender["health"] <= 5 else 6, "power", 0, slot)
        elif power.kind == "collapsing_star":
            consider(5 + own.get("power_damage", 2), "power", 0)
        elif power.kind == "die_insect":
            consider(13, "power", 0)
        elif power.kind == "face":
            defense = enemy["resolve"] + enemy.get("armor", 0) + enemy["ward"]
            consider(200 if defense <= 2 else 4, "power", 0)
        elif power.targets == "any_character" and power.kind == "damage":
            defense = enemy["resolve"] + enemy.get("armor", 0) + enemy["ward"]
            consider(200 if defense <= 1 else 4, "power", 0, HERO_TARGET)
            for index, defender in enumerate(enemy["board"]):
                if index not in hidden and not defender.get("elusive"):
                    score = 20 if defender["health"] <= 1 and not defender.get("shield") else 5
                    consider(score, "power", 0, index)
        elif power.targets == "any_character" and power.kind == "heal":
            if own["resolve"] < state.get("max_health", MAX_RESOLVE):
                consider(7, "power", 0, OWN_HERO_TARGET)
            for index, ally in enumerate(own["board"]):
                if (ally["health"] < ally.get("max_health", cards[ally["card"]].health)
                        and not ally.get("elusive") and not ally.get("dormant")):
                    consider(8 + min(ally["attack"], 5), "power", 0, f"own:{index}")
        elif power.targets_unit:
            for index, defender in enumerate(enemy["board"]):
                if index in hidden or defender.get("elusive"):
                    continue
                score = 20 if defender["health"] == 1 else 3
                consider(score, "power", 0, index)
        elif len(enemy["board"]) > 0:
            threat = sum(unit["attack"] for unit in enemy["board"])
            consider(28 if threat >= own["resolve"] else 5, "power", 0)
    return best
