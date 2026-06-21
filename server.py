import json
import os
from http.server import HTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs
import database

BASE_DIR = os.path.dirname(os.path.abspath(__file__))


def parse_body(rfile, length):
    raw = rfile.read(length) if length > 0 else b''
    if not raw:
        return {}
    try:
        return json.loads(raw.decode('utf-8'))
    except Exception:
        return {}


def json_response(handler, data, code=200):
    body = json.dumps(data, ensure_ascii=False).encode('utf-8')
    handler.send_response(code)
    handler.send_header('Content-Type', 'application/json; charset=utf-8')
    handler.send_header('Content-Length', str(len(body)))
    handler.send_header('Access-Control-Allow-Origin', '*')
    handler.send_header('Access-Control-Allow-Methods', 'GET, POST, PUT, DELETE, OPTIONS')
    handler.send_header('Access-Control-Allow-Headers', 'Content-Type')
    handler.end_headers()
    handler.wfile.write(body)


def success(handler, data=None):
    json_response(handler, {'ok': True, 'data': data})


def fail(handler, msg, code=400):
    json_response(handler, {'ok': False, 'error': msg}, code)


class Handler(BaseHTTPRequestHandler):

    def do_OPTIONS(self):
        self.send_response(200)
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Methods', 'GET, POST, PUT, DELETE, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type')
        self.end_headers()

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path
        qs = parse_qs(parsed.query)

        if path == '/' or path == '/index.html':
            self._serve_file('index.html', 'text/html; charset=utf-8')
            return

        routes = {
            '/api/kites': self._api_list_kites,
            '/api/activities': self._api_list_activities,
            '/api/registrations': self._api_list_registrations,
            '/api/flight_records': self._api_list_flight_records,
            '/api/activity/summary': lambda: self._api_activity_summary(qs),
            '/api/stats/monthly_types': self._api_monthly_types,
            '/api/kite_types': lambda: success(self, database.KITE_TYPES),
            '/api/activity_types': lambda: success(self, database.ACTIVITY_TYPES),
            '/api/activity_statuses': lambda: success(self, database.ACTIVITY_STATUSES),
        }

        if path in routes:
            try:
                routes[path]()
            except Exception as e:
                fail(self, str(e))
        else:
            fail(self, 'Not Found', 404)

    def do_POST(self):
        parsed = urlparse(self.path)
        path = parsed.path
        length = int(self.headers.get('Content-Length', 0))
        body = parse_body(self.rfile, length)

        routes = {
            '/api/kites': lambda: self._api_add_kite(body),
            '/api/activities': lambda: self._api_add_activity(body),
            '/api/register': lambda: self._api_register(body),
            '/api/flight_records': lambda: self._api_add_flight_record(body),
        }

        if path in routes:
            try:
                routes[path]()
            except ValueError as e:
                fail(self, str(e))
            except Exception as e:
                fail(self, str(e), 500)
        else:
            fail(self, 'Not Found', 404)

    def do_PUT(self):
        parsed = urlparse(self.path)
        path = parsed.path
        length = int(self.headers.get('Content-Length', 0))
        body = parse_body(self.rfile, length)

        if path == '/api/activities/status':
            try:
                aid = int(body.get('id'))
                status = body.get('status', '')
                database.update_activity_status(aid, status)
                success(self)
            except ValueError as e:
                fail(self, str(e))
            except Exception as e:
                fail(self, str(e), 500)
        else:
            fail(self, 'Not Found', 404)

    def do_DELETE(self):
        parsed = urlparse(self.path)
        path = parsed.path
        qs = parse_qs(parsed.query)

        if path == '/api/kites':
            try:
                kid = int(qs.get('id', [None])[0])
                database.delete_kite(kid)
                success(self)
            except Exception as e:
                fail(self, str(e))
        elif path == '/api/activities':
            try:
                aid = int(qs.get('id', [None])[0])
                database.delete_activity(aid)
                success(self)
            except Exception as e:
                fail(self, str(e))
        else:
            fail(self, 'Not Found', 404)

    def _serve_file(self, filename, content_type):
        fp = os.path.join(BASE_DIR, filename)
        if not os.path.isfile(fp):
            fail(self, 'Not Found', 404)
            return
        with open(fp, 'rb') as f:
            body = f.read()
        self.send_response(200)
        self.send_header('Content-Type', content_type)
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _api_list_kites(self):
        success(self, database.list_kites())

    def _api_list_activities(self):
        success(self, database.list_activities())

    def _api_list_registrations(self):
        parsed = urlparse(self.path)
        qs = parse_qs(parsed.query)
        aid = qs.get('activity_id', [None])[0]
        if aid:
            success(self, database.list_registrations(int(aid)))
        else:
            success(self, database.list_registrations())

    def _api_list_flight_records(self):
        parsed = urlparse(self.path)
        qs = parse_qs(parsed.query)
        aid = qs.get('activity_id', [None])[0]
        if aid:
            success(self, database.list_flight_records(int(aid)))
        else:
            success(self, database.list_flight_records())

    def _api_activity_summary(self, qs):
        aid = qs.get('activity_id', [None])[0]
        if not aid:
            fail(self, '缺少activity_id')
            return
        success(self, database.activity_flight_summary(int(aid)))

    def _api_monthly_types(self):
        success(self, database.monthly_activity_type_count())

    def _api_add_kite(self, body):
        required = ['name', 'kite_type', 'wingspan', 'member_name', 'member_phone']
        for k in required:
            if not body.get(k):
                fail(self, f'缺少字段: {k}')
                return
        new_id = database.add_kite(
            body['name'],
            body['kite_type'],
            int(body['wingspan']),
            body['member_name'],
            body['member_phone']
        )
        success(self, {'id': new_id})

    def _api_add_activity(self, body):
        required = ['name', 'activity_date', 'venue', 'activity_type', 'max_participants']
        for k in required:
            if not body.get(k):
                fail(self, f'缺少字段: {k}')
                return
        new_id = database.add_activity(
            body['name'],
            body['activity_date'],
            body['venue'],
            body['activity_type'],
            int(body['max_participants'])
        )
        success(self, {'id': new_id})

    def _api_register(self, body):
        required = ['activity_id', 'member_name', 'member_phone']
        for k in required:
            if not body.get(k):
                fail(self, f'缺少字段: {k}')
                return
        database.register_activity(
            int(body['activity_id']),
            body['member_name'],
            body['member_phone']
        )
        success(self)

    def _api_add_flight_record(self, body):
        required = ['activity_id', 'member_name', 'member_phone', 'kite_id', 'max_height', 'flight_duration']
        for k in required:
            if body.get(k) is None or body.get(k) == '':
                fail(self, f'缺少字段: {k}')
                return
        new_id = database.add_flight_record(
            int(body['activity_id']),
            body['member_name'],
            body['member_phone'],
            int(body['kite_id']),
            int(body['max_height']),
            int(body['flight_duration'])
        )
        success(self, {'id': new_id})

    def log_message(self, fmt, *args):
        pass


def main():
    database.init_db()
    port = 6847
    addr = ('localhost', port)
    server = HTTPServer(addr, Handler)
    print(f'风筝俱乐部管理系统已启动: http://localhost:{port}')
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print('\n服务已停止')
        server.server_close()


if __name__ == '__main__':
    main()
