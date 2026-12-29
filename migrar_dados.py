"""Copia os dados de um banco SQLite antigo para o PostgreSQL (Neon). Use uma única vez.

Uso (com DATABASE_URL definida):
    python migrar_dados.py instance/studio_glow.sqlite3
"""

import sqlite3
import sys
from pathlib import Path

from database import init_db, transaction

# A ordem respeita as chaves estrangeiras.
TABLES = [
    "admins", "clients", "services", "bookings", "business_hours",
    "date_blocks", "time_blocks", "calendar_settings", "whatsapp_notifications",
]


def main() -> None:
    if len(sys.argv) != 2 or not Path(sys.argv[1]).is_file():
        raise SystemExit("Uso: python migrar_dados.py caminho/do/banco.sqlite3")

    source = sqlite3.connect(sys.argv[1])
    source.row_factory = sqlite3.Row
    init_db()

    with transaction(immediate=True) as db:
        if db.execute("SELECT 1 FROM clients UNION ALL SELECT 1 FROM services LIMIT 1").fetchone():
            raise SystemExit("O banco no Neon já tem clientes ou serviços. Nada foi alterado.")

        # Remove só os registros iniciais automáticos, para entrarem os antigos.
        db.execute("TRUNCATE " + ", ".join(TABLES) + " RESTART IDENTITY")

        for table in TABLES:
            rows = source.execute(f"SELECT * FROM {table}").fetchall()
            if rows:
                columns = rows[0].keys()
                sql = (
                    f"INSERT INTO {table} ({', '.join(columns)}) "
                    f"VALUES ({', '.join(['%s'] * len(columns))})"
                )
                with db.cursor() as cursor:
                    cursor.executemany(sql, [tuple(row) for row in rows])
            # Ajusta o contador de IDs para os próximos cadastros.
            if table != "calendar_settings":
                db.execute(
                    f"SELECT setval(pg_get_serial_sequence('{table}', 'id'), "
                    f"COALESCE(MAX(id), 0) + 1, false) FROM {table}"
                )
            print(f"{table}: {len(rows)} registro(s)")

    source.close()
    print("Migração concluída.")


if __name__ == "__main__":
    main()
