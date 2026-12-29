"""Inicializa o banco PostgreSQL (Neon) do Studio Glow.

Uso:
    python init_db.py
"""

from database import init_db


if __name__ == "__main__":
    init_db()
    print("Banco PostgreSQL inicializado com sucesso.")
