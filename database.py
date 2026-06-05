import sqlite3
import os
from datetime import datetime
from werkzeug.security import generate_password_hash, check_password_hash

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "bipard_inspection.db")

def get_db_connection():
    conn = sqlite3.connect(DB_PATH, timeout=30.0)
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # Create Agencies Table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS agencies (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT UNIQUE NOT NULL
    );
    """)

    # Create Users Table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT UNIQUE NOT NULL,
        password_hash TEXT NOT NULL,
        role TEXT NOT NULL, -- 'admin' or 'inspector'
        fullname TEXT NOT NULL,
        agency_id INTEGER,
        FOREIGN KEY (agency_id) REFERENCES agencies(id) ON DELETE SET NULL
    );
    """)

    # Create Buildings Table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS buildings (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT UNIQUE NOT NULL
    );
    """)

    # Ensure users table has agency_id field for inspectors
    cursor.execute("PRAGMA table_info(users)")
    user_columns = [row[1] for row in cursor.fetchall()]
    if "agency_id" not in user_columns:
        cursor.execute("ALTER TABLE users ADD COLUMN agency_id INTEGER")

    # Create Classrooms Table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS classrooms (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        building_id INTEGER NOT NULL,
        name TEXT NOT NULL,
        FOREIGN KEY (building_id) REFERENCES buildings(id) ON DELETE CASCADE
    );
    """)
    
    # Create Inspections Table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS inspections (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        inspector_id INTEGER NOT NULL,
        inspector_name TEXT NOT NULL,
        date TEXT NOT NULL,
        building_location TEXT NOT NULL,
        classroom_hall TEXT NOT NULL,
        inspection_time TEXT NOT NULL,
        agency_name TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'Active', -- 'Active' or 'Closed'
        admin_reply TEXT,
        created_at TEXT NOT NULL,
        FOREIGN KEY (inspector_id) REFERENCES users(id) ON DELETE CASCADE
    );
    """)
    
    # Create Equipment Reports Table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS equipment_reports (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        inspection_id INTEGER NOT NULL,
        equipment_name TEXT NOT NULL,
        available_qty INTEGER NOT NULL,
        working_qty INTEGER NOT NULL,
        non_working_qty INTEGER NOT NULL,
        remarks TEXT,
        corrective_action TEXT,
        FOREIGN KEY (inspection_id) REFERENCES inspections(id) ON DELETE CASCADE
    );
    """)
    
    # Create Video Conference Checklist Reports Table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS vc_reports (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        inspection_id INTEGER NOT NULL,
        description TEXT NOT NULL,
        status TEXT NOT NULL, -- 'Yes' or 'No'
        remarks TEXT,
        FOREIGN KEY (inspection_id) REFERENCES inspections(id) ON DELETE CASCADE
    );
    """)
    
    # Seed default users if they don't exist
    cursor.execute("SELECT COUNT(*) FROM users")
    if cursor.fetchone()[0] == 0:
        users_to_seed = [
            ("admin", generate_password_hash("admin123"), "admin", "System Administrator"),
            ("inspector", generate_password_hash("12345"), "inspector", "Inspector Gaya Team A")
        ]
        cursor.executemany(
            "INSERT INTO users (username, password_hash, role, fullname) VALUES (?, ?, ?, ?)",
            users_to_seed
        )
        print("Database seeded with default users.")

    # Seed default buildings and classrooms if empty
    cursor.execute("SELECT COUNT(*) FROM buildings")
    if cursor.fetchone()[0] == 0:
        buildings_to_seed = [
            ("Gaya Main Campus",),
            ("Academic Block A",),
            ("Lecture Block B",)
        ]
        cursor.executemany("INSERT INTO buildings (name) VALUES (?)", buildings_to_seed)
        
        # Gaya Main Campus classrooms
        cursor.execute("SELECT id FROM buildings WHERE name = 'Gaya Main Campus'")
        gaya_id = cursor.fetchone()[0]
        gaya_rooms = [
            (gaya_id, "Conference Hall 1"),
            (gaya_id, "Meeting Room A"),
            (gaya_id, "Director Office")
        ]
        
        # Academic Block A classrooms
        cursor.execute("SELECT id FROM buildings WHERE name = 'Academic Block A'")
        acad_id = cursor.fetchone()[0]
        acad_rooms = [
            (acad_id, "Lecture Hall 101"),
            (acad_id, "Lab Room 3"),
            (acad_id, "Seminar Hall")
        ]
        
        # Lecture Block B classrooms
        cursor.execute("SELECT id FROM buildings WHERE name = 'Lecture Block B'")
        lect_id = cursor.fetchone()[0]
        lect_rooms = [
            (lect_id, "Smart Classroom 1"),
            (lect_id, "Mini Auditorium")
        ]
        
        cursor.executemany("INSERT INTO classrooms (building_id, name) VALUES (?, ?)", gaya_rooms + acad_rooms + lect_rooms)
        print("Database seeded with default buildings and classrooms.")
        
    conn.commit()
    conn.close()

def authenticate_user(username, password):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM users WHERE username = ?", (username,))
    user = cursor.fetchone()

    if user and check_password_hash(user['password_hash'], password):
        result = {
            "id": user["id"],
            "username": user["username"],
            "role": user["role"],
            "fullname": user["fullname"]
        }
        if user["role"] == "inspector":
            result["agency_id"] = user["agency_id"] if "agency_id" in user.keys() else None
            result["agency_name"] = None
            if result["agency_id"]:
                try:
                    cursor.execute("SELECT name FROM agencies WHERE id = ?", (result["agency_id"],))
                    agency_row = cursor.fetchone()
                    if agency_row:
                        result["agency_name"] = agency_row["name"]
                except sqlite3.ProgrammingError:
                    # Older or partially migrated DB may not have agencies table yet.
                    result["agency_name"] = None
        conn.close()
        return result
    conn.close()
    return None

def create_inspection(inspector_id, inspector_name, general_info, equipment_data, vc_data):
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        created_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        # Insert general inspection data
        cursor.execute("""
            INSERT INTO inspections (
                inspector_id, inspector_name, date, building_location, classroom_hall, 
                inspection_time, agency_name, status, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, 'Active', ?)
        """, (
            inspector_id, inspector_name, general_info['date'], general_info['building_location'],
            general_info['classroom_hall'], general_info['inspection_time'], general_info['agency_name'],
            created_at
        ))
        
        inspection_id = cursor.lastrowid
        
        # Insert equipment items
        for eq in equipment_data:
            cursor.execute("""
                INSERT INTO equipment_reports (
                    inspection_id, equipment_name, available_qty, working_qty, non_working_qty, remarks, corrective_action
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (
                inspection_id, eq['equipment_name'], eq['available_qty'], eq['working_qty'],
                eq['non_working_qty'], eq['remarks'], eq['corrective_action']
            ))
            
        # Insert VC items
        for vc in vc_data:
            cursor.execute("""
                INSERT INTO vc_reports (
                    inspection_id, description, status, remarks
                ) VALUES (?, ?, ?, ?)
            """, (
                inspection_id, vc['description'], vc['status'], vc['remarks']
            ))
            
        conn.commit()
        return inspection_id
    except Exception as e:
        conn.rollback()
        raise e
    finally:
        conn.close()

def get_all_inspectors():
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("SELECT DISTINCT fullname FROM users WHERE role = 'inspector'")
        inspectors = [row['fullname'] for row in cursor.fetchall()]
    except sqlite3.ProgrammingError:
        inspectors = []
    conn.close()
    return inspectors

def get_inspections(date_from=None, date_to=None, inspector_name=None):
    conn = get_db_connection()
    cursor = conn.cursor()
    
    query = "SELECT * FROM inspections WHERE 1=1"
    params = []
    
    if date_from:
        query += " AND date >= ?"
        params.append(date_from)
    if date_to:
        query += " AND date <= ?"
        params.append(date_to)
    if inspector_name:
        query += " AND inspector_name = ?"
        params.append(inspector_name)
        
    query += " ORDER BY date DESC, created_at DESC"
    
    cursor.execute(query, params)
    rows = cursor.fetchall()
    inspections = [dict(row) for row in rows]
    conn.close()
    return inspections

def get_inspection_details(inspection_id):
    conn = get_db_connection()
    cursor = conn.cursor()
    
    cursor.execute("SELECT * FROM inspections WHERE id = ?", (inspection_id,))
    inspection_row = cursor.fetchone()
    if not inspection_row:
        conn.close()
        return None
        
    inspection = dict(inspection_row)
    
    cursor.execute("SELECT * FROM equipment_reports WHERE inspection_id = ?", (inspection_id,))
    inspection['equipment'] = [dict(row) for row in cursor.fetchall()]
    
    cursor.execute("SELECT * FROM vc_reports WHERE inspection_id = ?", (inspection_id,))
    inspection['vc_checklist'] = [dict(row) for row in cursor.fetchall()]
    
    conn.close()
    return inspection

def update_inspection_status(inspection_id, status, admin_reply):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
        UPDATE inspections 
        SET status = ?, admin_reply = ? 
        WHERE id = ?
    """, (status, admin_reply, inspection_id))
    conn.commit()
    conn.close()

def get_dashboard_stats():
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # Total inspections
    cursor.execute("SELECT COUNT(*) FROM inspections")
    total = cursor.fetchone()[0]
    
    # Active inspections
    cursor.execute("SELECT COUNT(*) FROM inspections WHERE status = 'Active'")
    active = cursor.fetchone()[0]
    
    # Closed inspections
    cursor.execute("SELECT COUNT(*) FROM inspections WHERE status = 'Closed'")
    closed = cursor.fetchone()[0]
    
    # Trends by date (last 10 days of inspections)
    cursor.execute("""
        SELECT date, 
               COUNT(*) as total_inspections, 
               SUM(CASE WHEN status = 'Closed' THEN 1 ELSE 0 END) as closed_inspections,
               SUM(CASE WHEN status = 'Active' THEN 1 ELSE 0 END) as active_inspections
        FROM inspections 
        GROUP BY date 
        ORDER BY date ASC 
        LIMIT 15
    """)
    trends = [dict(row) for row in cursor.fetchall()]
    
    conn.close()
    
    return {
        "total": total,
        "active": active,
        "closed": closed,
        "trends": trends
    }

def get_buildings():
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM buildings ORDER BY name ASC")
    buildings = [dict(row) for row in cursor.fetchall()]
    conn.close()
    return buildings

def add_building(name):
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("INSERT INTO buildings (name) VALUES (?)", (name,))
        conn.commit()
        return cursor.lastrowid
    except sqlite3.IntegrityError:
        return None
    finally:
        conn.close()

def delete_building(building_id):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM buildings WHERE id = ?", (building_id,))
    conn.commit()
    conn.close()

def get_classrooms(building_id=None):
    conn = get_db_connection()
    cursor = conn.cursor()
    if building_id:
        cursor.execute("""
            SELECT c.*, b.name as building_name 
            FROM classrooms c
            JOIN buildings b ON c.building_id = b.id
            WHERE c.building_id = ?
            ORDER BY c.name ASC
        """, (building_id,))
    else:
        cursor.execute("""
            SELECT c.*, b.name as building_name 
            FROM classrooms c
            JOIN buildings b ON c.building_id = b.id
            ORDER BY b.name ASC, c.name ASC
        """)
    rooms = [dict(row) for row in cursor.fetchall()]
    conn.close()
    return rooms

def add_classroom(building_id, name):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("INSERT INTO classrooms (building_id, name) VALUES (?, ?)", (building_id, name))
    conn.commit()
    conn.close()

def delete_classroom(classroom_id):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM classrooms WHERE id = ?", (classroom_id,))
    conn.commit()
    conn.close()

def get_inspectors_list():
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("""
            SELECT u.id, u.username, u.fullname, u.agency_id, a.name AS agency_name
            FROM users u
            LEFT JOIN agencies a ON u.agency_id = a.id
            WHERE u.role = 'inspector'
            ORDER BY u.fullname ASC
        """)
        inspectors = [dict(row) for row in cursor.fetchall()]
    except sqlite3.ProgrammingError:
        cursor.execute("SELECT id, username, fullname, agency_id FROM users WHERE role = 'inspector' ORDER BY fullname ASC")
        inspectors = [dict(row) for row in cursor.fetchall()]
        for inspector in inspectors:
            inspector['agency_name'] = None
    conn.close()
    return inspectors

def get_agencies():
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("SELECT id, name FROM agencies ORDER BY name ASC")
        agencies = [dict(row) for row in cursor.fetchall()]
    except sqlite3.ProgrammingError:
        agencies = []
    conn.close()
    return agencies


def add_agency(name):
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("INSERT INTO agencies (name) VALUES (?)", (name.strip(),))
        conn.commit()
        return True
    except sqlite3.IntegrityError:
        return False
    finally:
        conn.close()


def delete_agency(agency_id):
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("DELETE FROM agencies WHERE id = ?", (agency_id,))
        conn.commit()
        return cursor.rowcount > 0
    except Exception as e:
        print(f"[ERROR] delete_agency failed for agency_id={agency_id}: {e}")
        conn.rollback()
        return False
    finally:
        conn.close()


def update_admin_profile(user_id, fullname):
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("UPDATE users SET fullname = ? WHERE id = ? AND role = 'admin'", (fullname, user_id))
        conn.commit()
        return cursor.rowcount > 0
    except Exception as e:
        print(f"[ERROR] update_admin_profile failed for user_id={user_id}: {e}")
        conn.rollback()
        return False
    finally:
        conn.close()


def add_inspector(username, password, fullname, agency_id=None):
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        password_hash = generate_password_hash(password)
        cursor.execute("""
            INSERT INTO users (username, password_hash, role, fullname, agency_id) 
            VALUES (?, ?, 'inspector', ?, ?)
        """, (username, password_hash, fullname, agency_id))
        conn.commit()
        return True
    except sqlite3.IntegrityError:
        return False
    finally:
        conn.close()

def delete_inspector(user_id):
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        # Delete any inspection-related records first to avoid foreign key integrity issues
        cursor.execute("SELECT id FROM inspections WHERE inspector_id = ?", (user_id,))
        inspection_ids = [row['id'] for row in cursor.fetchall()]
        if inspection_ids:
            placeholders = ",".join("?" for _ in inspection_ids)
            cursor.execute(f"DELETE FROM equipment_reports WHERE inspection_id IN ({placeholders})", inspection_ids)
            cursor.execute(f"DELETE FROM vc_reports WHERE inspection_id IN ({placeholders})", inspection_ids)
            cursor.execute(f"DELETE FROM inspections WHERE id IN ({placeholders})", inspection_ids)

        cursor.execute("DELETE FROM users WHERE id = ? AND role = 'inspector'", (user_id,))
        deleted_rows = cursor.rowcount
        conn.commit()
        if deleted_rows == 0:
            print(f"[WARNING] delete_inspector: no inspector deleted for user_id={user_id}")
            return False
        return True
    except Exception as e:
        print(f"[ERROR] delete_inspector failed for user_id={user_id}: {e}")
        conn.rollback()
        return False
    finally:
        conn.close()

def change_inspector_password(user_id, new_password):
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        password_hash = generate_password_hash(new_password)
        cursor.execute("UPDATE users SET password_hash = ? WHERE id = ? AND role = 'inspector'", (password_hash, user_id))
        conn.commit()
        if cursor.rowcount == 0:
            print(f"[WARNING] change_inspector_password: no inspector updated for id={user_id}")
            return False
        return True
    except Exception as e:
        print(f"[ERROR] change_inspector_password failed for user_id={user_id}: {e}")
        conn.rollback()
        return False
    finally:
        conn.close()

def change_admin_password(user_id, new_password):
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        password_hash = generate_password_hash(new_password)
        cursor.execute("UPDATE users SET password_hash = ? WHERE id = ? AND role = 'admin'", (password_hash, user_id))
        conn.commit()
        if cursor.rowcount == 0:
            print(f"[WARNING] change_admin_password: no admin updated for id={user_id}")
            return False
        return True
    except Exception as e:
        print(f"[ERROR] change_admin_password failed for user_id={user_id}: {e}")
        conn.rollback()
        return False
    finally:
        conn.close()

if __name__ == "__main__":
    init_db()
