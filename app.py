"""Secret Santa Generator (PY-059) - 3D animated edition.

Run with:  python -m streamlit run app.py
"""

import csv
import html
import io
import random
import re
import smtplib
import zipfile
from datetime import date
from email.message import EmailMessage
from pathlib import Path

import streamlit as st

APP_DIR = Path(__file__).parent
OUTPUT_DIR = APP_DIR / "secret_santa_files"
EMAIL_PATTERN = re.compile(r"[^@\s,;]+@[^@\s,;]+\.[^@\s,;]+")


# ---------- Loading ----------

def read_rows(text, first_header):
    """Read CSV text into rows of two values, skipping blanks and the header."""
    rows = []
    for row in csv.reader(io.StringIO(text)):
        cells = [c.strip() for c in row] + ["", ""]
        if cells[0] and cells[0].lower() != first_header:
            rows.append((cells[0], cells[1]))
    return rows


def load_people(text):
    """One person per line: name, or name,email. Returns {name: email}."""
    people, seen = {}, set()
    for name, email in read_rows(text, "name"):
        if name.lower() in seen:
            raise ValueError(f"'{name}' appears twice. Add a surname or initial.")
        seen.add(name.lower())
        people[name] = email
    return people


def load_last_year(text):
    """Return a set of (giver, receiver) pairs in lower case."""
    return {(g.lower(), r.lower()) for g, r in read_rows(text, "giver") if r}


def load_never(text, names):
    """'Never pair' rules, one 'A, B' per line. Works in both directions."""
    known = {n.lower() for n in names}
    rules, unknown = set(), []
    for a, b in read_rows(text, ""):
        if a.lower() in known and b.lower() in known:
            rules.add((a.lower(), b.lower()))
            rules.add((b.lower(), a.lower()))
        else:
            unknown.append(f"{a}, {b}")
    return rules, unknown


# ---------- Pairing ----------

def is_allowed(giver, receiver, blocked):
    g, r = giver.lower(), receiver.lower()
    return g != r and (g, r) not in blocked


def make_pairs(names, blocked, single_loop=False, attempts=20000):
    """Shuffle until every pair obeys the rules. Returns None if none is found.

    single_loop=True makes one big circle (A->B->C->...->A) so nobody
    swaps gifts with just one other person.
    """
    rng = random.SystemRandom()
    order = list(names)
    for _ in range(attempts):
        rng.shuffle(order)
        if single_loop:
            pairs = {order[i]: order[(i + 1) % len(order)] for i in range(len(order))}
        else:
            pairs = dict(zip(names, order))
        if all(is_allowed(g, r, blocked) for g, r in pairs.items()):
            return pairs
    return None


def verify(pairs, names, last_year, never, single_loop):
    """Check the rules again, separately from the code that made the pairs."""
    checks = {
        "Everyone gives exactly one gift": sorted(pairs) == sorted(names),
        "Everyone receives exactly one gift": sorted(pairs.values()) == sorted(names),
        "Nobody got themselves": all(g.lower() != r.lower() for g, r in pairs.items()),
        "No repeats from last year": all(
            (g.lower(), r.lower()) not in last_year for g, r in pairs.items()),
        "No 'never pair' rule broken": all(
            (g.lower(), r.lower()) not in never for g, r in pairs.items()),
    }
    if single_loop:
        walk, current = 0, names[0]
        while True:
            current, walk = pairs[current], walk + 1
            if current == names[0] or walk > len(names):
                break
        checks["One single gift circle"] = walk == len(names)
    return checks


# ---------- Files ----------

def message_for(giver, receiver, budget, note):
    lines = [f"Hi {giver},", "", f"You are the Secret Santa for: {receiver}", ""]
    if budget:
        lines += [f"Gift budget: {budget}", ""]
    if note:
        lines += [note, ""]
    lines.append("Please keep it a secret!")
    return "\n".join(lines) + "\n"


def file_name(number, name):
    safe = re.sub(r"[^\w-]+", "_", name).strip("_") or "person"
    return f"santa_{number:02d}_{safe}.txt"


def build_zip(pairs, budget, note):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for number, (giver, receiver) in enumerate(pairs.items(), start=1):
            archive.writestr(file_name(number, giver),
                             message_for(giver, receiver, budget, note))
    return buffer.getvalue()


def save_files(pairs, budget, note):
    OUTPUT_DIR.mkdir(exist_ok=True)
    for old in OUTPUT_DIR.glob("santa_*.txt"):  # remove files from an earlier draw
        old.unlink()
    for number, (giver, receiver) in enumerate(pairs.items(), start=1):
        path = OUTPUT_DIR / file_name(number, giver)
        path.write_text(message_for(giver, receiver, budget, note), encoding="utf-8")
    return OUTPUT_DIR


def pairs_csv(pairs):
    """This year's pairs, to upload as 'last year' next time."""
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["giver", "receiver"])
    writer.writerows(pairs.items())
    return output.getvalue()


# ---------- Email ----------

def send_emails(pairs, people, sender, password, budget, note):
    """Send each person only their own match. Returns (sent count, failed names)."""
    sent, failed = 0, []
    with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=30) as server:
        server.login(sender, password)
        for giver, receiver in pairs.items():
            try:
                message = EmailMessage()
                message["Subject"] = "🎅 Your Secret Santa match"
                message["From"] = sender
                message["To"] = people[giver]
                message.set_content(message_for(giver, receiver, budget, note))
                server.send_message(message)
                sent += 1
            except (smtplib.SMTPException, OSError, ValueError):
                failed.append(giver)
    return sent, failed


# ---------- Look and feel (3D + animation) ----------

CSS = """
<style>
.stApp{background:radial-gradient(ellipse at top,#16365a 0%,#0b1d2e 55%,#060f19 100%);}
.block-container{max-width:1100px;padding-top:1.5rem;}
header[data-testid="stHeader"]{background:transparent;}
h1,h2,h3,p,label,span,li{color:#f3f7fb;}
section[data-testid="stSidebar"]{background:#0f2740;border-right:3px solid #ff4d6d;}
/* snow */
.snow{position:fixed;inset:0;pointer-events:none;z-index:0;overflow:hidden;}
.snow i{position:absolute;top:-30px;color:#fff;font-style:normal;opacity:.8;
 animation:fall linear infinite;}
@keyframes fall{to{transform:translate3d(40px,110vh,0) rotate(360deg);}}
/* 3D hero */
.hero{display:flex;align-items:center;gap:36px;padding:22px 28px;margin-bottom:18px;
 border:3px solid transparent;border-radius:22px;
 background:linear-gradient(#10294a,#10294a) padding-box,
 linear-gradient(120deg,#ff4d6d,#ffd166,#06d6a0,#4cc9f0) border-box;
 box-shadow:0 18px 40px rgba(0,0,0,.45);}
.scene{width:120px;height:120px;perspective:600px;flex:none;margin:10px 20px 10px 10px;}
.cube{width:100%;height:100%;position:relative;transform-style:preserve-3d;
 animation:spin 9s linear infinite;}
.cube div{position:absolute;width:100px;height:100px;display:flex;align-items:center;
 justify-content:center;font-size:46px;border:3px solid #ffd166;border-radius:10px;
 backdrop-filter:blur(2px);}
.cube .f{transform:translateZ(50px);background:#d62839cc;}
.cube .b{transform:rotateY(180deg) translateZ(50px);background:#2a9d8fcc;}
.cube .r{transform:rotateY(90deg) translateZ(50px);background:#3a86ffcc;}
.cube .l{transform:rotateY(-90deg) translateZ(50px);background:#f4a261cc;}
.cube .t{transform:rotateX(90deg) translateZ(50px);background:#9b5de5cc;}
.cube .d{transform:rotateX(-90deg) translateZ(50px);background:#06d6a0cc;}
@keyframes spin{from{transform:rotateX(-20deg) rotateY(0);}
 to{transform:rotateX(-20deg) rotateY(360deg);}}
.hero h1{margin:0;font-size:2.3rem;text-shadow:0 4px 0 #8d0f20,0 8px 14px #000;}
.hero p{margin:6px 0 0;color:#cfe3f5;}
.badge{display:inline-block;margin-top:10px;padding:4px 14px;border-radius:999px;
 border:2px solid #ffd166;color:#ffd166;font-weight:700;}
/* metric cards */
div[data-testid="stMetric"]{background:#12304f;border:2px solid #4cc9f0;border-radius:16px;
 padding:14px 18px;box-shadow:0 8px 0 #0a1a2b,0 14px 24px rgba(0,0,0,.4);
 transition:transform .25s;}
div[data-testid="stMetric"]:hover{transform:perspective(500px) rotateX(6deg) translateY(-4px);}
div[data-testid="stColumn"]:nth-child(2) div[data-testid="stMetric"]{border-color:#ffd166;}
div[data-testid="stColumn"]:nth-child(3) div[data-testid="stMetric"]{border-color:#06d6a0;}
div[data-testid="stColumn"]:nth-child(4) div[data-testid="stMetric"]{border-color:#ff4d6d;}
/* buttons */
.stButton>button,.stDownloadButton>button{border:2px solid #ffd166;border-radius:14px;
 font-weight:700;background:linear-gradient(180deg,#ff4d6d,#c1121f);color:#fff;
 box-shadow:0 6px 0 #7a0c16,0 10px 18px rgba(0,0,0,.4);
 transition:transform .15s,box-shadow .15s;}
.stButton>button:hover,.stDownloadButton>button:hover{transform:translateY(-3px);
 border-color:#fff;color:#fff;}
.stButton>button:active,.stDownloadButton>button:active{transform:translateY(5px);
 box-shadow:0 1px 0 #7a0c16;}
/* colourful tabs */
.stTabs [data-baseweb="tab-list"]{gap:10px;border-bottom:3px solid #1f4670;padding-bottom:6px;}
.stTabs [data-baseweb="tab"]{border:2px solid;border-radius:14px 14px 0 0;padding:8px 20px;
 background:#10294a;font-weight:700;}
.stTabs [data-baseweb="tab"]:nth-of-type(1){border-color:#ff4d6d;color:#ff8fa3;}
.stTabs [data-baseweb="tab"]:nth-of-type(2){border-color:#06d6a0;color:#7ff0cf;}
.stTabs [data-baseweb="tab"]:nth-of-type(3){border-color:#ffd166;color:#ffe29a;}
.stTabs [data-baseweb="tab"]:nth-of-type(4){border-color:#4cc9f0;color:#9bdff5;}
.stTabs [aria-selected="true"]{background:#1b4a7a;transform:translateY(-3px);}
.stTabs [data-baseweb="tab-highlight"]{display:none;}
.stTabs [data-baseweb="tab-panel"]{border:2px solid #1f4670;border-radius:0 16px 16px 16px;
 background:#0e2540;padding:20px;margin-top:-3px;}
/* inputs, expanders, alerts */
div[data-testid="stExpander"]{border:2px solid #9b5de5;border-radius:16px;background:#10294a;}
div[data-baseweb="select"]>div,div[data-baseweb="input"],textarea{border-radius:12px;}
div[data-testid="stAlert"]{border:2px solid #4cc9f0;border-radius:14px;}
div[data-testid="stDataFrame"]{border:2px solid #4cc9f0;border-radius:14px;overflow:hidden;}
/* flip card */
.stage{perspective:900px;display:flex;justify-content:center;margin:14px 0;}
.card{width:340px;padding:28px 24px;text-align:center;border:4px solid #ffd166;
 border-radius:22px;background:linear-gradient(145deg,#d62839,#7a0c16);
 box-shadow:0 20px 40px rgba(0,0,0,.55),inset 0 0 30px rgba(255,255,255,.12);
 animation:flip 1s cubic-bezier(.2,.8,.2,1) both;transform-style:preserve-3d;}
.card .to{color:#ffe29a;letter-spacing:2px;font-size:.85rem;}
.card .who{font-size:2.4rem;font-weight:800;margin:8px 0;text-shadow:0 3px 0 #4a060e;}
.card small{color:#ffe;}
@keyframes flip{from{transform:rotateY(180deg) scale(.6);opacity:0;}
 to{transform:rotateY(0) scale(1);opacity:1;}}
.chip{display:inline-block;margin:4px;padding:6px 14px;border-radius:999px;
 border:2px solid #4cc9f0;background:#12304f;color:#fff;font-weight:600;}
.chip:nth-child(3n){border-color:#ffd166;}.chip:nth-child(3n+1){border-color:#06d6a0;}
</style>
"""


def snow_html(count=26):
    rng = random.Random(7)  # fixed seed: same pretty snowfall every run
    flakes = "".join(
        f'<i style="left:{rng.randint(0, 98)}%;font-size:{rng.randint(10, 24)}px;'
        f'animation-duration:{rng.randint(8, 18)}s;animation-delay:-{rng.randint(0, 18)}s">'
        f'{rng.choice(["❄", "❅", "❆"])}</i>' for _ in range(count))
    return f'<div class="snow">{flakes}</div>'


def hero_html():
    today = date.today()
    xmas = date(today.year, 12, 25)
    if today > xmas:
        xmas = date(today.year + 1, 12, 25)
    days = (xmas - today).days
    badge = "🎄 It's Christmas today!" if days == 0 else f"🎄 {days} days to Christmas"
    return (
        '<div class="hero"><div class="scene"><div class="cube">'
        '<div class="f">🎁</div><div class="b">🎅</div><div class="r">🎄</div>'
        '<div class="l">⭐</div><div class="t">❄️</div><div class="d">🔔</div>'
        '</div></div><div><h1>Secret Santa Generator</h1>'
        '<p>Fair, secret gift pairs: no self-pairs, no repeats, your own rules.</p>'
        f'<span class="badge">{badge}</span></div></div>')


# ---------- UI ----------

def show_details():
    """Project, team and usage information."""
    with st.expander("ℹ️ Project details and how to use"):
        st.markdown("""
**Project PY-059 · Python Hackathon · A.Y. 2026-27 · Batch B-27**

**Problem:** the class wants a Secret Santa without anyone getting themselves.

**How to use**
1. Choose where to load names from in the sidebar (and set any rules).
2. Click **Generate pairs**.
3. Each person opens the **Reveal** tab and picks their own name.
4. Check the rules in **Verify**, then share through **Files** or **Email**.

**How pairing works:** the names are shuffled again and again until every rule
holds. Optional extras: *never pair* couples, one single gift circle, a budget.

**Team**

| Name | Roll number |
|---|---|
| Rajaboina Kiran (Leader) | 26MVCSDR0074 |
| Medichelmi Cheran Teja | 26MVCSDR0057 |
| Sola Upendra | 26MVCSDR0079 |

**Guide:** Arevarapu Ramesh
""")


def get_inputs():
    """Return the sidebar choices."""
    with st.sidebar:
        st.header("🎁 Setup")
        source = st.radio("Load names from", ["Sample names", "Upload CSV", "Type names"])
        names_text, last_text = "", ""
        if source == "Sample names":
            names_text = (APP_DIR / "names.csv").read_text(encoding="utf-8")
            last_text = (APP_DIR / "last_year.csv").read_text(encoding="utf-8")
            st.caption("Made-up people with example.com addresses.")
        else:
            if source == "Upload CSV":
                upload = st.file_uploader("Names (name,email)", type=["csv", "txt"])
                if upload:
                    names_text = upload.getvalue().decode("utf-8-sig")
            else:
                names_text = st.text_area("One per line: name,email (email optional)")
            previous = st.file_uploader("Last year's pairs (optional)", type=["csv"])
            if previous:
                last_text = previous.getvalue().decode("utf-8-sig")
        st.divider()
        st.subheader("✨ Extra rules")
        never_text = st.text_area("Never pair (one 'Name, Name' per line)",
                                  placeholder="Asha, Ravi", height=90)
        single_loop = st.checkbox("One single gift circle",
                                  help="A gives to B, B to C ... the last gives to A.")
        budget = st.text_input("Gift budget (optional)", placeholder="₹500")
        note = st.text_input("Message for everyone (optional)",
                             placeholder="Party on 24 Dec, 5 pm")
    return names_text, last_text, never_text, single_loop, budget.strip(), note.strip()


def reveal_tab(pairs, names, budget, note):
    st.write("Pick **your own** name and press the button. "
             "Look away, everyone else! 👀")
    who = st.selectbox("Who are you?", names, key="who")
    left, right = st.columns(2)
    if left.button("🎴 Reveal my match", key="show"):
        st.session_state["shown"] = who
    if right.button("🙈 Hide it", key="hide"):
        st.session_state["shown"] = None
    if st.session_state.get("shown") == who:
        extra = f"<small>Budget: {html.escape(budget)}</small><br>" if budget else ""
        extra += f"<small>{html.escape(note)}</small>" if note else ""
        st.markdown(
            f'<div class="stage"><div class="card"><div class="to">'
            f'{html.escape(who).upper()}, YOU GIVE A GIFT TO</div>'
            f'<div class="who">🎅 {html.escape(pairs[who])}</div>{extra}</div></div>',
            unsafe_allow_html=True)


def email_tab(pairs, names, people, budget, note):
    missing = [n for n in names if not EMAIL_PATTERN.fullmatch(people[n])]
    examples = [n for n in names if people[n].lower().endswith("@example.com")]
    if missing:
        st.warning("Missing or invalid email: " + ", ".join(missing))
    elif examples:
        st.info("Sample addresses cannot receive email. Load real ones to send.")
    else:
        st.write("Uses Gmail. Create an **App Password** in your Google account; "
                 "your normal password will not work.")
        sender = st.text_input("Your Gmail address")
        password = st.text_input("App password", type="password")
        confirm = st.checkbox(f"Send {len(pairs)} emails to the people listed")
        st.caption("Copies stay in your Sent folder. Do not open them.")
        if st.button("📨 Send secretly", disabled=not confirm):
            if not sender or not password:
                st.warning("Enter your Gmail address and app password.")
                return
            try:
                with st.spinner("Sending..."):
                    sent, failed = send_emails(pairs, people, sender,
                                               password.replace(" ", ""), budget, note)
                st.success(f"Sent {sent} of {len(pairs)} emails.")
                if failed:
                    st.error("Not sent to: " + ", ".join(failed))
            except (smtplib.SMTPException, OSError, ValueError) as error:
                st.error(f"Could not send: {error}")


def main():
    st.set_page_config(page_title="Secret Santa Generator", page_icon="🎅", layout="wide")
    st.markdown(CSS + snow_html() + hero_html(), unsafe_allow_html=True)
    show_details()

    try:
        names_text, last_text, never_text, single_loop, budget, note = get_inputs()
        people = load_people(names_text)
        last_year = load_last_year(last_text)
        names = list(people)
        never, unknown = load_never(never_text, names)
    except (ValueError, csv.Error) as error:  # also covers badly encoded files
        st.error(f"Could not load the file: {error}")
        return
    if unknown:
        st.warning("Ignored 'never pair' lines with unknown names: " + "; ".join(unknown))

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("👥 People", len(names))
    c2.metric("🔁 Last year's pairs", len(last_year))
    c3.metric("🚫 Never-pair rules", len(never) // 2)
    c4.metric("💰 Budget", budget or "Not set")

    if len(names) < 3:
        st.info("Add at least 3 people to start.")
        return

    st.markdown("".join(f'<span class="chip">{html.escape(n)}</span>' for n in names),
                unsafe_allow_html=True)

    # Forget old pairs if anything that affects the draw changes
    signature = (tuple(people.items()), tuple(sorted(last_year)),
                 tuple(sorted(never)), single_loop)
    if st.session_state.get("signature") != signature:
        st.session_state.update(signature=signature, pairs=None, shown=None)

    if st.button("🎲 Generate pairs", type="primary"):
        st.session_state["shown"] = None
        st.session_state["pairs"] = make_pairs(names, last_year | never, single_loop)
        if st.session_state["pairs"] is None:
            st.error("No valid pairing found. The rules block too many choices.")
        else:
            st.balloons()

    pairs = st.session_state.get("pairs")
    if not pairs:
        return

    reveal, verify_tab, files_tab, mail_tab = st.tabs(
        ["🎴 Reveal", "✅ Verify", "📁 Files", "✉️ Email"])

    with reveal:
        reveal_tab(pairs, names, budget, note)

    with verify_tab:
        for rule, passed in verify(pairs, names, last_year, never, single_loop).items():
            if passed:
                st.success(rule)
            else:
                st.error(f"Failed: {rule}")
        if st.checkbox("Reveal all pairs (spoils the secret)"):
            st.dataframe([{"Giver": g, "Receiver": r} for g, r in pairs.items()],
                         hide_index=True)

    with files_tab:
        st.write("Each person gets one file showing only their own match.")
        if st.button("💾 Save files to folder"):
            try:
                st.success(f"Saved {len(pairs)} files in {save_files(pairs, budget, note)}")
            except OSError as error:
                st.error(f"Could not save the files: {error}")
        st.download_button("⬇️ Download all files (zip)", build_zip(pairs, budget, note),
                           file_name="secret_santa_files.zip", mime="application/zip")
        st.download_button("📄 Download pairs for next year (spoils the secret)",
                           pairs_csv(pairs), file_name="last_year.csv", mime="text/csv")

    with mail_tab:
        email_tab(pairs, names, people, budget, note)


if __name__ == "__main__":
    main()
