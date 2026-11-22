import os

RABBITMQ_URL = os.getenv(
    "RABBITMQ_URL", "amqp://loyalty:loyalty_pass@rabbitmq:5672/"
)
EVENTS_EXCHANGE = "loyalty.events"
QUEUE_NAME = "analytics.events"
