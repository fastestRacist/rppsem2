import argparse
import json

import requests


parser = argparse.ArgumentParser(description="Показывает состояние экземпляров балансировщика")
parser.add_argument("--url", default="http://localhost:8000")
args = parser.parse_args()

response = requests.get(f"{args.url.rstrip('/')}/instances", timeout=5)
response.raise_for_status()
print(json.dumps(response.json(), ensure_ascii=False, indent=2))
