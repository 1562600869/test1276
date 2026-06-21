import sqlite3
import os
from datetime import datetime

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'kite_club.db')

KITE_TYPES = ['软体', '硬体', '三角', '串式', '特型']
ACTIVITY_TYPES = ['休闲放飞', '比赛', '表演', '亲子体验']
ACTIVITY_STATUSES = ['报名中', '已结束', '已取消']


def get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    conn = get_conn()
    c = conn.cursor()
    c.executescript('''
    CREATE TABLE IF NOT EXISTS kites (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        kite_type TEXT NOT NULL CHECK(kite_type IN ('软体','硬体','三角','串式','特型')),
        wingspan INTEGER NOT NULL CHECK(wingspan > 0),
        member_name TEXT NOT NULL,
        member_phone TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS activities (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        activity_date TEXT NOT NULL,
        venue TEXT NOT NULL,
        activity_type TEXT NOT NULL CHECK(activity_type IN ('休闲放飞','比赛','表演','亲子体验')),
        max_participants INTEGER NOT NULL CHECK(max_participants > 0),
        status TEXT NOT NULL DEFAULT '报名中' CHECK(status IN ('报名中','已结束','已取消'))
    );

    CREATE TABLE IF NOT EXISTS registrations (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        activity_id INTEGER NOT NULL,
        member_name TEXT NOT NULL,
        member_phone TEXT NOT NULL,
        registered_at TEXT NOT NULL,
        FOREIGN KEY (activity_id) REFERENCES activities(id) ON DELETE CASCADE,
        UNIQUE(activity_id, member_name, member_phone)
    );

    CREATE TABLE IF NOT EXISTS flight_records (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        activity_id INTEGER NOT NULL,
        member_name TEXT NOT NULL,
        member_phone TEXT NOT NULL,
        kite_id INTEGER NOT NULL,
        max_height INTEGER NOT NULL CHECK(max_height > 0),
        flight_duration INTEGER NOT NULL CHECK(flight_duration > 0),
        recorded_at TEXT NOT NULL,
        FOREIGN KEY (activity_id) REFERENCES activities(id) ON DELETE CASCADE,
        FOREIGN KEY (kite_id) REFERENCES kites(id) ON DELETE CASCADE
    );
    ''')
    conn.commit()
    conn.close()


def dict_factory(row):
    return {k: row[k] for k in row.keys()} if row else None


def list_kites():
    conn = get_conn()
    rows = conn.execute('SELECT * FROM kites ORDER BY id DESC').fetchall()
    conn.close()
    return [dict_factory(r) for r in rows]


def add_kite(name, kite_type, wingspan, member_name, member_phone):
    if kite_type not in KITE_TYPES:
        raise ValueError('风筝类型无效')
    if not isinstance(wingspan, int) or wingspan <= 0:
        raise ValueError('翼展必须是正整数')
    conn = get_conn()
    cur = conn.execute(
        'INSERT INTO kites (name, kite_type, wingspan, member_name, member_phone) VALUES (?, ?, ?, ?, ?)',
        (name, kite_type, wingspan, member_name, member_phone)
    )
    conn.commit()
    new_id = cur.lastrowid
    conn.close()
    return new_id


def delete_kite(kite_id):
    conn = get_conn()
    conn.execute('DELETE FROM kites WHERE id = ?', (kite_id,))
    conn.commit()
    conn.close()


def list_activities():
    conn = get_conn()
    rows = conn.execute('SELECT * FROM activities ORDER BY id DESC').fetchall()
    conn.close()
    return [dict_factory(r) for r in rows]


def add_activity(name, activity_date, venue, activity_type, max_participants):
    if activity_type not in ACTIVITY_TYPES:
        raise ValueError('活动类型无效')
    if not isinstance(max_participants, int) or max_participants <= 0:
        raise ValueError('最大参与人数必须是正整数')
    conn = get_conn()
    cur = conn.execute(
        'INSERT INTO activities (name, activity_date, venue, activity_type, max_participants, status) VALUES (?, ?, ?, ?, ?, ?)',
        (name, activity_date, venue, activity_type, max_participants, '报名中')
    )
    conn.commit()
    new_id = cur.lastrowid
    conn.close()
    return new_id


def update_activity_status(activity_id, status):
    if status not in ACTIVITY_STATUSES:
        raise ValueError('活动状态无效')
    conn = get_conn()
    conn.execute('UPDATE activities SET status = ? WHERE id = ?', (status, activity_id))
    conn.commit()
    conn.close()


def delete_activity(activity_id):
    conn = get_conn()
    conn.execute('DELETE FROM activities WHERE id = ?', (activity_id,))
    conn.commit()
    conn.close()


def register_activity(activity_id, member_name, member_phone):
    conn = get_conn()
    try:
        conn.execute('BEGIN')
        act = conn.execute('SELECT * FROM activities WHERE id = ?', (activity_id,)).fetchone()
        if not act:
            raise ValueError('活动不存在')
        if act['status'] != '报名中':
            raise ValueError('活动当前不可报名（状态：' + act['status'] + '）')

        count = conn.execute(
            'SELECT COUNT(*) AS cnt FROM registrations WHERE activity_id = ?',
            (activity_id,)
        ).fetchone()['cnt']
        if count >= act['max_participants']:
            raise ValueError('报名人数已满')

        dup = conn.execute(
            'SELECT COUNT(*) AS cnt FROM registrations WHERE activity_id = ? AND member_name = ? AND member_phone = ?',
            (activity_id, member_name, member_phone)
        ).fetchone()['cnt']
        if dup > 0:
            raise ValueError('您已报名过该活动')

        now = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        conn.execute(
            'INSERT INTO registrations (activity_id, member_name, member_phone, registered_at) VALUES (?, ?, ?, ?)',
            (activity_id, member_name, member_phone, now)
        )
        conn.execute('COMMIT')
        return True
    except Exception as e:
        conn.execute('ROLLBACK')
        raise e
    finally:
        conn.close()


def list_registrations(activity_id=None):
    conn = get_conn()
    if activity_id:
        rows = conn.execute(
            'SELECT r.*, a.name AS activity_name FROM registrations r JOIN activities a ON r.activity_id = a.id WHERE r.activity_id = ? ORDER BY r.id DESC',
            (activity_id,)
        ).fetchall()
    else:
        rows = conn.execute(
            'SELECT r.*, a.name AS activity_name FROM registrations r JOIN activities a ON r.activity_id = a.id ORDER BY r.id DESC'
        ).fetchall()
    conn.close()
    return [dict_factory(r) for r in rows]


def add_flight_record(activity_id, member_name, member_phone, kite_id, max_height, flight_duration):
    if not isinstance(max_height, int) or max_height <= 0:
        raise ValueError('最高高度必须是正整数')
    if not isinstance(flight_duration, int) or flight_duration <= 0:
        raise ValueError('飞行时长必须是正整数')
    conn = get_conn()
    try:
        conn.execute('BEGIN')
        reg = conn.execute(
            'SELECT COUNT(*) AS cnt FROM registrations WHERE activity_id = ? AND member_name = ? AND member_phone = ?',
            (activity_id, member_name, member_phone)
        ).fetchone()['cnt']
        if reg == 0:
            raise ValueError('该会员未报名此活动，无法录入飞行记录')

        kite = conn.execute('SELECT * FROM kites WHERE id = ?', (kite_id,)).fetchone()
        if not kite:
            raise ValueError('风筝不存在')
        if kite['member_name'] != member_name or kite['member_phone'] != member_phone:
            raise ValueError('该风筝不属于此会员')

        now = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        cur = conn.execute(
            'INSERT INTO flight_records (activity_id, member_name, member_phone, kite_id, max_height, flight_duration, recorded_at) VALUES (?, ?, ?, ?, ?, ?, ?)',
            (activity_id, member_name, member_phone, kite_id, max_height, flight_duration, now)
        )
        conn.execute('COMMIT')
        new_id = cur.lastrowid
        return new_id
    except Exception as e:
        conn.execute('ROLLBACK')
        raise e
    finally:
        conn.close()


def list_flight_records(activity_id=None):
    conn = get_conn()
    if activity_id:
        rows = conn.execute(
            'SELECT fr.*, a.name AS activity_name, k.name AS kite_name FROM flight_records fr JOIN activities a ON fr.activity_id = a.id JOIN kites k ON fr.kite_id = k.id WHERE fr.activity_id = ? ORDER BY fr.id DESC',
            (activity_id,)
        ).fetchall()
    else:
        rows = conn.execute(
            'SELECT fr.*, a.name AS activity_name, k.name AS kite_name FROM flight_records fr JOIN activities a ON fr.activity_id = a.id JOIN kites k ON fr.kite_id = k.id ORDER BY fr.id DESC'
        ).fetchall()
    conn.close()
    return [dict_factory(r) for r in rows]


def activity_flight_summary(activity_id):
    conn = get_conn()
    row = conn.execute(
        '''SELECT 
               COUNT(*) AS total_records,
               AVG(max_height) AS avg_height,
               MAX(max_height) AS max_height_record,
               AVG(flight_duration) AS avg_duration,
               SUM(flight_duration) AS total_duration
           FROM flight_records WHERE activity_id = ?''',
        (activity_id,)
    ).fetchone()
    conn.close()
    result = dict_factory(row)
    for key in ['avg_height', 'max_height_record', 'avg_duration', 'total_duration']:
        if result[key] is not None:
            result[key] = round(result[key], 2)
    return result


def monthly_activity_type_count():
    now = datetime.now()
    month_start = now.strftime('%Y-%m-01')
    if now.month == 12:
        next_month = f'{now.year + 1}-01-01'
    else:
        next_month = f'{now.year}-{now.month + 1:02d}-01'
    conn = get_conn()
    rows = conn.execute(
        '''SELECT activity_type, COUNT(*) AS cnt FROM activities 
           WHERE activity_date >= ? AND activity_date < ?
           GROUP BY activity_type''',
        (month_start, next_month)
    ).fetchall()
    conn.close()
    result = {t: 0 for t in ACTIVITY_TYPES}
    for r in rows:
        result[r['activity_type']] = r['cnt']
    return result
