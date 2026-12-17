import json, random
from datetime import date, timedelta
import pandas as pd

random.seed(42)

products = pd.read_excel("data/products.xlsx")
code = dict(zip(products.product_name, products.product_code))
price = dict(zip(products.product_name, products.unit_price))
all_products = list(code.keys())

with open("data/stores.json", encoding="utf-8") as f:
    stores = json.load(f)

targets = {"Safi": 8000, "Marrakech": 8000, "Casablanca": 9000}

bundles = [
    ["Milk 1L", "Baguette", "Butter 250g", "Coffee 250g"],
    ["Tea Green 200g", "Sugar 1kg", "Msemen Pack"],
    ["Rice 1kg", "Chicken 1kg", "Olive Oil 1L", "Tomatoes 1kg", "Onions 1kg"],
    ["Chips", "Cola 1L", "Chocolate Bar"],
    ["Dish Soap", "Laundry Powder", "Toilet Paper x6"],
    ["Shampoo", "Toothpaste", "Soap Bar"],
    ["Pasta 500g", "Tomatoes 1kg", "Minced Beef 1kg"],
    ["Yogurt Natural", "Yogurt Fruit", "Milk 1.5L"],
]

segments = {
    "budget":  {"share": 0.50, "visits": 1, "size": (2, 4),
                "tiers": ["Bronze"]*8 + ["Silver"]*2,
                "pay": ["Cash"]*7 + ["Card"]*2 + ["Mobile"]},
    "regular": {"share": 0.35, "visits": 3, "size": (4, 7),
                "tiers": ["Bronze"]*2 + ["Silver"]*6 + ["Gold"]*2,
                "pay": ["Cash"]*4 + ["Card"]*5 + ["Mobile"]},
    "vip":     {"share": 0.15, "visits": 6, "size": (7, 11),
                "tiers": ["Silver"]*2 + ["Gold"]*8,
                "pay": ["Card"]*6 + ["Mobile"]*4},
}

male = ["Youssef", "Mohamed", "Omar", "Hamza", "Ayoub", "Karim", "Reda", "Anas"]
female = ["Fatima", "Khadija", "Salma", "Imane", "Aicha", "Sara", "Houda", "Nadia"]
last = ["Alaoui", "Bennani", "Idrissi", "Tazi", "Berrada", "Amrani", "Chraibi", "Lahlou"]
age_groups = ["18-25", "26-35", "36-50", "50+"]

def make_basket(n):
    items = []
    for b in random.sample(bundles, random.randint(1, 2)):
        items += random.sample(b, random.randint(2, len(b)))
    items = list(dict.fromkeys(items))[:n]
    while len(items) < n:
        p = random.choice(all_products)
        if p not in items:
            items.append(p)
    return items

def messy_city(city):
    r = random.random()
    if r < 0.85: return city
    if r < 0.90: return city.lower()
    if r < 0.95: return city.upper() + " "
    return city.upper()

# build customers per city
cid = 0
pools = {}
for city in targets:
    pools[city] = []
    for _ in range(300):
        cid += 1
        seg = random.choices(list(segments), weights=[s["share"] for s in segments.values()])[0]
        s = segments[seg]
        gender = random.choice(["Male", "Female"])
        first = random.choice(male if gender == "Male" else female)
        pools[city].append({
            "customer_id": f"C{cid:04d}",
            "customer_name": f"{first} {random.choice(last)}",
            "gender": gender,
            "age_group": random.choice(age_groups),
            "loyalty_tier": random.choice(s["tiers"]),
            "preferred_payment": random.choice(s["pay"]),
            "seg": seg,
        })

start = date(2025, 1, 1)
receipt_no = 0

for city, target in targets.items():
    city_stores = [s for s in stores if s["city"] == city]
    pool = pools[city]
    weights = [segments[c["seg"]]["visits"] for c in pool]
    rows = []
    while len(rows) < target:
        receipt_no += 1
        rid = f"R{receipt_no:06d}"
        d = start + timedelta(days=random.randint(0, 364))
        store = random.choice(city_stores)
        if random.random() < 0.08:
            cust = {"customer_id": "", "customer_name": "", "gender": "",
                    "age_group": "", "loyalty_tier": "", "preferred_payment": ""}
            n = random.randint(2, 5)
        else:
            cust = random.choices(pool, weights=weights)[0]
            lo, hi = segments[cust["seg"]]["size"]
            n = random.randint(lo, hi)
        for p in make_basket(n):
            rows.append({
                "receipt_id": rid,
                "date": d.isoformat(),
                "store_code": store["store_code"],
                "city": messy_city(city),
                "product_code": code[p],
                "quantity_sold": random.choices([1, 2, 3, 4], weights=[6, 3, 1, 1])[0],
                "unit_price": price[p],
                "customer_id": cust["customer_id"],
                "customer_name": cust["customer_name"],
                "gender": cust["gender"],
                "age_group": cust["age_group"],
                "loyalty_tier": cust["loyalty_tier"],
                "preferred_payment": cust["preferred_payment"],
            })
    df = pd.DataFrame(rows)
    dups = df.sample(frac=0.015, random_state=1)
    df = pd.concat([df, dups]).sort_values(["date", "receipt_id"], kind="stable")
    df.to_csv(f"data/sales_{city.lower()}.csv", index=False)
    print(city, "->", len(df), "rows")
