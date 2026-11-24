import sqlite3
import datetime
from flask import Flask, render_template, request, redirect, url_for, flash, session
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.secret_key = "kdong_shuttle_secret_key"
DATABASE = "shuttle.db"

def get_db():
    """데이터베이스 커넥션 생성 (Row 팩토리 적용)"""
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    """데이터베이스 테이블 생성 및 초기 시간표 데이터 세팅"""
    with get_db() as conn:
        cursor = conn.cursor()
        
        # 0. 회원 테이블 (학번, 이름, 비밀번호 해시)
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS users (
                student_id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                password_hash TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        # 기본 관리자 계정 자동 생성 (admin / admin1234)
        cursor.execute("SELECT student_id FROM users WHERE student_id = 'admin'")
        if not cursor.fetchone():
            admin_pw = generate_password_hash("admin1234")
            cursor.execute("INSERT INTO users (student_id, name, password_hash) VALUES (?, ?, ?)",
                           ('admin', '시스템 관리자', admin_pw))

        # 1. 셔틀 노선/시간표 테이블
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS schedules (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                route_name TEXT NOT NULL,
                direction TEXT NOT NULL,
                departure_time TEXT NOT NULL,
                origin TEXT NOT NULL,
                destination TEXT NOT NULL,
                capacity INTEGER DEFAULT 45
            )
        ''')

        # 2. 예약 및 대기 테이블
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS reservations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                schedule_id INTEGER NOT NULL,
                student_id TEXT NOT NULL,
                student_name TEXT NOT NULL,
                status TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (schedule_id) REFERENCES schedules (id)
            )
        ''')

        # 3. 노쇼 관리 테이블
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS noshow_records (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                student_id TEXT NOT NULL,
                reason TEXT,
                recorded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')

        # 경동대 시간표 초기 데이터 적재
        cursor.execute("DELETE FROM schedules")
        sample_schedules = [
                ('도봉산역', '등교', '08:30', '도봉산역 1번출구', '경동대 정문', 45),
                ('도봉산역', '등교', '08:40', '도봉산역 1번출구', '경동대 정문', 45),
                ('도봉산역', '등교', '08:50', '도봉산역 1번출구', '경동대 정문', 45),
                ('도봉산역', '등교', '09:30', '도봉산역 1번출구', '경동대 정문', 45),
                ('도봉산역', '등교', '09:40', '도봉산역 1번출구', '경동대 정문', 45),
                ('도봉산역', '등교', '09:50', '도봉산역 1번출구', '경동대 정문', 45),
                ('도봉산역', '등교', '10:30', '도봉산역 1번출구', '경동대 정문', 45),
                ('도봉산역', '등교', '10:40', '도봉산역 1번출구', '경동대 정문', 45),
                ('도봉산역', '등교', '10:50', '도봉산역 1번출구', '경동대 정문', 45),
                ('도봉산역', '하교', '16:30', '경동대 정문', '도봉산역 1번출구', 45),
                ('도봉산역', '하교', '17:30', '경동대 정문', '도봉산역 1번출구', 45),
                ('도봉산역', '하교', '18:30', '경동대 정문', '도봉산역 1번출구', 45),
                ('양주역', '등교', '08:00', '양주역 2번출구', '경동대 정문', 45),
                ('양주역', '등교', '08:50', '양주역 2번출구', '경동대 정문', 45),
                ('양주역', '등교', '09:10', '양주역 2번출구', '경동대 정문', 45),
                ('양주역', '등교', '09:50', '양주역 2번출구', '경동대 정문', 45),
                ('양주역', '등교', '10:30', '양주역 2번출구', '경동대 정문', 45),
                ('양주역', '하교', '13:30', '경동대 정문', '양주역 2번출구', 45),
                ('양주역', '하교', '15:30', '경동대 정문', '양주역 2번출구', 45),
                ('양주역', '하교', '16:10', '경동대 정문', '양주역 2번출구', 45),
                ('양주역', '하교', '17:45', '경동대 정문', '양주역 2번출구', 45),
                ('양주역', '하교', '18:30', '경동대 정문', '양주역 2번출구', 45),
                ('의정부중앙역', '등교', '08:50', '의정부중앙역 1번출구', '경동대 정문', 45),
                ('의정부중앙역', '등교', '09:50', '의정부중앙역 1번출구', '경동대 정문', 45),
                ('의정부중앙역', '하교', '14:00', '경동대 정문', '의정부중앙역 1번출구', 45),
                ('의정부중앙역', '하교', '15:00', '경동대 정문', '의정부중앙역 1번출구', 45),
            ]
        cursor.executemany('''
                INSERT INTO schedules (route_name, direction, departure_time, origin, destination, capacity)
                VALUES (?, ?, ?, ?, ?, ?)
            ''', sample_schedules)
        conn.commit()

# --- 인증 라우트 (회원가입, 로그인, 로그아웃) ---

@app.route('/signup', methods=['GET', 'POST'])
def signup():
    """회원가입"""
    if request.method == 'POST':
        student_id = request.form.get('student_id', '').strip()
        name = request.form.get('name', '').strip()
        password = request.form.get('password', '').strip()

        if not student_id.isdigit() or len(student_id) < 7:
            flash("학번은 7자리 이상의 숫자로 입력해주세요.", "danger")
            return redirect(url_for('signup'))
        if not name or not password:
            flash("모든 항목을 입력해주세요.", "danger")
            return redirect(url_for('signup'))

        conn = get_db()
        cursor = conn.cursor()
        cursor.execute("SELECT student_id FROM users WHERE student_id = ?", (student_id,))
        if cursor.fetchone():
            conn.close()
            flash("이미 가입된 학번입니다. 로그인해주세요.", "warning")
            return redirect(url_for('login'))

        hashed_pw = generate_password_hash(password)
        cursor.execute("INSERT INTO users (student_id, name, password_hash) VALUES (?, ?, ?)",
                       (student_id, name, hashed_pw))
        conn.commit()
        conn.close()

        flash("회원가입이 완료되었습니다! 로그인해 주세요.", "success")
        return redirect(url_for('login'))

    return render_template('signup.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    """로그인"""
    if request.method == 'POST':
        student_id = request.form.get('student_id', '').strip()
        password = request.form.get('password', '').strip()

        conn = get_db()
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM users WHERE student_id = ?", (student_id,))
        user = cursor.fetchone()
        conn.close()

        if user and check_password_hash(user['password_hash'], password):
            session['user_id'] = user['student_id']
            session['user_name'] = user['name']
            flash(f"{user['name']}님, 환영합니다!", "success")
            return redirect(url_for('index'))
        else:
            flash("학번 또는 비밀번호가 일치하지 않습니다.", "danger")
            return redirect(url_for('login'))

    return render_template('login.html')

@app.route('/logout')
def logout():
    """로그아웃"""
    session.clear()
    flash("로그아웃 되었습니다.", "info")
    return redirect(url_for('login'))

# --- 핵심 기능 라우트 ---

@app.route('/')
def index():
    """시간표 조회 (비로그인 사용자도 조회 가능)"""
    conn = get_db()
    cursor = conn.cursor()
    query = '''
        SELECT s.*,
               COALESCE(SUM(CASE WHEN r.status = 'CONFIRMED' THEN 1 ELSE 0 END), 0) AS confirmed_count,
               COALESCE(SUM(CASE WHEN r.status = 'WAITING' THEN 1 ELSE 0 END), 0) AS waiting_count
        FROM schedules s
        LEFT JOIN reservations r ON s.id = r.schedule_id
        GROUP BY s.id
        ORDER BY s.route_name, s.departure_time
    '''
    cursor.execute(query)
    schedules = cursor.fetchall()
    conn.close()
    return render_template('index.html', schedules=schedules)

@app.route('/reserve', methods=['POST'])
def reserve():
    """예약 신청 (로그인 필수)"""
    if 'user_id' not in session:
        flash("로그인이 필요한 서비스입니다.", "warning")
        return redirect(url_for('login'))

    schedule_id = request.form.get('schedule_id')
    student_id = session['user_id']
    student_name = session['user_name']

    conn = get_db()
    cursor = conn.cursor()
    try:
        cursor.execute("BEGIN IMMEDIATE")

        # 1. 노쇼 2회 이상 제재 확인
        cursor.execute("SELECT COUNT(*) FROM noshow_records WHERE student_id = ?", (student_id,))
        noshow_count = cursor.fetchone()[0]
        if noshow_count >= 2:
            conn.rollback()
            flash(f"학번 {student_id}님은 노쇼 {noshow_count}회 누적으로 인해 예약이 정지되었습니다.", "danger")
            return redirect(url_for('index'))

        # 2. 대상 배차 확인
        cursor.execute("SELECT * FROM schedules WHERE id = ?", (schedule_id,))
        target_bus = cursor.fetchone()
        if not target_bus:
            conn.rollback()
            flash("존재하지 않는 셔틀 배차입니다.", "danger")
            return redirect(url_for('index'))

        # 3. 동일 시간대 중복 예약 검증
        cursor.execute('''
            SELECT COUNT(*) FROM reservations r
            JOIN schedules s ON r.schedule_id = s.id
            WHERE r.student_id = ? 
              AND s.departure_time = ? 
              AND r.status IN ('CONFIRMED', 'WAITING')
        ''', (student_id, target_bus['departure_time']))
        if cursor.fetchone()[0] > 0:
            conn.rollback()
            flash(f"이미 동일 시간대({target_bus['departure_time']})에 예약 또는 대기 중인 버스가 있습니다.", "warning")
            return redirect(url_for('index'))

        # 4. 좌석 잔여 확인 및 배정
        cursor.execute("SELECT COUNT(*) FROM reservations WHERE schedule_id = ? AND status = 'CONFIRMED'", (schedule_id,))
        confirmed_count = cursor.fetchone()[0]

        if confirmed_count < target_bus['capacity']:
            status = 'CONFIRMED'
            msg = f"예약이 확정되었습니다! ({target_bus['departure_time']} {target_bus['route_name']})"
            msg_cat = "success"
        else:
            status = 'WAITING'
            msg = "정원이 초과되어 대기자로 등록되었습니다. 취소자 발생 시 자동 승격됩니다."
            msg_cat = "info"

        cursor.execute('''
            INSERT INTO reservations (schedule_id, student_id, student_name, status)
            VALUES (?, ?, ?, ?)
        ''', (schedule_id, student_id, student_name, status))

        conn.commit()
        flash(msg, msg_cat)
    except Exception as e:
        conn.rollback()
        flash(f"예약 오류: {e}", "danger")
    finally:
        conn.close()

    return redirect(url_for('my_reservations'))

@app.route('/my_reservations')
def my_reservations():
    """내 예약 내역 확인 (로그인 사용자 전용)"""
    if 'user_id' not in session:
        flash("로그인이 필요한 서비스입니다.", "warning")
        return redirect(url_for('login'))

    student_id = session['user_id']
    conn = get_db()
    cursor = conn.cursor()
    
    cursor.execute('''
        SELECT r.id AS res_id, r.status, r.created_at, s.route_name, s.direction, 
               s.departure_time, s.origin, s.destination, r.schedule_id
        FROM reservations r
        JOIN schedules s ON r.schedule_id = s.id
        WHERE r.student_id = ?
        ORDER BY r.id DESC
    ''', (student_id,))
    reservations = cursor.fetchall()

    cursor.execute("SELECT COUNT(*) FROM noshow_records WHERE student_id = ?", (student_id,))
    noshow_count = cursor.fetchone()[0]
    conn.close()

    return render_template('my_reservations.html', reservations=reservations, student_id=student_id, noshow_count=noshow_count)

@app.route('/cancel/<int:reservation_id>', methods=['POST'])
def cancel(reservation_id):
    """예약 취소 및 대기자 승격"""
    if 'user_id' not in session:
        flash("로그인이 필요합니다.", "warning")
        return redirect(url_for('login'))

    student_id = session['user_id']
    conn = get_db()
    cursor = conn.cursor()
    try:
        cursor.execute("BEGIN IMMEDIATE")

        cursor.execute("SELECT * FROM reservations WHERE id = ? AND student_id = ? AND status IN ('CONFIRMED', 'WAITING')", 
                       (reservation_id, student_id))
        target_res = cursor.fetchone()
        if not target_res:
            conn.rollback()
            flash("취소할 수 있는 유효한 예약 건이 없습니다.", "warning")
            return redirect(url_for('my_reservations'))

        schedule_id = target_res['schedule_id']
        was_confirmed = (target_res['status'] == 'CONFIRMED')

        cursor.execute("UPDATE reservations SET status = 'CANCELLED' WHERE id = ?", (reservation_id,))

        if was_confirmed:
            cursor.execute('''
                SELECT id, student_name FROM reservations
                WHERE schedule_id = ? AND status = 'WAITING'
                ORDER BY created_at ASC LIMIT 1
            ''', (schedule_id,))
            next_waiting = cursor.fetchone()
            if next_waiting:
                cursor.execute("UPDATE reservations SET status = 'CONFIRMED' WHERE id = ?", (next_waiting['id'],))
                flash(f"예약이 취소되었으며, 대기 1순위({next_waiting['student_name']} 학생)가 자동 확정되었습니다.", "info")
            else:
                flash("예약이 취소되었습니다.", "success")
        else:
            flash("대기 신청이 취소되었습니다.", "success")

        conn.commit()
    except Exception as e:
        conn.rollback()
        flash(f"취소 오류: {e}", "danger")
    finally:
        conn.close()

    return redirect(url_for('my_reservations'))

# --- 노쇼 관리 도구 라우트 ---

@app.route('/admin/noshow', methods=['POST'])
def register_noshow():
    student_id = request.form.get('student_id')
    reason = request.form.get('reason', '무단 미탑승')
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("INSERT INTO noshow_records (student_id, reason) VALUES (?, ?)", (student_id, reason))
    conn.commit()
    conn.close()
    flash(f"학번 {student_id} 학생의 노쇼가 1회 등록되었습니다.", "warning")
    return redirect(url_for('my_reservations'))

@app.route('/admin/noshow/delete', methods=['POST'])
def delete_noshow():
    student_id = request.form.get('student_id')
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute('''
        SELECT id FROM noshow_records WHERE student_id = ? ORDER BY recorded_at DESC LIMIT 1
    ''', (student_id,))
    row = cursor.fetchone()
    if row:
        cursor.execute("DELETE FROM noshow_records WHERE id = ?", (row['id'],))
        conn.commit()
        flash("최근 노쇼 1건이 삭제되었습니다.", "info")
    else:
        flash("삭제할 노쇼 기록이 없습니다.", "warning")
    conn.close()
    return redirect(url_for('my_reservations'))

@app.route('/admin/noshow/clear', methods=['POST'])
def clear_all_noshow():
    student_id = request.form.get('student_id')
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM noshow_records WHERE student_id = ?", (student_id,))
    conn.commit()
    conn.close()
    flash("모든 노쇼 기록이 초기화되었습니다.", "success")
    return redirect(url_for('my_reservations'))

# --- 관리자 모드 라우트 ---

@app.route('/admin')
def admin_dashboard():
    """관리자 대시보드: 전체 배차 현황 및 예약자 명단 조회"""
    if session.get('user_id') != 'admin':
        flash("관리자 권한이 필요합니다.", "danger")
        return redirect(url_for('login'))

    conn = get_db()
    cursor = conn.cursor()

    # 배차 목록 및 각 배차별 예약/대기 인원
    cursor.execute('''
        SELECT s.*,
               COALESCE(SUM(CASE WHEN r.status = 'CONFIRMED' THEN 1 ELSE 0 END), 0) AS confirmed_count,
               COALESCE(SUM(CASE WHEN r.status = 'WAITING' THEN 1 ELSE 0 END), 0) AS waiting_count
        FROM schedules s
        LEFT JOIN reservations r ON s.id = r.schedule_id
        GROUP BY s.id
        ORDER BY s.route_name, s.departure_time
    ''')
    schedules = cursor.fetchall()

    # 전체 예약 내역 (최신순)
    cursor.execute('''
        SELECT r.id AS res_id, r.student_id, r.student_name, r.status, r.created_at,
               s.route_name, s.departure_time, s.direction
        FROM reservations r
        JOIN schedules s ON r.schedule_id = s.id
        ORDER BY r.id DESC
    ''')
    reservations = cursor.fetchall()

    # 전체 학생별 누적 노쇼 내역
    cursor.execute('''
        SELECT n.id, n.student_id, u.name, n.reason, n.recorded_at
        FROM noshow_records n
        LEFT JOIN users u ON n.student_id = u.student_id
        ORDER BY n.recorded_at DESC
    ''')
    noshow_list = cursor.fetchall()

    conn.close()
    return render_template('admin.html', schedules=schedules, reservations=reservations, noshow_list=noshow_list)

@app.route('/admin/capacity/update', methods=['POST'])
def update_capacity():
    """(관리자) 특정 배차의 정원 실시간 수정"""
    if session.get('user_id') != 'admin':
        return redirect(url_for('login'))

    schedule_id = request.form.get('schedule_id')
    new_capacity = request.form.get('capacity')

    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("UPDATE schedules SET capacity = ? WHERE id = ?", (new_capacity, schedule_id))
    conn.commit()
    conn.close()

    flash("배차 정원이 수정되었습니다.", "success")
    return redirect(url_for('admin_dashboard'))

@app.route('/admin/reservation/cancel/<int:reservation_id>', methods=['POST'])
def admin_cancel_reservation(reservation_id):
    """(관리자) 특정 학생의 예약 강제 취소 및 대기자 자동 승격"""
    if session.get('user_id') != 'admin':
        return redirect(url_for('login'))

    conn = get_db()
    cursor = conn.cursor()
    try:
        cursor.execute("BEGIN IMMEDIATE")
        cursor.execute("SELECT * FROM reservations WHERE id = ? AND status IN ('CONFIRMED', 'WAITING')", (reservation_id,))
        target_res = cursor.fetchone()

        if target_res:
            schedule_id = target_res['schedule_id']
            was_confirmed = (target_res['status'] == 'CONFIRMED')
            cursor.execute("UPDATE reservations SET status = 'CANCELLED' WHERE id = ?", (reservation_id,))

            if was_confirmed:
                cursor.execute('''
                    SELECT id, student_name FROM reservations
                    WHERE schedule_id = ? AND status = 'WAITING'
                    ORDER BY created_at ASC LIMIT 1
                ''', (schedule_id,))
                next_wait = cursor.fetchone()
                if next_wait:
                    cursor.execute("UPDATE reservations SET status = 'CONFIRMED' WHERE id = ?", (next_wait['id'],))
                    flash(f"예약 강제 취소 완료. 대기자({next_wait['student_name']})가 자동 확정되었습니다.", "info")
                else:
                    flash("예약이 취소되고 잔여 좌석이 복구되었습니다.", "success")
            else:
                flash("대기 신청이 취소되었습니다.", "success")

            conn.commit()
    except Exception as e:
        conn.rollback()
        flash(f"처리 오류: {e}", "danger")
    finally:
        conn.close()

    return redirect(url_for('admin_dashboard'))


@app.route('/admin/login', methods=['GET', 'POST'])
def admin_login():
    """관리자 전용 로그인"""
    if request.method == 'POST':
        admin_id = request.form.get('admin_id', '').strip()
        password = request.form.get('password', '').strip()

        conn = get_db()
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM users WHERE student_id = ?", (admin_id,))
        user = cursor.fetchone()
        conn.close()

        # 관리자 ID('admin') 일치 여부 및 해시 검증
        if user and user['student_id'] == 'admin' and check_password_hash(user['password_hash'], password):
            session['user_id'] = user['student_id']
            session['user_name'] = user['name']
            session['is_admin'] = True
            flash("관리자 콘솔에 안전하게 접속되었습니다.", "success")
            return redirect(url_for('admin_dashboard'))
        else:
            flash("관리자 인증 정보가 올바르지 않습니다.", "danger")
            return redirect(url_for('admin_login'))

    return render_template('admin_login.html')

if __name__ == '__main__':
    init_db()
    app.run(debug=True, port=5001)
