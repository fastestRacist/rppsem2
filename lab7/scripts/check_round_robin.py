import argparse
from collections import Counter

import requests


def main():
    parser = argparse.ArgumentParser(description="Проверка Round Robin: 9 запросов GET /process")
    parser.add_argument("--url", default="http://localhost:8000")
    args = parser.parse_args()

    counts = Counter()
    sequence = []

    for number in range(1, 10):
        response = requests.get(f"{args.url.rstrip('/')}/process", timeout=5)
        response.raise_for_status()
        instance_id = response.json()["instance_id"]
        sequence.append(instance_id)
        counts[instance_id] += 1
        print(f"Запрос {number}: {instance_id}")

    print("\nРаспределение:")
    for instance_id, count in sorted(counts.items()):
        print(f"{instance_id}: {count}")
    print("Последовательность:", " -> ".join(sequence))


if __name__ == "__main__":
    main()
