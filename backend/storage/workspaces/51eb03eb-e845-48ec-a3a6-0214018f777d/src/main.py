# Realtime_641e88

def compute_total(items: list[dict]) -> int:
    total = 0
    for item in items:
        total += item["price"]
    return total

if __name__ == "__main__":
    sample = [{"name": "Node", "price": 120}, {"name": "Sync", "price": 80}]
    print(f"Total: {compute_total(sample)}")
