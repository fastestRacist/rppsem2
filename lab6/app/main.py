from contextlib import asynccontextmanager
from fastapi import FastAPI
from strawberry.fastapi import GraphQLRouter
from . import db
from .graphql import schema, make_context

@asynccontextmanager
async def lifespan(app):
    await db.init_db()
    yield
    await db.engine.dispose()

# Новый контекст для каждого HTTP-запроса / WebSocket-соединения.
async def context_getter():
    return make_context()

app = FastAPI(lifespan=lifespan)
app.include_router(GraphQLRouter(schema, context_getter=context_getter,
                                  graphql_ide='graphiql'), prefix='/graphql')
