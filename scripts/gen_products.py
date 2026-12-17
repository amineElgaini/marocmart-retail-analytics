import pandas as pd

# (name, brand, sub_category, category, price)
items = [
    ("Milk 1L", "Centrale", "Milk", "Dairy", 8.5),
    ("Milk 1.5L", "Jaouda", "Milk", "Dairy", 11.0),
    ("Yogurt Natural", "Danone", "Yogurt", "Dairy", 3.0),
    ("Yogurt Fruit", "Danone", "Yogurt", "Dairy", 3.5),
    ("Cheese Slices", "Kiri", "Cheese", "Dairy", 18.0),
    ("Butter 250g", "Jaouda", "Butter", "Dairy", 20.0),
    ("Baguette", "Boulangerie", "Bread", "Bakery", 1.5),
    ("Sliced Bread", "Harry's", "Bread", "Bakery", 12.0),
    ("Croissant", "Boulangerie", "Pastry", "Bakery", 4.0),
    ("Msemen Pack", "Boulangerie", "Pastry", "Bakery", 15.0),
    ("Tomatoes 1kg", "Local", "Vegetables", "Fruits & Vegetables", 6.0),
    ("Potatoes 1kg", "Local", "Vegetables", "Fruits & Vegetables", 5.0),
    ("Onions 1kg", "Local", "Vegetables", "Fruits & Vegetables", 4.5),
    ("Oranges 1kg", "Local", "Fruits", "Fruits & Vegetables", 7.0),
    ("Bananas 1kg", "Local", "Fruits", "Fruits & Vegetables", 12.0),
    ("Chicken 1kg", "Zalagh", "Poultry", "Meat & Fish", 32.0),
    ("Minced Beef 1kg", "Local", "Red Meat", "Meat & Fish", 90.0),
    ("Sardines 1kg", "Local", "Fish", "Meat & Fish", 25.0),
    ("Rice 1kg", "Dari", "Grains", "Grocery", 14.0),
    ("Pasta 500g", "Dari", "Grains", "Grocery", 7.0),
    ("Couscous 1kg", "Dari", "Grains", "Grocery", 13.0),
    ("Sugar 1kg", "Cosumar", "Basics", "Grocery", 8.0),
    ("Flour 1kg", "Dari", "Basics", "Grocery", 6.5),
    ("Olive Oil 1L", "Afortunada", "Oils", "Grocery", 55.0),
    ("Tea Green 200g", "Sultan", "Tea & Coffee", "Grocery", 22.0),
    ("Coffee 250g", "Nescafe", "Tea & Coffee", "Grocery", 35.0),
    ("Water 1.5L", "Sidi Ali", "Water", "Beverages", 5.0),
    ("Water 5L", "Ain Saiss", "Water", "Beverages", 12.0),
    ("Cola 1L", "Coca-Cola", "Soda", "Beverages", 9.0),
    ("Orange Juice 1L", "Jaouda", "Juice", "Beverages", 14.0),
    ("Chips", "Lays", "Salty", "Snacks", 6.0),
    ("Chocolate Bar", "Milka", "Sweet", "Snacks", 10.0),
    ("Biscuits", "Bimo", "Sweet", "Snacks", 5.5),
    ("Dish Soap", "Fairy", "Cleaning", "Household", 15.0),
    ("Laundry Powder", "Ariel", "Cleaning", "Household", 45.0),
    ("Toilet Paper x6", "Lotus", "Paper", "Household", 25.0),
    ("Shampoo", "Dove", "Hair", "Personal Care", 30.0),
    ("Toothpaste", "Signal", "Oral", "Personal Care", 14.0),
    ("Soap Bar", "Lux", "Body", "Personal Care", 6.0),
    ("Deodorant", "Rexona", "Body", "Personal Care", 24.0),
]

rows = []
for i, (name, brand, sub, cat, price) in enumerate(items, start=1):
    rows.append({
        "product_code": f"P{i:03d}",
        "product_name": name,
        "brand": brand,
        "sub_category": sub,
        "category": cat,
        "unit_price": price,
    })

df = pd.DataFrame(rows)
df.to_excel("data/products.xlsx", index=False)
print("products.xlsx created with", len(df), "products")
