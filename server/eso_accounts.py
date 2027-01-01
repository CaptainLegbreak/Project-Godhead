#!/usr/bin/env python3
r"""eso_accounts.py -- local account + character store (SQLite, stdlib only).

Backing store for the lobby's character-select flow: accounts and the characters
under them. Independent of the encrypted channel (which is blocked —
docs/channel-crypto.md); this is groundwork that is useful regardless, and it is
what the character-list / create / delete / enter-world handlers in
server/eso_lobby.py will read and write once a channel exists.

Design follows the Amaranth notes (the solo-RPG redesign), not retail rules:
- Ten playable races; three alliances; **race and alliance chosen independently**
  (a retail restriction Amaranth drops on purpose).
- Level 1-100 (Amaranth's cap).
- A character starts in a chosen alliance's starter zone.

This file stores data only — no passwords (the auth server handles login, and this
project never asks for real credentials), no secrets. Pure `sqlite3`; the DB file is
local and gitignored.

  python3 -I eso_accounts.py --self-test
  python3 -I eso_accounts.py --demo /tmp/eso.db     # create a demo account + character
"""
import re
import functools
import os
import sqlite3
import sys
import threading
import time

# Amaranth-facing enums (data, easy to extend; not retail-accurate restrictions).
RACES = ("Altmer", "Argonian", "Bosmer", "Breton", "Dunmer",
         "Imperial", "Khajiit", "Nord", "Orc", "Redguard")
ALLIANCES = ("Aldmeri Dominion", "Daggerfall Covenant", "Ebonheart Pact")
CLASSES = ("Dragonknight", "Sorcerer", "Nightblade", "Templar", "Warden",
           "Necromancer", "Arcanist")  # plus custom classes (see note)
# A reasonable starter zone per alliance (Amaranth starts at level 1 in the
# alliance's starter territory, not Coldharbour).
STARTER_ZONE = {
    "Aldmeri Dominion": "Khenarthi's Roost",
    "Daggerfall Covenant": "Stros M'Kai",
    "Ebonheart Pact": "Bleakrock Isle",
}
LEVEL_MIN, LEVEL_MAX = 1, 100
NAME_MAX = 25

SCHEMA = """
CREATE TABLE IF NOT EXISTS accounts (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    username    TEXT NOT NULL UNIQUE COLLATE NOCASE,
    created_at  INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS characters (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    account_id   INTEGER NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
    name         TEXT NOT NULL UNIQUE COLLATE NOCASE,
    race         TEXT NOT NULL,
    cls          TEXT NOT NULL,
    alliance     TEXT NOT NULL,
    level        INTEGER NOT NULL DEFAULT 1,
    zone         TEXT NOT NULL,
    slot         INTEGER NOT NULL,
    created_at   INTEGER NOT NULL,
    last_played  INTEGER,
    UNIQUE(account_id, slot)
);
"""


class StoreError(ValueError):
    pass


def _locked(method):
    """The one sqlite connection is shared by every client thread: one call at a time."""
    @functools.wraps(method)
    def run(self, *args, **kwargs):
        with self._lock:
            return method(self, *args, **kwargs)
    return run


class AccountStore:
    def __init__(self, path=":memory:"):
        # check_same_thread=False + a lock: the role server (server/eso_transport.py)
        # handles each connection on its own thread but shares one store.
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA foreign_keys = ON")
        self.db.executescript(SCHEMA)
        have = {r['name'] for r in self.db.execute('PRAGMA table_info(characters)')}
        for column in ('sex', 'look', 'world'):     # saves made before these existed
            if column not in have:
                self.db.execute(f'ALTER TABLE characters ADD COLUMN {column} INTEGER NOT NULL DEFAULT 0')
        for column in ('gear', 'face'):
            if column not in have:
                self.db.execute(f"ALTER TABLE characters ADD COLUMN {column} TEXT NOT NULL DEFAULT ''")
        self.db.commit()
        self._lock = threading.RLock()

    @_locked
    def close(self):
        self.db.close()

    # ── accounts ─────────────────────────────────────────────────────────────
    @_locked
    def create_account(self, username):
        username = (username or "").strip()
        if not username:
            raise StoreError("username is empty")
        try:
            cur = self.db.execute(
                "INSERT INTO accounts(username, created_at) VALUES(?, ?)",
                (username, int(time.time())))
            self.db.commit()
        except sqlite3.IntegrityError:
            raise StoreError(f"account {username!r} already exists")
        return cur.lastrowid

    @_locked
    def get_account(self, username):
        r = self.db.execute("SELECT * FROM accounts WHERE username = ?", (username,)).fetchone()
        return dict(r) if r else None

    # ── characters ───────────────────────────────────────────────────────────
    @_locked
    def create_character(self, account_id, name, race, cls, alliance, level=1, zone=None, sex=0, look=0, face=''):
        """face: what was chosen in the character creator, as the client writes it (scripts/looks.gd); '' for one of the fixed looks."""
        name = (name or "").strip()
        if not name:
            raise StoreError("character name is empty")
        if len(name) > NAME_MAX:
            raise StoreError(f"character name is longer than {NAME_MAX} characters")
        if sex not in (0, 1) or not 0 <= look <= 15:
            raise StoreError("unknown appearance")
        if face and not re.fullmatch('[0-9a-f]{30,160}', face):
            raise StoreError("unknown appearance")
        if race not in RACES:
            raise StoreError(f"unknown race {race!r} (one of {', '.join(RACES)})")
        if cls not in CLASSES and not cls.startswith("Custom:"):
            raise StoreError(f"unknown class {cls!r} (one of {', '.join(CLASSES)}, or 'Custom:<name>')")
        if alliance not in ALLIANCES:
            raise StoreError(f"unknown alliance {alliance!r} (one of {', '.join(ALLIANCES)})")
        if not (LEVEL_MIN <= level <= LEVEL_MAX):
            raise StoreError(f"level {level} out of range {LEVEL_MIN}-{LEVEL_MAX}")
        if not self.db.execute("SELECT 1 FROM accounts WHERE id = ?", (account_id,)).fetchone():
            raise StoreError(f"no account id {account_id}")
        zone = zone or STARTER_ZONE[alliance]
        with self._lock:  # slot allocation + insert must be atomic across connections
            slot = self._next_slot(account_id)
            try:
                cur = self.db.execute(
                    "INSERT INTO characters(account_id,name,race,cls,alliance,level,zone,slot,created_at,sex,look,face)"
                    " VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                    (account_id, name, race, cls, alliance, level, zone, slot, int(time.time()), sex, look, face))
                self.db.commit()
            except sqlite3.IntegrityError as e:
                raise StoreError(f"character name {name!r} is taken" if "name" in str(e) else str(e))
            return cur.lastrowid

    def _next_slot(self, account_id):
        r = self.db.execute("SELECT COALESCE(MAX(slot),-1)+1 AS s FROM characters WHERE account_id=?",
                            (account_id,)).fetchone()
        return r["s"]

    @_locked
    def list_characters(self, account_id):
        rows = self.db.execute(
            "SELECT * FROM characters WHERE account_id=? ORDER BY slot", (account_id,)).fetchall()
        return [dict(r) for r in rows]

    @_locked
    def get_character(self, char_id):
        r = self.db.execute("SELECT * FROM characters WHERE id=?", (char_id,)).fetchone()
        return dict(r) if r else None

    @_locked
    def set_shown(self, char_id, level, gear):
        """What the character list shows. gear: the models of worn things, see Growth.body."""
        self.db.execute("UPDATE characters SET level=?, gear=? WHERE id=?", (level, ' '.join(map(str, gear)), char_id))
        self.db.commit()

    @_locked
    def set_level(self, char_id, level):
        if not (LEVEL_MIN <= level <= LEVEL_MAX):
            raise StoreError(f"level {level} out of range {LEVEL_MIN}-{LEVEL_MAX}")
        self.db.execute("UPDATE characters SET level=? WHERE id=?", (level, char_id))
        self.db.commit()

    @_locked
    def set_world(self, char_id, world):
        """Remembers where a character last was, so the client can send it back there."""
        self.db.execute("UPDATE characters SET world=? WHERE id=?", (world, char_id))
        self.db.commit()

    @_locked
    def touch_played(self, char_id):
        self.db.execute("UPDATE characters SET last_played=? WHERE id=?", (int(time.time()), char_id))
        self.db.commit()

    @_locked
    def delete_character(self, char_id):
        cur = self.db.execute("DELETE FROM characters WHERE id=?", (char_id,))
        self.db.commit()
        return cur.rowcount > 0


def _selftest():
    s = AccountStore(":memory:")
    aid = s.create_account("tester")
    assert s.get_account("TESTER")["id"] == aid  # case-insensitive unique
    try:
        s.create_account("tester"); assert False
    except StoreError:
        pass
    # independent race/alliance (Amaranth): a Nord in the Aldmeri Dominion is allowed
    c1 = s.create_character(aid, "Hrothgar", "Nord", "Dragonknight", "Aldmeri Dominion")
    ch = s.get_character(c1)
    assert ch["zone"] == STARTER_ZONE["Aldmeri Dominion"] and ch["level"] == 1 and ch["slot"] == 0
    c2 = s.create_character(aid, "Zasha", "Khajiit", "Custom:Spellsword", "Ebonheart Pact", level=100)
    assert s.get_character(c2)["slot"] == 1
    assert [c["name"] for c in s.list_characters(aid)] == ["Hrothgar", "Zasha"]
    for bad in (
        lambda: s.create_character(aid, "X", "Elf", "Sorcerer", "Aldmeri Dominion"),      # bad race
        lambda: s.create_character(aid, "Y", "Nord", "Sorcerer", "Covenant"),             # bad alliance
        lambda: s.create_character(aid, "Z", "Nord", "Sorcerer", "Aldmeri Dominion", 101),# bad level
        lambda: s.create_character(aid, "Hrothgar", "Orc", "Warden", "Ebonheart Pact"),   # dup name
        lambda: s.create_character(999, "W", "Orc", "Warden", "Ebonheart Pact"),          # no account
    ):
        try:
            bad(); assert False, "expected StoreError"
        except StoreError:
            pass
    s.set_level(c1, 7); assert s.get_character(c1)["level"] == 7
    assert s.delete_character(c1) and len(s.list_characters(aid)) == 1
    s.close()
    print("eso_accounts.py: self-test passed (accounts, characters, Amaranth rules, slots, cascade)")


def _demo(path):
    if os.path.exists(path):
        os.remove(path)
    s = AccountStore(path)
    aid = s.create_account("demo")
    s.create_character(aid, "Aranel", "Bosmer", "Warden", "Ebonheart Pact")
    s.create_character(aid, "Dro'Zira", "Khajiit", "Custom:Duelist", "Daggerfall Covenant", level=42)
    for c in s.list_characters(aid):
        print(f"  slot {c['slot']}: {c['name']} — L{c['level']} {c['race']} {c['cls']}, "
              f"{c['alliance']} @ {c['zone']}")
    s.close()
    print(f"wrote {path}")


if __name__ == "__main__":
    if sys.argv[1:2] == ["--self-test"]:
        _selftest()
    elif sys.argv[1:2] == ["--demo"]:
        _demo(sys.argv[2] if len(sys.argv) > 2 else "/tmp/eso_demo.db")
    else:
        print(__doc__)
