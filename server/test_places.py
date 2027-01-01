#!/usr/bin/env python3
"""Checks places on the map and wayshrines on made-up lands: finding, keeping, and travelling, within one land and to another.
  python3 server/test_places.py"""
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import eso_accounts   # noqa: E402
import eso_world      # noqa: E402


def refused(f, *a):
    try:
        f(*a)
    except eso_world.WorldError as e:
        return str(e)
    raise AssertionError('should have been refused')


def main():
    with tempfile.TemporaryDirectory() as d:
        data, content = os.path.join(d, 'data'), os.path.join(d, 'content')
        os.makedirs(content)
        lands = {1: [[10, 0, 10, 'North Wayshrine'], [300, 0, 10, 'South Wayshrine']], 2: [[50, 0, 50, 'Far Wayshrine']]}
        for n, shrines in lands.items():
            os.makedirs(os.path.join(data, str(n)))
            with open(os.path.join(content, f'{n}.json'), 'w') as f:
                json.dump({'name': f'Land {n}', 'start': shrines[0][:3], 'shrines': shrines, 'creatures': [], 'npcs': []}, f)
            pois = [{'id': 10 * n + i, 'name': s[3], 'pos': [s[0], s[2]], 'icon': 'poi_wayshrine', 'shrine': True} for i, s in enumerate(shrines)]
            with open(os.path.join(data, str(n), 'map.json'), 'w') as f:
                json.dump({'maps': [], 'pois': pois + [{'id': 99, 'name': 'Old Mine', 'pos': [20, 20], 'icon': 'poi_mine', 'shrine': False}]}, f)
        store = eso_accounts.AccountStore(os.path.join(d, 'w.db'))
        account = store.create_account('Tester')
        account = account['id'] if isinstance(account, dict) else account
        made = store.create_character(account, 'Aila', 'Altmer', 'Sorcerer', 'Aldmeri Dominion')
        cid = made['id'] if isinstance(made, dict) else made
        w = eso_world.World(store, data_dir=data, content_dir=content)
        me = object()
        w.online[me] = cid
        w.select(me, 1)
        p = w.inside[me].players[cid]
        place = lambda n: w.deed(me, 'place', n, '', '')
        p['pos'] = (100, 0, 100)
        assert place(0) == ('', 0, 0, 0)
        assert place(99) == ('Old Mine', 99, 1, 0) and place(99)[2] == 0, 'new only once'
        assert refused(place, 11) == 'you are not there' and refused(place, 12345)
        assert place(10)[0] == 'North Wayshrine'
        assert refused(w.deed, me, 'shrine', 0, '', '1:1') == 'you have not been there'
        p['pos'] = (3000, 0, 100)
        place(11)       # walking by is enough to travel there later
        p['pos'] = (100, 0, 100)
        text = w.deed(me, 'shrine', 0, '', '')[0]
        assert text.split('\n') == ['1:0:North Wayshrine', '1:1:South Wayshrine'], text
        assert w.deed(me, 'shrine', 0, '', '1:1') == ('1:1', 1, 0, 1) and p['pos'] == (3000, 0, 100)
        w._exit(me)     # kept after leaving, and known in another land
        w.select(me, 2)
        assert sorted(place(0)[0].split('\n')) == ['1:10', '1:11', '1:99']
        w.inside[me].players[cid]['pos'] = (500, 0, 500)
        assert w.deed(me, 'shrine', 0, '', '1:1') == ('1:1', 1, 0, 1)
        assert w.select(me, 1)[0] == (3000, 0, 100), 'arrives at the wayshrine in the other land'
    print('test_places.py: passed (finding, keeping, refusing, travel in one land and to another)')


if __name__ == '__main__':
    main()
