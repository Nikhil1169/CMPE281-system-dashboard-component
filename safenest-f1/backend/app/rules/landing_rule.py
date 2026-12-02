"""Decision Table 4: which home page after login (Table 24), plus the role menu (F1.2)."""


def landing_page(role: str, house_ids: list[str], default_house: str | None) -> str:
    if role == "staff":
        return "/ops"                                   # R1 ops view
    if role == "device_team":
        return "/map"                                   # R2 city map
    if not house_ids:
        return "/houses/new"                            # R5 add home
    if len(house_ids) == 1:
        return f"/home/{house_ids[0]}"                  # R3 owner home
    if default_house and default_house in house_ids:   # R4 saved house, else own map
        return f"/home/{default_house}"
    return "/map"


MENUS = {
    "owner": ["home", "map", "alerts", "routine", "reports", "settings"],
    "device_team": ["map", "floor", "devices", "alerts"],
    "staff": ["ops", "map", "alerts", "routine", "devices", "reports", "ai", "simulator", "backups", "settings",
              "health"],
}

MENU_LABELS = {
    "home": ("Overview", "/home"), "ops": ("Operations", "/ops"), "map": ("Homes & map", "/map"),
    "floor": ("Floor maps", "/floor"), "devices": ("Devices", "/devices"), "alerts": ("Alerts", "/alerts"),
    "reports": ("Reports", "/reports"), "settings": ("Settings", "/settings"),
    "health": ("System health", "/health"),
    # alert monitor (F3) and data service (F4) screens
    "routine": ("Daily routine", "/routine"), "ai": ("AI models", "/ai"), "simulator": ("Simulator", "/simulator"),
    "backups": ("Backups", "/backups"),
}


def menu_for(role: str) -> list[dict]:
    return [{"key": k, "label": MENU_LABELS[k][0], "path": MENU_LABELS[k][1]} for k in MENUS.get(role, [])]
