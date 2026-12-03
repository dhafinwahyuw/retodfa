"""
Flask web server for RE to DFA converter.
Reuses the core logic from RetoDFA.py.
Authentication backed by Supabase (users table).
"""
from __future__ import annotations

from functools import wraps
import os
import sys

from dotenv import load_dotenv
from flask import (
    Flask,
    jsonify,
    redirect,
    render_template,
    request,
    session,
    url_for,
)

# Direktori file ini (web/)
_WEB_DIR = os.path.dirname(os.path.abspath(__file__))
# Project root (satu level di atas web/)
_ROOT_DIR = os.path.dirname(_WEB_DIR)

# Load .env dari project root (hanya efektif di lokal; Vercel pakai env vars dashboard)
load_dotenv(os.path.join(_ROOT_DIR, ".env"))

# Pastikan project root ada di sys.path agar RetoDFA, db_auth, supabase_config bisa diimport
if _ROOT_DIR not in sys.path:
    sys.path.insert(0, _ROOT_DIR)

from RetoDFA import (
    END_MARKER,
    EPSILON_SYMBOL,
    PRESET_REGEXES,
    RegexSyntaxError,
    SyntaxNode,
    build_dfa,
    build_syntax_tree,
    compute_tree_functions,
    format_pos_set,
    generate_sample_test_strings,
    infix_to_postfix,
    insert_concat_and_augment,
    preprocess_and_validate,
    simulate_dfa,
)
from db_auth import login_user, register_user
from supabase_config import SupabaseConfig

# Template folder eksplisit agar benar di lokal maupun Vercel
app = Flask(
    __name__,
    template_folder=os.path.join(_WEB_DIR, "templates"),
    static_folder=os.path.join(_WEB_DIR, "static"),
)
app.config["SECRET_KEY"] = os.getenv("FLASK_SECRET_KEY", "dev-secret-key-change-in-production")

_supabase_cfg = None
SUPABASE_ENABLED = False


def get_supabase_status() -> bool:
    global _supabase_cfg, SUPABASE_ENABLED
    if _supabase_cfg is None:
        try:
            _supabase_cfg = SupabaseConfig()
            SUPABASE_ENABLED = (
                _supabase_cfg.is_configured()
                and _supabase_cfg.anon_key != "your_anon_key_here"
            )
        except Exception:
            SUPABASE_ENABLED = False
    return SUPABASE_ENABLED


def login_required(view):
    """Redirect ke halaman login jika user belum ada di session."""
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get("user"):
            return redirect(url_for("auth"))
        return view(*args, **kwargs)
    return wrapped


def syntax_tree_to_dict(node: SyntaxNode | None) -> dict | None:
    """Recursively convert SyntaxNode to a JSON-serializable dict."""
    if node is None:
        return None
    return {
        "val": node.val,
        "kind": node.kind,
        "pos": node.pos,
        "nullable": node.nullable,
        "firstpos": sorted(node.firstpos),
        "lastpos": sorted(node.lastpos),
        "left": syntax_tree_to_dict(node.left),
        "right": syntax_tree_to_dict(node.right),
    }


def dfa_to_dict(dfa, pos_map):
    """Convert DFA model to JSON-serializable dict."""
    states = []
    for state in dfa.states:
        name = dfa.state_names[state]
        pos_set = sorted(state)
        trans = {}
        for sym, nxt in dfa.transitions.get(state, {}).items():
            trans[sym] = dfa.state_names[nxt]
        is_start = state == dfa.start_state
        is_final = state in dfa.accepting_states
        is_dead = len(state) == 0
        states.append({
            "name": name,
            "positions": pos_set,
            "positions_str": format_pos_set(state),
            "transitions": trans,
            "is_start": is_start,
            "is_final": is_final,
            "is_dead": is_dead,
        })
    return {
        "states": states,
        "alphabet": dfa.alphabet,
        "start_state": dfa.state_names[dfa.start_state],
    }


@app.route("/")
@login_required
def index():
    return render_template("index.html", presets=PRESET_REGEXES, epsilon=EPSILON_SYMBOL)


@app.route("/api/convert", methods=["POST"])
def convert():
    data = request.get_json()
    regex = data.get("regex", "")
    include_dead = data.get("include_dead", False)

    try:
        clean_regex = preprocess_and_validate(regex)
        augmented = insert_concat_and_augment(clean_regex)
        postfix = infix_to_postfix(augmented)
        root, pos_map, total_pos = build_syntax_tree(postfix)
        followpos = compute_tree_functions(root, total_pos)
        dfa = build_dfa(root, followpos, pos_map, include_dead_state=include_dead)
    except RegexSyntaxError as err:
        return jsonify({"error": str(err)}), 400
    except Exception as err:
        return jsonify({"error": f"Gagal memproses: {err}"}), 400

    fp_table = []
    for pos in sorted(followpos.keys()):
        sym = pos_map[pos]
        fp_table.append({
            "pos": pos,
            "symbol": sym,
            "followpos": format_pos_set(followpos[pos]),
            "is_end_marker": sym == END_MARKER,
        })

    samples = generate_sample_test_strings(dfa, max_accept=4, max_reject=4)
    sample_list = [{"string": EPSILON_SYMBOL if s == "" else s, "expected": acc} for s, acc in samples]

    alpha_txt = "{" + ", ".join(dfa.alphabet) + "}" if dfa.alphabet else "∅"

    return jsonify({
        "augmented": augmented,
        "postfix": postfix,
        "total_positions": total_pos,
        "total_states": len(dfa.states),
        "alphabet": alpha_txt,
        "syntax_tree": syntax_tree_to_dict(root),
        "followpos_table": fp_table,
        "dfa": dfa_to_dict(dfa, pos_map),
        "samples": sample_list,
    })


@app.route("/api/simulate", methods=["POST"])
def simulate():
    data = request.get_json()
    regex = data.get("regex", "")
    test_string = data.get("test_string", "")
    include_dead = data.get("include_dead", False)

    try:
        clean_regex = preprocess_and_validate(regex)
        augmented = insert_concat_and_augment(clean_regex)
        postfix = infix_to_postfix(augmented)
        root, pos_map, total_pos = build_syntax_tree(postfix)
        followpos = compute_tree_functions(root, total_pos)
        dfa = build_dfa(root, followpos, pos_map, include_dead_state=include_dead)
    except RegexSyntaxError as err:
        return jsonify({"error": str(err)}), 400
    except Exception as err:
        return jsonify({"error": f"Gagal memproses: {err}"}), 400

    if test_string == EPSILON_SYMBOL and EPSILON_SYMBOL not in dfa.alphabet:
        test_string = ""

    sim = simulate_dfa(dfa, test_string)

    steps = []
    for st in sim.steps:
        steps.append({
            "step_index": st.step_index,
            "from_state": st.from_name,
            "symbol": st.symbol,
            "to_state": st.to_name,
            "is_dead": st.is_dead,
        })

    end_name = dfa.state_names[sim.final_state] if sim.final_state is not None else "∅"

    return jsonify({
        "input_string": sim.display_input(),
        "accepted": sim.accepted,
        "status": sim.status_label,
        "reason": sim.reason,
        "start_state": dfa.state_names[sim.start_state],
        "final_state": end_name,
        "steps": steps,
        "trace": sim.trace_summary(),
    })


@app.route("/api/batch", methods=["POST"])
def batch_simulate():
    data = request.get_json()
    regex = data.get("regex", "")
    strings = data.get("strings", [])
    include_dead = data.get("include_dead", False)

    try:
        clean_regex = preprocess_and_validate(regex)
        augmented = insert_concat_and_augment(clean_regex)
        postfix = infix_to_postfix(augmented)
        root, pos_map, total_pos = build_syntax_tree(postfix)
        followpos = compute_tree_functions(root, total_pos)
        dfa = build_dfa(root, followpos, pos_map, include_dead_state=include_dead)
    except RegexSyntaxError as err:
        return jsonify({"error": str(err)}), 400
    except Exception as err:
        return jsonify({"error": f"Gagal memproses: {err}"}), 400

    results = []
    accept_count = 0
    reject_count = 0

    for raw in strings:
        test_input = raw.strip()
        if not test_input:
            continue
        if test_input == EPSILON_SYMBOL and EPSILON_SYMBOL not in dfa.alphabet:
            test_input = ""

        sim = simulate_dfa(dfa, test_input)
        if sim.accepted:
            accept_count += 1
        else:
            reject_count += 1

        end_name = dfa.state_names[sim.final_state] if sim.final_state is not None else "∅"
        results.append({
            "input": sim.display_input(),
            "accepted": sim.accepted,
            "status": sim.status_label,
            "reason": sim.reason,
            "final_state": end_name,
            "trace": sim.trace_summary(),
        })

    return jsonify({
        "results": results,
        "accept_count": accept_count,
        "reject_count": reject_count,
    })


@app.route("/dhafinwahyuAppRetoDFa")
@login_required
def dhafinwahyu_app():
    return render_template("index.html", presets=PRESET_REGEXES, epsilon=EPSILON_SYMBOL)


@app.route("/auth", methods=["GET", "POST"])
def auth():
    """Halaman login/sign-up. POST diproses lewat Supabase."""
    if session.get("user"):
        return redirect(url_for("dhafinwahyu_app"))

    supabase_ready = get_supabase_status()
    mode = request.args.get("mode", "signin")

    if request.method == "POST":
        action = request.form.get("action", "login")
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        confirm = request.form.get("confirm_password", "")

        if not supabase_ready:
            return render_template(
                "auth.html",
                mode="signin",
                msg_type="error",
                message="Supabase belum dikonfigurasi. Isi SUPABASE_URL dan SUPABASE_ANON_KEY di file .env, lalu jalankan setup_database.py.",
            )

        if action == "register":
            if password != confirm:
                return render_template(
                    "auth.html",
                    mode="signup",
                    msg_type="error",
                    message="Konfirmasi password tidak sama.",
                )
            ok, msg = register_user(username, password)
            if ok:
                return redirect(url_for("auth") + "?mode=signin&registered=1")
            return render_template("auth.html", mode="signup", msg_type="error", message=msg)

        ok, msg, user_data = login_user(username, password)
        if not ok:
            return render_template("auth.html", mode="signin", msg_type="error", message=msg)

        session["user"] = {
            "id": user_data["id"],
            "username": user_data["username"],
        }
        session.permanent = True
        return redirect(url_for("dhafinwahyu_app"))

    registered = request.args.get("registered") == "1"
    if registered:
        return render_template(
            "auth.html",
            mode="signin",
            msg_type="success",
            message="Akun berhasil dibuat! Silakan Sign In.",
        )
    return render_template("auth.html", mode=mode)


@app.route("/logout")
def logout():
    session.pop("user", None)
    return redirect(url_for("auth"))


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=os.getenv("FLASK_DEBUG", "False").lower() == "true")