import os
from pathlib import Path

import psycopg
from dotenv import load_dotenv


# Find the root directory of our project
ROOT = Path(__file__).resolve().parents[2]

# Load environment variables from the local .env file
load_dotenv(ROOT / ".env")


def get_connection():

    # Retrieve the database URL from the environment
    database_url = os.getenv("DATABASE_URL")

    # Stop immediately if credentials are missing
    if not database_url:
        raise RuntimeError("DATABASE_URL is missing")

    # Establish a connection with PostgreSQL
    connection = psycopg.connect(
        database_url,
        connect_timeout=15
    )

    return connection
