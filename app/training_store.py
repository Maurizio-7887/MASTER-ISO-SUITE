"""Archivio del gateway: replay protection persistente e assegnazione stabile dei sandbox.
La base di controllo non contiene record aziendali. SQLite su volume persistente,
singola replica nel pilota; una transazione serializza l'assegnazione.
"""
from pathlib import Path
import secrets
import sqlite3
from contextlib import contextmanager, closing

class ReplayError(ValueError):
    pass

class CapacityError(ValueError):
    pass

class LaunchStore:
    def __init__(self, path, max_tenants):
        self.path = Path(path)
        self.max_tenants = max_tenants
        with self.connect() as conn:
            conn.execute("CREATE TABLE IF NOT EXISTS tenants (subject TEXT PRIMARY KEY, tenant TEXT UNIQUE NOT NULL)")
            conn.execute("CREATE TABLE IF NOT EXISTS nonces (jti TEXT PRIMARY KEY, expires INTEGER NOT NULL)")
        self.path.chmod(0o600)

    @contextmanager
    def connect(self):
        with closing(sqlite3.connect(self.path, timeout=15)) as conn:
            with conn:
                yield conn

    def consume(self, claims, now):
        with self.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            conn.execute("DELETE FROM nonces WHERE expires <= ?", (now,))
            if conn.execute("SELECT 1 FROM nonces WHERE jti=?", (claims["jti"],)).fetchone():
                raise ReplayError("launch already used")
            row = conn.execute("SELECT tenant FROM tenants WHERE subject=?", (claims["sub"],)).fetchone()
            if row:
                tenant = row[0]
            else:
                count = conn.execute("SELECT count(*) FROM tenants").fetchone()[0]
                if count >= self.max_tenants:
                    raise CapacityError("pilot capacity")
                tenant = secrets.token_hex(16)
                conn.execute("INSERT INTO tenants(subject,tenant) VALUES(?,?)",(claims["sub"],tenant))
            conn.execute("INSERT INTO nonces(jti,expires) VALUES(?,?)",(claims["jti"],claims["exp"]))
            return tenant

    def known(self, tenant):
        with self.connect() as conn:
            return conn.execute("SELECT 1 FROM tenants WHERE tenant=?", (tenant,)).fetchone() is not None
