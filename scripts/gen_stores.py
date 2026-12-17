import json

stores = [
    {"store_code": "S01", "store_name": "MarocMart Safi Centre",     "city": "Safi",       "region": "Marrakech-Safi",      "store_size_sqm": 1200},
    {"store_code": "S02", "store_name": "MarocMart Safi Plage",      "city": "Safi",       "region": "Marrakech-Safi",      "store_size_sqm": 800},
    {"store_code": "S03", "store_name": "MarocMart Gueliz",          "city": "Marrakech",  "region": "Marrakech-Safi",      "store_size_sqm": 2000},
    {"store_code": "S04", "store_name": "MarocMart Medina",          "city": "Marrakech",  "region": "Marrakech-Safi",      "store_size_sqm": 900},
    {"store_code": "S05", "store_name": "MarocMart Maarif",          "city": "Casablanca", "region": "Casablanca-Settat",   "store_size_sqm": 2500},
    {"store_code": "S06", "store_name": "MarocMart Ain Sebaa",       "city": "Casablanca", "region": "Casablanca-Settat",   "store_size_sqm": 1500},
]

with open("data/stores.json", "w", encoding="utf-8") as f:
    json.dump(stores, f, indent=2, ensure_ascii=False)

print("stores.json created with", len(stores), "stores")
