"""Conexões e inicialização do PostgreSQL (Neon) para o Studio Glow."""

from __future__ import annotations

import os
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

import psycopg
from psycopg.rows import dict_row

# Chave fixa da trava que serializa as operações críticas (ex.: reservas).
LOCK_KEY = 20260001


def get_database_url() -> str:
    """Retorna a connection string definida na variável DATABASE_URL."""
    url = os.environ.get("DATABASE_URL", "").strip()
    if not url:
        raise RuntimeError("Defina a variável de ambiente DATABASE_URL (connection string do Neon).")
    return url


def get_connection() -> psycopg.Connection:
    """Abre uma conexão que devolve cada linha como dicionário."""
    return psycopg.connect(
        get_database_url(),
        autocommit=True,  # transações explícitas
        row_factory=dict_row,
        connect_timeout=15,
        prepare_threshold=None,  # compatível com o pooler do Neon
    )


@contextmanager
def transaction(immediate: bool = False) -> Iterator[psycopg.Connection]:
    """Fornece transação com commit/rollback automático.

    Use immediate=True ao criar ou confirmar agendamentos para serializar
    a validação de disponibilidade e evitar duas reservas concorrentes.
    """
    connection = get_connection()
    try:
        with connection.transaction():
            if immediate:
                # Equivale ao BEGIN IMMEDIATE do SQLite; liberada no commit/rollback.
                connection.execute("SELECT pg_advisory_xact_lock(%s)", (LOCK_KEY,))
            yield connection
    finally:
        connection.close()


def init_db() -> None:
    """Cria as tabelas e os dados iniciais. Pode ser executado mais de uma vez."""
    schema_sql = Path(__file__).with_name("schema.sql").read_text(encoding="utf-8")

    # A trava evita que dois workers criem as tabelas ao mesmo tempo.
    with transaction(immediate=True) as connection:
        connection.execute(schema_sql)
        connection.execute(
            """
            INSERT INTO calendar_settings
                (id, is_open, closed_message, pending_expiry_minutes, timezone)
            VALUES
                (1, 1,
                 'No momento, nossa agenda está fechada. Volte em breve!',
                 20,
                 'America/Sao_Paulo')
            ON CONFLICT DO NOTHING
            """
        )
        # Horários iniciais ilustrativos. Podem ser alterados pelo painel.
        default_hours = [
            (0, 1, "09:00", "18:00", "12:00", "13:00", 30, 0),  # segunda
            (1, 1, "09:00", "18:00", "12:00", "13:00", 30, 0),  # terça
            (2, 1, "09:00", "18:00", "12:00", "13:00", 30, 0),  # quarta
            (3, 1, "09:00", "18:00", "12:00", "13:00", 30, 0),  # quinta
            (4, 1, "09:00", "18:00", "12:00", "13:00", 30, 0),  # sexta
            (5, 1, "09:00", "16:00", None, None, 30, 0),        # sábado
            (6, 0, None, None, None, None, 30, 0),              # domingo
        ]
        with connection.cursor() as cursor:
            cursor.executemany(
                """
                INSERT INTO business_hours
                    (weekday, is_open, opening_time, closing_time,
                     break_start, break_end, slot_interval_minutes, buffer_minutes)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (weekday) DO NOTHING
                """,
                default_hours,
            )
