import os

DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql+asyncpg://loyalty:loyalty_pass@postgres:5432/loyalty",
)
RABBITMQ_URL = os.getenv(
    "RABBITMQ_URL", "amqp://loyalty:loyalty_pass@rabbitmq:5672/"
)
OPERATIONS_EXCHANGE = "loyalty"
OPERATIONS_QUEUE = "operations"
OPERATIONS_ROUTING_KEY = "operation"
EVENTS_EXCHANGE = "loyalty.events"
NOTIFIER_QUEUE = "notifier.events"
ANALYTICS_QUEUE = "analytics.events"
