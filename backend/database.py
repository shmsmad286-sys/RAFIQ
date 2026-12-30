import os

from dotenv import load_dotenv
from sqlalchemy import URL, create_engine, inspect, text

load_dotenv()

DB_USER = os.getenv("DB_USER")
DB_PASSWORD = os.getenv("DB_PASSWORD")
DB_HOST = os.getenv("DB_HOST")
DB_PORT = os.getenv("DB_PORT")
DB_NAME = os.getenv("DB_NAME")
RAW_DATABASE_URL = os.getenv("DATABASE_URL")

if all([DB_USER, DB_PASSWORD, DB_HOST, DB_PORT, DB_NAME]):
    DATABASE_URL = URL.create(
        drivername="postgresql+psycopg",
        username=DB_USER,
        password=DB_PASSWORD,
        host=DB_HOST,
        port=int(DB_PORT),
        database=DB_NAME,
    )
elif RAW_DATABASE_URL:
    DATABASE_URL = RAW_DATABASE_URL.replace("postgresql://", "postgresql+psycopg://", 1)
else:
    raise RuntimeError(
        "Missing database settings: please set DB_USER, DB_PASSWORD, DB_HOST, DB_PORT, DB_NAME in .env"
    )

is_local = (DB_HOST in ("localhost", "127.0.0.1")) or ("localhost" in str(DATABASE_URL)) or ("127.0.0.1" in str(DATABASE_URL))
connect_args = {"sslmode": "disable"} if is_local else {}

engine = create_engine(
    DATABASE_URL,
    pool_pre_ping=True,
    connect_args=connect_args,
)


def test_connection():
    with engine.connect() as connection:
        result = connection.execute(text("SELECT 1"))
        return result.scalar()


def get_table_names():
    inspector = inspect(engine)
    return inspector.get_table_names()