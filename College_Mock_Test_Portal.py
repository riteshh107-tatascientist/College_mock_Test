import streamlit as st
import pandas as pd
import mysql.connector
import os
import time
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas
from dotenv import load_dotenv

# ---------- LOAD ENV ----------
load_dotenv()

# ---------- CONFIG ----------
st.set_page_config(page_title="Placement Portal", layout="wide")

# ---------- HEADER UI ----------
st.markdown("""
<style>
.header {
    width: 100%;
    overflow: hidden;
    background: linear-gradient(90deg, #000428, #004e92);
    color: white;
    padding: 12px;
    font-size: 22px;
    font-weight: bold;
}
.header span {
    display: inline-block;
    white-space: nowrap;
    animation: moveText 12s linear infinite;
}
@keyframes moveText {
    0% { transform: translateX(-100%); }
    100% { transform: translateX(100%); }
}
</style>

<div class="header">
<span>TECHNOCRATS INSTITUTE OF TECHNOLOGY - ONLINE TEST PORTAL 🚀</span>
</div>
""", unsafe_allow_html=True)

# ---------- DB CONNECTION ----------
def get_db():
    try:
        return mysql.connector.connect(
            host=st.secrets.get("DB_HOST", os.getenv("DB_HOST")),
            user=st.secrets.get("DB_USER", os.getenv("DB_USER")),
            password=st.secrets.get("DB_PASS", os.getenv("DB_PASS")),
            database=st.secrets.get("DB_NAME", os.getenv("DB_NAME"))
        )
    except:
        st.error("❌ Database connection failed")
        st.stop()

# ---------- SESSION ----------
if "user" not in st.session_state:
    st.session_state.user = None
if "start_time" not in st.session_state:
    st.session_state.start_time = None
if "submitted" not in st.session_state:
    st.session_state.submitted = False

# ---------- LOGIN / SIGNUP ----------
if st.session_state.user is None:
    st.title("🔐 Login / Signup")

    choice = st.radio("Select", ["Login", "Signup"])

    db = get_db()
    cursor = db.cursor()

    if choice == "Signup":
        name = st.text_input("Name")
        email = st.text_input("Email")
        password = st.text_input("Password", type="password")

        if st.button("Signup"):
            cursor.execute("INSERT INTO students (name,email,password) VALUES (%s,%s,%s)",
                           (name, email, password))
            db.commit()
            st.success("✅ Signup successful")

    else:
        email = st.text_input("Email")
        password = st.text_input("Password", type="password")

        if st.button("Login"):
            cursor.execute("SELECT * FROM students WHERE email=%s AND password=%s",
                           (email, password))
            user = cursor.fetchone()

            if user:
                st.session_state.user = user[0]
                st.success("✅ Login successful")
                st.rerun()
            else:
                st.error("❌ Invalid credentials")

    db.close()
    st.stop()

# ---------- MENU ----------
menu = st.sidebar.radio("Menu", ["Dashboard", "Take Test", "Admin"])

# ---------- DASHBOARD ----------
if menu == "Dashboard":
    st.title("📊 Dashboard")

    db = get_db()
    df = pd.read_sql("SELECT * FROM results ORDER BY score DESC", db)

    st.subheader("🏆 Leaderboard")
    st.dataframe(df.head(10))

    if not df.empty:
        st.metric("Average Score", f"{df['score'].mean():.2f}")

    db.close()

# ---------- TEST ----------
elif menu == "Take Test":
    st.title("📝 Mock Test (60 Q | 1 Hour)")

    db = get_db()
    cursor = db.cursor()

    # Anti-cheating
    cursor.execute("""
    SELECT * FROM results 
    WHERE student_id=%s AND DATE(test_date)=CURDATE()
    """, (st.session_state.user,))
    if cursor.fetchone():
        st.error("❌ You already attempted today's test")
        st.stop()

    if st.session_state.start_time is None:
        if st.button("Start Test"):
            st.session_state.start_time = time.time()
            st.rerun()

    else:
        # TIMER
        total_time = 3600
        remaining = int(total_time - (time.time() - st.session_state.start_time))

        st.warning(f"⏳ Time Left: {remaining//60} min {remaining%60} sec")

        if remaining <= 0:
            st.session_state.submitted = True

        # QUESTIONS
        cursor.execute("""
        (SELECT * FROM question_bank WHERE subject='Aptitude' ORDER BY RAND() LIMIT 20)
        UNION ALL
        (SELECT * FROM question_bank WHERE subject='Verbal' ORDER BY RAND() LIMIT 20)
        UNION ALL
        (SELECT * FROM question_bank WHERE subject='C++' ORDER BY RAND() LIMIT 20)
        """)
        questions = cursor.fetchall()

        with st.form("exam"):
            for i, q in enumerate(questions):
                st.radio(
                    f"Q{i+1}: {q[2]}",
                    ["A","B","C","D"],
                    format_func=lambda x, q=q: q[3] if x=="A" else q[4] if x=="B" else q[5] if x=="C" else q[6],
                    key=f"q{i}"
                )

            submit = st.form_submit_button("Submit Exam")

        if submit or st.session_state.submitted:
            score = 0

            for i, q in enumerate(questions):
                if st.session_state.get(f"q{i}") == q[7]:
                    score += 1

            percentage = (score / 60) * 100

            cursor.execute("""
            INSERT INTO results (student_id,score,percentage,test_date)
            VALUES (%s,%s,%s,NOW())
            """, (st.session_state.user, score, percentage))
            db.commit()

            st.success(f"✅ Score: {score}/60")
            st.info(f"📊 Percentage: {percentage:.2f}%")

            # PDF GENERATION
            file = "result.pdf"
            c = canvas.Canvas(file, pagesize=letter)
            c.drawString(100,700,"Placement Test Result")
            c.drawString(100,650,f"Score: {score}/60")
            c.drawString(100,600,f"Percentage: {percentage:.2f}%")
            c.save()

            with open(file,"rb") as f:
                st.download_button("📄 Download Result PDF", f)

            st.session_state.start_time = None
            st.session_state.submitted = False

    db.close()

# ---------- ADMIN ----------
elif menu == "Admin":
    st.title("⚙️ Admin Panel (CSV Upload)")

    uploaded = st.file_uploader("Upload CSV")

    if uploaded:
        df = pd.read_csv(uploaded)

        db = get_db()
        cursor = db.cursor()

        for _, row in df.iterrows():
            cursor.execute("""
            INSERT INTO question_bank 
            (subject,question,option_a,option_b,option_c,option_d,correct_option)
            VALUES (%s,%s,%s,%s,%s,%s,%s)
            """, (
                row['subject'],
                row['question'],
                row['option_a'],
                row['option_b'],
                row['option_c'],
                row['option_d'],
                row['correct_option']
            ))

        db.commit()
        db.close()

        st.success("✅ Questions uploaded successfully!")