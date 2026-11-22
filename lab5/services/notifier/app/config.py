import os

RABBITMQ_URL = os.getenv(
    "RABBITMQ_URL", "amqp://loyalty:loyalty_pass@rabbitmq:5672/"
)
EVENTS_EXCHANGE = "loyalty.events"
QUEUE_NAME = "notifier.events"
MIN_DELAY_MS = int(os.getenv("MIN_DELAY_MS", "200"))
MAX_DELAY_MS = int(os.getenv("MAX_DELAY_MS", "1500"))
UNSUBSCRIBED = {
    item.strip()
    for item in os.getenv("UNSUBSCRIBED", "").split(",")
    if item.strip()
}

if MIN_DELAY_MS < 0 or MAX_DELAY_MS < MIN_DELAY_MS:
    raise ValueError("Ожидается 0 <= MIN_DELAY_MS <= MAX_DELAY_MS")
