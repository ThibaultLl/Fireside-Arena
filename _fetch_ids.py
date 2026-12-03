import json
from urllib.request import urlopen

names = {
    "Fireball", "Frostbolt", "Polymorph", "Arcane Intellect", "Arcane Explosion",
    "Flamestrike", "Frost Nova", "Mirror Image", "Arcane Missiles", "Arcane Shot",
    "Consecration", "Hammer of Wrath", "Blessing of Might", "Blessing of Kings",
    "Holy Nova", "Power Word: Shield", "Shadow Word: Pain", "Healing Touch",
    "Moonfire", "Swipe", "Wild Growth", "Mark of the Wild", "Innervate",
    "Heroic Strike", "Execute", "Cleave", "Whirlwind", "Fiery War Axe",
    "Truesilver Champion", "Assassinate", "Sinister Strike", "Backstab", "Sprint",
    "Fan of Knives", "Drain Life", "Hellfire", "Shadow Bolt", "Rockbiter Weapon",
    "Frost Shock", "Ancestral Healing", "Acidic Swamp Ooze", "Abusive Sergeant",
    "Elven Archer", "Earthen Ring Farseer", "Loot Hoarder", "Novice Engineer",
    "The Coin", "Leper Gnome", "Acolyte of Pain",
}
with urlopen(
    "https://api.hearthstonejson.com/v1/latest/enUS/cards.collectible.json",
    timeout=120,
) as response:
    final_url = response.geturl()
    payload = json.load(response)
print("URL", final_url)
for card in payload:
    if card.get("name") in names:
        health = card.get("health") if card.get("health") is not None else card.get("durability")
        print(
            card["id"],
            card["name"],
            card.get("type"),
            card.get("cost"),
            card.get("attack"),
            health,
            card.get("mechanics"),
        )
