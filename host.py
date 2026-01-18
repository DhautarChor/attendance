import streamlit as st
import sqlite3
import pandas as pd
from datetime import datetime

# --- CONFIGURATION ---
st.set_page_config(page_title="School System", layout="wide", page_icon="🎓")
DB_FILE = "school_system.db"

# --- DATABASE SETUP ---
def init_db():
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute('''CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT UNIQUE, password TEXT, role TEXT, linked_student_id INTEGER)''')
    c.execute('''CREATE TABLE IF NOT EXISTS subjects (
        id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT UNIQUE, teacher_id INTEGER)''')
    c.execute('''CREATE TABLE IF NOT EXISTS attendance (
        id INTEGER PRIMARY KEY AUTOINCREMENT, student_id INTEGER, subject_id INTEGER, date TEXT, status TEXT, UNIQUE(student_id, subject_id, date))''')
    c.execute('''CREATE TABLE IF NOT EXISTS leaves (
        id INTEGER PRIMARY KEY AUTOINCREMENT, student_id INTEGER, date TEXT, reason TEXT, status TEXT DEFAULT 'Pending')''')
    
    # Create Admin if not exists
    c.execute("SELECT count(*) FROM users")
    if c.fetchone()[0] == 0:
        c.execute("INSERT INTO users (username, password, role) VALUES (?, ?, ?)", ("admin", "admin123", "teacher"))
        conn.commit()
    conn.close()

init_db()

# --- AUTHENTICATION FUNCTIONS ---
def login_user(username, password):
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("SELECT id, role, linked_student_id FROM users WHERE username=? AND password=?", (username, password))
    user = c.fetchone()
    conn.close()
    return user

# --- UI SECTIONS ---
def login_page():
    st.markdown("<h1 style='text-align: center;'>🏫 School Portal Login</h1>", unsafe_allow_html=True)
    
    col1, col2, col3 = st.columns([1, 2, 1])
    with col2:
        with st.form("login_form"):
            username = st.text_input("Username")
            password = st.text_input("Password", type="password")
            submitted = st.form_submit_button("Login", use_container_width=True)
            
            if submitted:
                user = login_user(username, password)
                if user:
                    st.session_state['user_id'] = user[0]
                    st.session_state['role'] = user[1]
                    st.session_state['linked_id'] = user[2]
                    st.session_state['username'] = username
                    st.session_state['logged_in'] = True
                    st.rerun()
                else:
                    st.error("Invalid credentials")

def teacher_dashboard():
    st.title(f"👨‍🏫 Teacher Dashboard: {st.session_state['username']}")
    
    tab1, tab2, tab3 = st.tabs(["📝 Mark Attendance", "⚙️ Manage", "📩 Leave Requests"])
    
    # --- MARK ATTENDANCE ---
    with tab1:
        conn = sqlite3.connect(DB_FILE)
        # Get Subjects
        subjects = pd.read_sql("SELECT id, name FROM subjects WHERE teacher_id=?", conn, params=(st.session_state['user_id'],))
        
        if subjects.empty:
            st.warning("You have no subjects. Go to 'Manage' to create one.")
        else:
            selected_sub_name = st.selectbox("Select Subject", subjects['name'])
            sub_id = subjects[subjects['name'] == selected_sub_name]['id'].values[0]
            
            # Get Students
            students = pd.read_sql("SELECT id, username FROM users WHERE role='student'", conn)
            
            if not students.empty:
                st.subheader(f"Marking for: {datetime.now().strftime('%Y-%m-%d')}")
                
                with st.form("attendance_form"):
                    attendance_data = {}
                    today = datetime.now().strftime("%Y-%m-%d")
                    
                    # Check approved leaves
                    leaves = pd.read_sql("SELECT student_id FROM leaves WHERE date=? AND status='Approved'", conn, params=(today,))
                    students_on_leave = leaves['student_id'].tolist()

                    for index, row in students.iterrows():
                        sid = row['id']
                        name = row['username']
                        
                        col_a, col_b = st.columns([3, 1])
                        with col_a:
                            st.write(f"**{name.title()}**")
                        with col_b:
                            if sid in students_on_leave:
                                st.error("ON LEAVE")
                                attendance_data[sid] = "Leave"
                            else:
                                status = st.radio(f"Status for {name}", ["Present", "Absent"], key=f"rad_{sid}", horizontal=True, label_visibility="collapsed")
                                attendance_data[sid] = status
                        st.divider()
                    
                    if st.form_submit_button("Submit Attendance"):
                        c = conn.cursor()
                        for sid, status in attendance_data.items():
                            c.execute("INSERT OR REPLACE INTO attendance (student_id, subject_id, date, status) VALUES (?, ?, ?, ?)",
                                      (sid, sub_id, today, status))
                        conn.commit()
                        st.success("Attendance Saved!")
            
            # Export CSV
            st.divider()
            if st.button("Download CSV Report"):
                df = pd.read_sql('''SELECT u.username, a.date, a.status FROM attendance a 
                                    JOIN users u ON a.student_id = u.id WHERE a.subject_id=? ORDER BY a.date''', conn, params=(sub_id,))
                st.download_button("Download CSV", df.to_csv(index=False), f"{selected_sub_name}_report.csv")
        conn.close()

    # --- MANAGE ---
    with tab2:
        c1, c2 = st.columns(2)
        conn = sqlite3.connect(DB_FILE)
        
        with c1:
            st.subheader("Create Subject")
            with st.form("new_sub"):
                sub_name = st.text_input("Subject Name")
                if st.form_submit_button("Create"):
                    try:
                        conn.execute("INSERT INTO subjects (name, teacher_id) VALUES (?, ?)", (sub_name, st.session_state['user_id']))
                        conn.commit()
                        st.success(f"Created {sub_name}")
                    except: st.error("Subject exists")

        with c2:
            st.subheader("Create User")
            with st.form("new_user"):
                u_name = st.text_input("Username")
                u_pass = st.text_input("Password", type="password")
                role = st.selectbox("Role", ["student", "teacher", "parent"])
                link_u = st.text_input("Child Username (For Parents Only)")
                
                if st.form_submit_button("Create User"):
                    linked_id = None
                    valid = True
                    if role == 'parent':
                        res = pd.read_sql("SELECT id FROM users WHERE username=? AND role='student'", conn, params=(link_u,))
                        if not res.empty:
                            linked_id = int(res.iloc[0]['id'])
                        else:
                            st.error("Student not found")
                            valid = False
                    
                    if valid:
                        try:
                            conn.execute("INSERT INTO users (username, password, role, linked_student_id) VALUES (?, ?, ?, ?)", 
                                         (u_name, u_pass, role, linked_id))
                            conn.commit()
                            st.success(f"User {u_name} created")
                        except: st.error("Username taken")
        conn.close()

    # --- LEAVES ---
    with tab3:
        conn = sqlite3.connect(DB_FILE)
        leaves = pd.read_sql('''SELECT l.id, u.username, l.date, l.reason, l.status 
                                FROM leaves l JOIN users u ON l.student_id = u.id WHERE l.status='Pending' ''', conn)
        
        if leaves.empty:
            st.info("No pending requests")
        else:
            for i, row in leaves.iterrows():
                with st.expander(f"{row['username']} - {row['date']}"):
                    st.write(f"Reason: {row['reason']}")
                    c1, c2 = st.columns(2)
                    if c1.button("Approve", key=f"app_{row['id']}"):
                        conn.execute("UPDATE leaves SET status='Approved' WHERE id=?", (row['id'],))
                        conn.commit()
                        st.rerun()
                    if c2.button("Reject", key=f"rej_{row['id']}"):
                        conn.execute("UPDATE leaves SET status='Rejected' WHERE id=?", (row['id'],))
                        conn.commit()
                        st.rerun()
        conn.close()

def student_parent_dashboard(is_parent=False):
    target_id = st.session_state['linked_id'] if is_parent else st.session_state['user_id']
    title = "Parent Portal" if is_parent else "Student Portal"
    
    st.title(f"🎓 {title}")
    
    if is_parent and not target_id:
        st.error("No student linked to this parent account.")
        return

    tab1, tab2, tab3 = st.tabs(["📊 Overview", "📅 Daily Log", "🚑 Leaves"])
    
    conn = sqlite3.connect(DB_FILE)
    
    # --- OVERVIEW ---
    with tab1:
        subjects = pd.read_sql("SELECT id, name FROM subjects", conn)
        data = []
        for index, sub in subjects.iterrows():
            stats = pd.read_sql("SELECT status, count(*) as cnt FROM attendance WHERE student_id=? AND subject_id=? GROUP BY status", 
                                conn, params=(target_id, sub['id']))
            present = stats[stats['status']=='Present']['cnt'].sum()
            total = stats['cnt'].sum()
            perc = (present/total * 100) if total > 0 else 0
            data.append([sub['name'], present, total, f"{perc:.1f}%"])
        
        df_overview = pd.DataFrame(data, columns=["Subject", "Present", "Total", "%"])
        st.dataframe(df_overview, use_container_width=True)

    # --- DAILY LOG ---
    with tab2:
        logs = pd.read_sql('''SELECT a.date, s.name as Subject, a.status FROM attendance a 
                              JOIN subjects s ON a.subject_id = s.id 
                              WHERE a.student_id=? ORDER BY a.date DESC''', conn, params=(target_id,))
        
        # Color coding function
        def color_status(val):
            color = '#d4edda' if val == 'Present' else '#f8d7da' if val == 'Absent' else '#fff3cd'
            return f'background-color: {color}'
            
        st.dataframe(logs.style.applymap(color_status, subset=['status']), use_container_width=True)

    # --- LEAVES ---
    with tab3:
        st.subheader("Leave History")
        my_leaves = pd.read_sql("SELECT date, reason, status FROM leaves WHERE student_id=? ORDER BY date DESC", conn, params=(target_id,))
        st.dataframe(my_leaves, use_container_width=True)
        
        if not is_parent:
            st.divider()
            st.subheader("Request New Leave")
            with st.form("leave_req"):
                d = st.date_input("Date")
                r = st.text_input("Reason")
                if st.form_submit_button("Submit Request"):
                    conn.execute("INSERT INTO leaves (student_id, date, reason) VALUES (?, ?, ?)", (target_id, d, r))
                    conn.commit()
                    st.success("Request sent!")
                    st.rerun()
    conn.close()


# --- MAIN APP LOGIC ---
if 'logged_in' not in st.session_state:
    st.session_state['logged_in'] = False

if not st.session_state['logged_in']:
    login_page()
else:
    with st.sidebar:
        st.write(f"Logged in as: **{st.session_state['username']}**")
        if st.button("Logout"):
            st.session_state['logged_in'] = False
            st.rerun()
    
    if st.session_state['role'] == 'teacher':
        teacher_dashboard()
    elif st.session_state['role'] == 'student':
        student_parent_dashboard(is_parent=False)
    elif st.session_state['role'] == 'parent':
        student_parent_dashboard(is_parent=True)