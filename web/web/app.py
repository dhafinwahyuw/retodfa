import os
from functools import wraps
from flask import Flask, redirect, render_template, request, session, url_for

try:
    from web.auth_store import register_user, verify_user
except ImportError:
    from auth_store import register_user, verify_user

# Jika file ini sudah punya baris `app = Flask(__name__)` di atasnya, hapus baris `app = Flask(__name__)` di bawah ini agar tidak ganda.
if "app" not in globals():
    app = Flask(__name__)

app.secret_key = os.environ.get("FLASK_SECRET_KEY", "kunci-rahasia-aplikasi-re-to-dfa")


def login_required(view_func):
    @wraps(view_func)
    def wrapped(*args, **kwargs):
        if not session.get("user"):
            return redirect(url_for("auth"))
        return view_func(*args, **kwargs)

    return wrapped


@app.before_request
def enforce_login():
    if request.endpoint in ("auth", "logout", "static"):
        return None
    if not session.get("user"):
        return redirect(url_for("auth"))
    return None


@app.route("/auth", methods=["GET", "POST"])
def auth():
    message = None
    msg_type = "error"
    mode = request.args.get("mode", "signin")

    if request.method == "POST":
        action = request.form.get("action", "login")
        username = request.form.get("username", "")
        password = request.form.get("password", "")

        if action == "register":
            mode = "signup"
            confirm = request.form.get("confirm_password", "")
            if password != confirm:
                message = "Konfirmasi password tidak sama."
            else:
                ok, text = register_user(username, password)
                message = text
                if ok:
                    msg_type = "success"
                    mode = "signin"
        else:
            mode = "signin"
            ok, text = verify_user(username, password)
            if ok:
                session["user"] = username.strip()
                return redirect(url_for("dhafinwahyu_app"))
            message = text

    return render_template("auth.html", message=message, msg_type=msg_type, mode=mode)


@app.route("/logout")
def logout():
    session.pop("user", None)
    return redirect(url_for("auth"))