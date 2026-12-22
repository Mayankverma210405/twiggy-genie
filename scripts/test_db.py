from backend.database.connection import get_connection


def test_database():

    # Connect to PostgreSQL
    with get_connection() as connection:

        # Create a cursor to execute SQL queries
        with connection.cursor() as cursor:

            cursor.execute("SELECT version();")

            version = cursor.fetchone()

            cursor.execute("SELECT current_database();")

            database = cursor.fetchone()

            cursor.execute("SELECT 1;")

            result = cursor.fetchone()

            print("Database connection successful!")
            print("PostgreSQL version:", version[0])
            print("Database name:", database[0])
            print("Test query result:", result[0])


if __name__ == "__main__":
    test_database()
