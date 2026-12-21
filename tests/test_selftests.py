"""Run every module's built-in self-test, and make sure every script at least compiles.

The self-tests are the existing correctness checks (NIST vectors for the crypto, the
2014 envelope vector, simulated clients for the pairing search, ...). Each runs in its
own interpreter, exactly as a user would run it.

    python -m unittest discover -s tests -v
"""
import os
import subprocess
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

SELF_TESTS = [
    ('server/eso_crypto.py', [], 'all self-tests passed'),
    ('server/eso_protocol.py', [], 'all self-tests passed'),
    ('server/eso_pairing.py', ['--self-test'], 'all self-tests passed'),
    ('server/eso_lobby.py', ['--self-test'], 'all self-tests passed'),
    ('server/eso_accounts.py', ['--self-test'], 'self-test passed'),
    # three-role split
    ('server/eso_config.py', ['--self-test'], 'self-test passed'),
    ('server/eso_transport.py', ['--self-test'], 'all self-tests passed'),
    ('server/eso_lobby_server.py', ['--self-test'], 'self-test passed'),
    ('server/eso_char_server.py', ['--self-test'], 'self-test passed'),
    ('server/eso_region_server.py', ['--self-test'], 'self-test passed'),
    ('server/eso_orchestrator.py', ['--self-test'], 'self-test passed'),
    ('tools/ingest_plaintext.py', ['--self-test'], 'self-test PASSED'),
]


def run(script, args, timeout=120):
    return subprocess.run([sys.executable, '-I', os.path.join(ROOT, script), *args],
                          capture_output=True, text=True, timeout=timeout, cwd=ROOT)


class SelfTests(unittest.TestCase):
    def test_module_self_tests(self):
        for script, args, expect in SELF_TESTS:
            with self.subTest(script=script):
                r = run(script, args)
                self.assertEqual(r.returncode, 0, f'{script} failed:\n{r.stdout}\n{r.stderr}')
                self.assertIn(expect, r.stdout)

    def test_every_script_compiles(self):
        for d in ('server', 'tools'):
            for name in sorted(os.listdir(os.path.join(ROOT, d))):
                if name.endswith('.py'):
                    path = os.path.join(ROOT, d, name)
                    with self.subTest(script=f'{d}/{name}'), open(path, 'rb') as f:
                        compile(f.read(), path, 'exec')      # SyntaxError fails the test


if __name__ == '__main__':
    unittest.main()
