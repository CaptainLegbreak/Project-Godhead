#!/usr/bin/env python3
r"""eso_config.py -- configuration for the three-role server split.

One place for the three listen ports (Lobby / Character / Region), the bind host,
and the account-store path. These are LOCAL scaffold ports, not the retail service's
ports; blar0's 2014 doc only tells us each service runs on its own port, not which
numbers the current client uses (docs/prior-art-ophelia.md). Everything is
overridable by environment variable so tests can bind ephemeral ports.

  ESO_HOST         bind/advertise host         (default 127.0.0.1)
  ESO_LOBBY_PORT   lobby role listen port      (default 24500)
  ESO_CHAR_PORT    character role listen port  (default 24510)
  ESO_REGION_PORT  region role listen port     (default 24520)
  ESO_DB_PATH      account/character DB path    (default server/eso_local.db)

  python3 -I eso_config.py --self-test
"""
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))

DEFAULTS = {
    'host': '127.0.0.1',
    'lobby_port': 24500,
    'char_port': 24510,
    'region_port': 24520,
    'db_path': os.path.join(_HERE, 'eso_local.db'),
}


class Config:
    """Resolved server configuration (env overrides defaults; kwargs override env)."""

    def __init__(self, **overrides):
        self.host = overrides.get('host') or os.environ.get('ESO_HOST') or DEFAULTS['host']
        self.lobby_port = self._port('lobby_port', 'ESO_LOBBY_PORT', overrides)
        self.char_port = self._port('char_port', 'ESO_CHAR_PORT', overrides)
        self.region_port = self._port('region_port', 'ESO_REGION_PORT', overrides)
        self.spawn = self._spawn(overrides.get('spawn') or os.environ.get('ESO_WORLD_SPAWN') or (0, 0, 0))
        self.data_dir = overrides.get('data_dir') or os.environ.get('ESO_WORLD_DATA')
        self.content_dir = overrides.get('content_dir') or os.environ.get('ESO_WORLD_CONTENT')
        self.db_path = overrides.get('db_path') or os.environ.get('ESO_DB_PATH') or DEFAULTS['db_path']

    @staticmethod
    def _port(key, env, overrides):
        if overrides.get(key) is not None:
            return int(overrides[key])
        if os.environ.get(env):
            return int(os.environ[env])
        return DEFAULTS[key]

    @staticmethod
    def _spawn(value):
        """First-login position in Region units: 'x,y,z' or a 3-sequence of integers."""
        parts = value.split(',') if isinstance(value, str) else value
        spawn = tuple(int(v) for v in parts)
        if len(spawn) != 3:
            raise ValueError('spawn needs exactly three integers: x,y,z')
        return spawn

    def char_endpoint(self):
        return (self.host, self.char_port)

    def region_endpoint(self):
        return (self.host, self.region_port)

    def __repr__(self):
        return (f'Config(host={self.host}, lobby={self.lobby_port}, char={self.char_port}, '
                f'region={self.region_port}, db={self.db_path})')


def _selftest():
    c = Config()
    assert (c.host, c.lobby_port, c.char_port, c.region_port) == \
        (DEFAULTS['host'], 24500, 24510, 24520), c
    c2 = Config(host='0.0.0.0', lobby_port=1, char_port=2, region_port=3, db_path=':memory:')
    assert c2.char_endpoint() == ('0.0.0.0', 2) and c2.region_endpoint() == ('0.0.0.0', 3)
    assert c.spawn == (0, 0, 0) and Config(spawn='1, -2,3').spawn == (1, -2, 3)
    os.environ['ESO_LOBBY_PORT'] = '34500'
    try:
        assert Config().lobby_port == 34500
        assert Config(lobby_port=9).lobby_port == 9  # kwarg beats env
    finally:
        del os.environ['ESO_LOBBY_PORT']
    print('eso_config.py: self-test passed (defaults, overrides, env, endpoints)')


if __name__ == '__main__':
    if sys.argv[1:] == ['--self-test']:
        _selftest()
    else:
        print(Config())
