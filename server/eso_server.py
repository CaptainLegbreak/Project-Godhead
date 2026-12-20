#!/usr/bin/env python3
"""ESO Local Auth Server v10 — full ZOS protocol from spec.

Based on Zane Van Iperen's ESO Login Server Specification v1.0.
Flow: /auth/bam -> 202 Pending -> /auth/progress -> 200 status 5 (success)
      /realm/public_realms -> 200 realm list
"""
import datetime, http.server, os, re, ssl, sys, traceback, uuid

LISTEN_PORT = 8443
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
CERT_FILE = os.path.join(SCRIPT_DIR, 'cert.pem')
KEY_FILE = os.path.join(SCRIPT_DIR, 'key.pem')
LOG_DIR = os.path.join(SCRIPT_DIR, 'captures')

# ESO client build info (from User-Agent)
BUILD_VERSION = '12.1.7'
BUILD_CHANGELIST = '3318083'

# Active auth sessions
auth_sessions = {}

def log(msg):
    ts = datetime.datetime.now().strftime('%H:%M:%S.%f')[:12]
    print(f'[{ts}] {msg}')

def make_xml(body, result_code=2000, result_message='success'):
    return (f'<?xml version="1.0" encoding="UTF-8"?>\n'
            f'<zos_platform_response>{body}'
            f'<result_code>{result_code}</result_code>'
            f'<result_message>{result_message}</result_message>'
            f'</zos_platform_response>')

def std_headers(extra=None):
    now = datetime.datetime.utcnow().strftime('%a, %d %b %Y %H:%M:%S GMT')
    h = {
        'Content-Type': 'application/xml; charset=utf-8',
        'Cache-Control': 'max-age=0, no-cache, no-store',
        'Pragma': 'no-cache',
        'Date': now,
        'Expires': now,
        'Connection': 'close',
        'Set-Cookie': 'BIGipServerlive-na-services-nomad_http_443_pool=1234567890.47873.0000; path=/; Httponly; Secure',
    }
    if extra:
        h.update(extra)
    return h


class ESOHandler(http.server.BaseHTTPRequestHandler):
    def log_message(self, f, *a):
        log(f'{self.client_address[0]} - {f % a}')

    def send_xml(self, status, xml_str, headers):
        data = xml_str.encode('utf-8')
        self.send_response(status)
        headers['Content-Length'] = str(len(data))
        for k, v in headers.items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(data)

    def save_capture(self, method, body=''):
        os.makedirs(LOG_DIR, exist_ok=True)
        ts = datetime.datetime.now().strftime('%Y%m%d_%H%M%S_%f')
        ps = self.path.replace('/','_').replace('?','_Q_')[:50]
        fname = os.path.join(LOG_DIR, f'{ts}_{method}_{ps}.txt')
        if 'password=' in body:
            body = re.sub(r'password=[^&]*', 'password=REDACTED', body)
        with open(fname, 'w') as f:
            f.write(f'{method} {self.path}\n')
            for k in self.headers: f.write(f'{k}: {self.headers[k]}\n')
            if body: f.write(f'\n{body}\n')

    def parse_form(self, raw):
        params = {}
        for pair in raw.split('&'):
            if '=' in pair:
                k, v = pair.split('=', 1)
                params[k] = v
        return params

    def do_GET(self):
        log(f'GET {self.path}')
        self.save_capture('GET')

        if '/announcement' in self.path:
            body = ('<response>'
                    '<data>Welcome to your LOCAL Elder Scrolls Online server!\n\n'
                    'Private offline environment for modding and experimentation.</data>'
                    '<message_type>announcement</message_type>'
                    '<language>en</language>'
                    '</response>')
            xml = make_xml(body)
            log('  -> Announcement')
            self.send_xml(200, xml, std_headers())

        elif '/log/collect' in self.path:
            log(f'  -> Client error report: {self.path}')
            self.send_response(200)
            self.send_header('Content-Length','0')
            self.end_headers()

        else:
            log(f'  -> Unknown GET')
            self.send_response(200)
            self.send_header('Content-Length','0')
            self.end_headers()

    def do_POST(self):
        cl = int(self.headers.get('Content-Length', 0))
        raw = self.rfile.read(cl).decode('utf-8', 'replace')
        log(f'POST {self.path} ({cl} bytes)')
        self.save_capture('POST', raw)
        params = self.parse_form(raw)

        # ---- /auth/bam ----
        if '/auth/bam' in self.path:
            session_uuid = str(uuid.uuid4())
            email = params.get('email_address', 'player')
            realm_id = params.get('realm_id', '4000')

            auth_sessions[session_uuid] = {
                'email': email,
                'realm_id': realm_id,
                'device_id': params.get('device_id', ''),
                'language': params.get('language', 'en'),
            }

            log(f'  email={email}, realm={realm_id}')
            log(f'  -> 202 Authentication Pending, uuid={session_uuid}')

            body = (f'<response>'
                    f'<queue_eta_sec>0.01</queue_eta_sec>'
                    f'<uuid>{session_uuid}</uuid>'
                    f'<callback_interval_ms>2000</callback_interval_ms>'
                    f'<queue_position>1</queue_position>'
                    f'</response>')
            xml = make_xml(body, 2000, 'Authentication Pending')
            self.send_xml(202, xml, std_headers())

        # ---- /auth/progress ----
        elif '/auth/progress' in self.path:
            req_uuid = params.get('uuid', '')
            session = auth_sessions.get(req_uuid, {})
            email = session.get('email', 'player@local')
            realm_id = session.get('realm_id', '4000')

            log(f'  uuid={req_uuid[:12]}...')
            log(f'  -> 200 Status 5 (Reservation Successful)')

            session_token = uuid.uuid4().hex + uuid.uuid4().hex

            # Status 5 = success with auto-connect reservation
            body = (f'<response>'
                    f'<status>5</status>'
                    f'<state_data><data>'
                    f'<auth_result>'
                    f'<uuid>{req_uuid}</uuid>'
                    f'<access_flags>536870912</access_flags>'
                    f'<entitlements_mask>0</entitlements_mask>'
                    f'<account_name>LocalPlayer</account_name>'
                    f'<country>US</country>'
                    f'<user_id>1000001</user_id>'
                    f'<email>{email}</email>'
                    f'<sg_new_ip>false</sg_new_ip>'
                    f'<console_id></console_id>'
                    f'<console_subscription>0</console_subscription>'
                    f'<is_transfer>false</is_transfer>'
                    f'<master_account_id>1000001</master_account_id>'
                    f'<game_account_type_ids>1</game_account_type_ids>'
                    f'<platform>pc</platform>'
                    f'</auth_result>'
                    f'<auth_data>'
                    f'<email_address>{email}</email_address>'
                    f'<language>en</language>'
                    f'<realm_id>{realm_id}</realm_id>'
                    f'<hardware_type>1</hardware_type>'
                    f'<streaming_status>1</streaming_status>'
                    f'</auth_data>'
                    f'<reservation_result>'
                    f'<uuid>{req_uuid}</uuid>'
                    f'<succeeded>true</succeeded>'
                    f'<realm_name>NA Megaserver</realm_name>'
                    f'<connectPort>24507</connectPort>'
                    f'<connectAddress>127.0.0.1</connectAddress>'
                    f'<realm_id>{realm_id}</realm_id>'
                    f'<depot_id>4000</depot_id>'
                    f'<retry>false</retry>'
                    f'</reservation_result>'
                    f'<eta>'
                    f'<average_wait>0.0</average_wait>'
                    f'<queue_size>0</queue_size>'
                    f'<time_last>0.0</time_last>'
                    f'</eta>'
                    f'</data></state_data>'
                    f'</response>')
            xml = make_xml(body, 2000, 'Reservation Successful')
            self.send_xml(200, xml, std_headers())

        # ---- /realm/public_realms ----
        elif '/realm/public_realms' in self.path:
            req_uuid = params.get('uuid', '')
            log(f'  -> Realm list')

            now_unix = int(datetime.datetime.utcnow().timestamp())
            expires = now_unix + 86400

            body = ('<response>'
                    '<realm>'
                    f'<build_changelist>{BUILD_CHANGELIST}</build_changelist>'
                    f'<build_version>{BUILD_VERSION}</build_version>'
                    f'<ctime>{now_unix}</ctime>'
                    '<debug_allowed>false</debug_allowed>'
                    '<depot_id>4000</depot_id>'
                    '<entitlements></entitlements>'
                    '<entitlements_list></entitlements_list>'
                    f'<expires_after_unix_time>{expires}</expires_after_unix_time>'
                    '<live_update_allowed>false</live_update_allowed>'
                    '<lobby_protocol>1</lobby_protocol>'
                    '<lock_state>0</lock_state>'
                    '<major_version>12</major_version>'
                    '<minor_version>1</minor_version>'
                    '<max_population>0</max_population>'
                    '<p4_allowed>false</p4_allowed>'
                    '<population>0</population>'
                    '<protocol_version>7</protocol_version>'
                    '<realm_id>4000</realm_id>'
                    '<realm_name>NA Megaserver</realm_name>'
                    '<realm_rest_server_url>https://127.0.0.1:8443</realm_rest_server_url>'
                    '<realm_status>UP</realm_status>'
                    '<region_protocol>1</region_protocol>'
                    '<release_allowed>true</release_allowed>'
                    '<require_build_match>false</require_build_match>'
                    '<require_major_match>false</require_major_match>'
                    '<require_minor_match>false</require_minor_match>'
                    '<require_protocol_match>false</require_protocol_match>'
                    '<tool_allowed>false</tool_allowed>'
                    '<world_type>0</world_type>'
                    '</realm>'
                    '</response>')
            xml = make_xml(body, 2000, 'Public Realm Listing')
            self.send_xml(200, xml, std_headers())

        # ---- /auth/cancel ----
        elif '/auth/cancel' in self.path:
            log('  -> Auth Cancel')
            xml = make_xml('<response/>')
            self.send_xml(200, xml, std_headers())

        # ---- /login_queue/reservation ----
        elif '/login_queue/reservation' in self.path:
            log('  -> Reservation (11000)')
            xml = make_xml('<response/>', 11000, 'Invalid queue state')
            self.send_xml(200, xml, std_headers())

        # ---- catch-all ----
        else:
            log(f'  -> Unknown POST {self.path}')
            xml = make_xml('<response/>')
            self.send_xml(200, xml, std_headers())


def main():
    print('=' * 60)
    print('  ESO Local Auth Server v10')
    print('  Full ZOS protocol (from spec)')
    print('=' * 60)
    print(f'  Port: {LISTEN_PORT}')
    print(f'  Build: {BUILD_VERSION} ({BUILD_CHANGELIST})')
    print(f'  Realm: NA Megaserver (4000) @ 127.0.0.1:24507')
    print()

    if not os.path.exists(CERT_FILE):
        print('[!] Missing cert.pem')
        input('Press Enter...')
        return

    server = http.server.HTTPServer(('0.0.0.0', LISTEN_PORT), ESOHandler)
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(CERT_FILE, KEY_FILE)
    try: ctx.minimum_version = ssl.TLSVersion.TLSv1
    except: pass
    server.socket = ctx.wrap_socket(server.socket, server_side=True)

    log(f'Listening on port {LISTEN_PORT}')
    print()
    try: server.serve_forever()
    except KeyboardInterrupt: print('\nDone')
    except Exception as e:
        print(f'Error: {e}'); traceback.print_exc(); input('Enter...')
    server.server_close()

if __name__ == '__main__':
    try: main()
    except Exception as e:
        print(f'FATAL: {e}'); traceback.print_exc(); input('Enter...')
