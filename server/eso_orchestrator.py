#!/usr/bin/env python3
r"""eso_orchestrator.py -- launch the three role servers (Lobby / Character / Region).

Starts all three RoleServers (server/eso_transport.py) in one process, each on its own
port (server/eso_config.py), sharing one account store (server/eso_accounts.py) so the
Character role persists across connections. This is the honest scaffold wiring that
matches the real ESO topology (docs/architecture.md); it is NOT a retail-capable server
(the lobby channel is blocked on an off-wire key, docs/channel-crypto.md). Drive it
without a game client using tools/fake_role_client.py.

  python3 -I eso_orchestrator.py                 # run until Ctrl-C (default/env ports)
  python3 -I eso_orchestrator.py --self-test     # start on ephemeral ports, smoke-test, stop
"""
import os
import sys
import time

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)
import eso_accounts       # noqa: E402
import eso_config         # noqa: E402
import eso_char_server    # noqa: E402
import eso_lobby_server   # noqa: E402
import eso_region_server  # noqa: E402
import eso_world          # noqa: E402


class Orchestrator:
    """Holds the three live role servers and the shared store."""

    def __init__(self, config=None, store=None, log=print):
        self.config = config or eso_config.Config()
        self.log = log
        self.store = store or eso_accounts.AccountStore(self.config.db_path)
        self.world = eso_world.World(self.store, spawn=self.config.spawn,
                                     data_dir=self.config.data_dir, content_dir=self.config.content_dir, log=log)
        self.lobby = eso_lobby_server.build_server(self.config, log=log)
        self.char = eso_char_server.build_server(self.config, store=self.store, log=log)
        self.region = eso_region_server.build_server(self.config, world=self.world, log=log)
        self.roles = (self.lobby, self.char, self.region)
        # Advertise the ACTUALLY-bound endpoints (ports may be ephemeral, e.g. 0 in tests),
        # not the configured ones, so the Lobby->Character and Character->Region handoffs
        # point at the live listeners.
        self.lobby.context['char_endpoint'] = (self.char.host, self.char.port)
        self.char.context['region_endpoint'] = (self.region.host, self.region.port)
        self.char.context['world'] = self.world

    def start(self):
        for r in self.roles:
            r.start()
        self.world.start()
        return self

    def endpoints(self):
        return {
            'lobby': (self.lobby.host, self.lobby.port),
            'char': (self.char.host, self.char.port),
            'region': (self.region.host, self.region.port),
        }

    def stop(self):
        for r in self.roles:
            r.stop()
        self.world.stop()
        self.store.close()


def main(argv):
    if argv[:1] == ['--self-test']:
        return _selftest()
    cfg = eso_config.Config()
    print('=' * 64)
    print('  Project-Godhead -- three-role server scaffold (LOCAL / OFFLINE)')
    print('  Lobby / Character / Region over the NS-envelope transport.')
    print('  NOT retail-capable: the lobby channel is blocked on an off-wire key')
    print('  (docs/channel-crypto.md). Drive with tools/fake_role_client.py.')
    print('=' * 64)
    orch = Orchestrator(cfg).start()
    eps = orch.endpoints()
    for name in ('lobby', 'char', 'region'):
        print(f'  {name:<7} {eps[name][0]}:{eps[name][1]}')
    print(f'  store   {cfg.db_path}')
    print('  Ctrl-C to stop.')
    try:
        while True:
            time.sleep(3600)
    except KeyboardInterrupt:
        print('\nstopping...')
    finally:
        orch.stop()
    return 0


def _selftest():
    cfg = eso_config.Config(host='127.0.0.1', lobby_port=0, char_port=0, region_port=0,
                            db_path=':memory:')
    orch = Orchestrator(cfg, log=lambda *_: None).start()
    try:
        eps = orch.endpoints()
        assert all(p > 0 for _, p in eps.values()), eps
        assert len({p for _, p in eps.values()}) == 3, 'roles must bind distinct ports'
        import eso_transport
        import eso_protocol
        # the lobby role answers on its own port and hands over the char endpoint
        c = eso_transport.RoleClient(*eps['lobby'])
        w = eso_protocol.ByteWriter(); eso_transport.write_str(w, 'smoke')
        r = c.request(eso_lobby_server.LOBBY_CONNECT, w.bytes())
        assert r.opcode == eso_lobby_server.CHARACTER_ENDPOINT, r
        host, port, _ = eso_lobby_server.parse_character_endpoint(r.payload)
        assert (host, port) == eps['char'], (host, port, eps['char'])
        c.close()
    finally:
        orch.stop()
    print('eso_orchestrator.py: self-test passed (three roles up, distinct ports, lobby handoff)')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
