import argparse
from collections import Counter

import requests


def main():
    parser = argparse.ArgumentParser(
        description="Выполняет 30 POST /visits и затем 3 GET /visits"
    )
    parser.add_argument("--url", default="http://localhost:8000")
    args = parser.parse_args()
    base_url = args.url.rstrip("/")

    post_counts = Counter()
    for _ in range(30):
        response = requests.post(f"{base_url}/visits", timeout=5)
        response.raise_for_status()
        post_counts[response.json()["instance_id"]] += 1

    print("Распределение 30 запросов POST /visits:")
    for instance_id, count in sorted(post_counts.items()):
        print(f"{instance_id}: {count}")

    print("\nРезультаты трёх запросов GET /visits:")
    for number in range(1, 4):
        response = requests.get(f"{base_url}/visits", timeout=5)
        response.raise_for_status()
        data = response.json()
        print(
            f"Запрос {number}: instance_id={data['instance_id']}, "
            f"visits={data['visits']}"
        )


if __name__ == "__main__":
    main()
