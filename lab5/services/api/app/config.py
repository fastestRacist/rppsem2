import os

DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql+asyncpg://loyalty:loyalty_pass@postgres:5432/loyalty",
)
RABBITMQ_URL = os.getenv(
    "RABBITMQ_URL", "amqp://loyalty:loyalty_pass@rabbitmq:5672/"
)
EXCHANGE_NAME = "loyalty"
QUEUE_NAME = "operations"
ROUTING_KEY = "operation"
