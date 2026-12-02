from __future__ import annotations

import hashlib
import json
import os
import tkinter as tk
from tkinter import ttk


USER_DATA_FILE = "users.json"


def hash_password(password: str) -> str:
    return hashlib.sha256(password.encode("utf-8")).hexdigest()


def load_users() -> dict[str, str]:
    if not os.path.exists(USER_DATA_FILE):
        return {}
    try:
        with open(USER_DATA_FILE, "r", encoding="utf-8") as file:
            data = json.load(file)
            return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def save_user(username: str, password_hash: str) -> bool:
    users = load_users()
    if username in users:
        return False
    users[username] = password_hash
    with open(USER_DATA_FILE, "w", encoding="utf-8") as file:
        json.dump(users, file, indent=4)
    return True


class AuthWindow:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("Sign In / Sign Up")
        self.root.geometry("420x520")
        self.root.minsize(380, 480)
        self.root.configure(bg="#f1f5f9")

        self._setup_styles()

        self.container = tk.Frame(
            self.root,
            bg="#ffffff",
            padx=28,
            pady=28,
            highlightbackground="#cbd5e1",
            highlightthickness=1,
        )
        self.container.pack(fill="both", expand=True, padx=24, pady=24)

        self.show_login_view()

    def _setup_styles(self) -> None:
        style = ttk.Style()
        style.theme_use("clam")
        style.configure(
            "Primary.TButton",
            font=("Segoe UI", 10, "bold"),
            padding=8,
        )
        style.configure(
            "Success.TButton",
            font=("Segoe UI", 10, "bold"),
            padding=8,
        )

    def _clear_container(self) -> None:
        for widget in self.container.winfo_children():
            widget.destroy()

    # ------------------------------------------------------------------
    # HALAMAN SIGN IN (LOGIN)
    # ------------------------------------------------------------------
    def show_login_view(self) -> None:
        self._clear_container()

        tk.Label(
            self.container,
            text="Sign In",
            bg="#ffffff",
            fg="#0f172a",
            font=("Segoe UI", 20, "bold"),
        ).pack(pady=(6, 4))

        tk.Label(
            self.container,
            text="Belum punya akun? Buat username & password lewat Sign Up dulu.",
            bg="#ffffff",
            fg="#b45309",
            font=("Segoe UI", 9, "bold"),
            wraplength=310,
            justify="center",
        ).pack(pady=(0, 18))

        # Username
        tk.Label(
            self.container,
            text="Username",
            bg="#ffffff",
            fg="#334155",
            font=("Segoe UI", 9, "bold"),
            anchor="w",
        ).pack(fill="x")

        self.login_user_var = tk.StringVar()
        user_entry = tk.Entry(
            self.container,
            textvariable=self.login_user_var,
            font=("Segoe UI", 10),
            bg="#f8fafc",
            fg="#0f172a",
            relief="solid",
            bd=1,
        )
        user_entry.pack(fill="x", ipady=6, pady=(4, 14))
        user_entry.focus_set()

        # Password + Toggle
        tk.Label(
            self.container,
            text="Password",
            bg="#ffffff",
            fg="#334155",
            font=("Segoe UI", 9, "bold"),
            anchor="w",
        ).pack(fill="x")

        pass_row = tk.Frame(self.container, bg="#ffffff")
        pass_row.pack(fill="x", pady=(4, 6))

        self.login_pass_var = tk.StringVar()
        self.login_pass_entry = tk.Entry(
            pass_row,
            textvariable=self.login_pass_var,
            show="•",
            font=("Segoe UI", 10),
            bg="#f8fafc",
            fg="#0f172a",
            relief="solid",
            bd=1,
        )
        self.login_pass_entry.pack(side="left", fill="x", expand=True, ipady=6)

        self.login_show_pass = False
        self.login_toggle_btn = tk.Button(
            pass_row,
            text="Lihat",
            font=("Segoe UI", 8, "bold"),
            bg="#e2e8f0",
            fg="#0f172a",
            relief="flat",
            padx=10,
            cursor="hand2",
            command=self._toggle_login_pass,
        )
        self.login_toggle_btn.pack(side="left", padx=(6, 0), ipady=5)

        # Pesan status
        self.login_status_lbl = tk.Label(
            self.container,
            text="",
            bg="#ffffff",
            fg="#dc2626",
            font=("Segoe UI", 9),
            wraplength=310,
            justify="center",
        )
        self.login_status_lbl.pack(pady=(6, 10))

        # Tombol Sign In
        tk.Button(
            self.container,
            text="Sign In",
            font=("Segoe UI", 10, "bold"),
            bg="#2563eb",
            fg="#ffffff",
            activebackground="#1d4ed8",
            activeforeground="#ffffff",
            relief="flat",
            cursor="hand2",
            command=self._handle_login,
        ).pack(fill="x", ipady=7)

        self.login_pass_entry.bind("<Return>", lambda _e: self._handle_login())
        user_entry.bind("<Return>", lambda _e: self._handle_login())

        # Switch ke Sign Up
        switch_row = tk.Frame(self.container, bg="#ffffff")
        switch_row.pack(pady=(20, 0))

        tk.Label(
            switch_row,
            text="Belum punya akun?",
            bg="#ffffff",
            fg="#64748b",
            font=("Segoe UI", 9),
        ).pack(side="left")

        tk.Button(
            switch_row,
            text="Sign Up dulu",
            bg="#ffffff",
            fg="#2563eb",
            activebackground="#ffffff",
            activeforeground="#1d4ed8",
            font=("Segoe UI", 9, "bold"),
            bd=0,
            relief="flat",
            cursor="hand2",
            command=self.show_register_view,
        ).pack(side="left", padx=(4, 0))

    def _toggle_login_pass(self) -> None:
        self.login_show_pass = not self.login_show_pass
        self.login_pass_entry.configure(show="" if self.login_show_pass else "•")
        self.login_toggle_btn.configure(text="Sembunyi" if self.login_show_pass else "Lihat")

    def _handle_login(self) -> None:
        username = self.login_user_var.get().strip()
        password = self.login_pass_var.get()

        if not username or not password:
            self.login_status_lbl.configure(
                text="Username dan password harus diisi.",
                fg="#dc2626",
            )
            return

        users = load_users()
        if username not in users:
            self.login_status_lbl.configure(
                text="Akun belum terdaftar. Silakan Sign Up terlebih dahulu.",
                fg="#dc2626",
            )
            return

        if users[username] != hash_password(password):
            self.login_status_lbl.configure(
                text="Password salah.",
                fg="#dc2626",
            )
            return

        self.show_welcome_view(username)

    # ------------------------------------------------------------------
    # HALAMAN SIGN UP (BUAT USERNAME & PASSWORD)
    # ------------------------------------------------------------------
    def show_register_view(self) -> None:
        self._clear_container()

        tk.Label(
            self.container,
            text="Sign Up",
            bg="#ffffff",
            fg="#0f172a",
            font=("Segoe UI", 20, "bold"),
        ).pack(pady=(4, 4))

        tk.Label(
            self.container,
            text="Buat username dan password baru untuk bisa Sign In.",
            bg="#ffffff",
            fg="#64748b",
            font=("Segoe UI", 9),
            wraplength=310,
            justify="center",
        ).pack(pady=(0, 16))

        # Buat Username
        tk.Label(
            self.container,
            text="Buat Username",
            bg="#ffffff",
            fg="#334155",
            font=("Segoe UI", 9, "bold"),
            anchor="w",
        ).pack(fill="x")

        self.reg_user_var = tk.StringVar()
        reg_user_entry = tk.Entry(
            self.container,
            textvariable=self.reg_user_var,
            font=("Segoe UI", 10),
            bg="#f8fafc",
            fg="#0f172a",
            relief="solid",
            bd=1,
        )
        reg_user_entry.pack(fill="x", ipady=5, pady=(3, 10))
        reg_user_entry.focus_set()

        # Buat Password
        tk.Label(
            self.container,
            text="Buat Password (min. 6 karakter)",
            bg="#ffffff",
            fg="#334155",
            font=("Segoe UI", 9, "bold"),
            anchor="w",
        ).pack(fill="x")

        self.reg_pass_var = tk.StringVar()
        self.reg_pass_entry = tk.Entry(
            self.container,
            textvariable=self.reg_pass_var,
            show="•",
            font=("Segoe UI", 10),
            bg="#f8fafc",
            fg="#0f172a",
            relief="solid",
            bd=1,
        )
        self.reg_pass_entry.pack(fill="x", ipady=5, pady=(3, 10))

        # Konfirmasi Password
        tk.Label(
            self.container,
            text="Konfirmasi Password",
            bg="#ffffff",
            fg="#334155",
            font=("Segoe UI", 9, "bold"),
            anchor="w",
        ).pack(fill="x")

        self.reg_confirm_var = tk.StringVar()
        self.reg_confirm_entry = tk.Entry(
            self.container,
            textvariable=self.reg_confirm_var,
            show="•",
            font=("Segoe UI", 10),
            bg="#f8fafc",
            fg="#0f172a",
            relief="solid",
            bd=1,
        )
        self.reg_confirm_entry.pack(fill="x", ipady=5, pady=(3, 6))

        self.reg_show_pass = False
        tk.Checkbutton(
            self.container,
            text="Tampilkan password",
            bg="#ffffff",
            fg="#475569",
            activebackground="#ffffff",
            font=("Segoe UI", 8),
            command=self._toggle_reg_pass,
        ).pack(anchor="w")

        self.reg_status_lbl = tk.Label(
            self.container,
            text="",
            bg="#ffffff",
            fg="#dc2626",
            font=("Segoe UI", 9),
            wraplength=310,
            justify="center",
        )
        self.reg_status_lbl.pack(pady=(4, 8))

        tk.Button(
            self.container,
            text="Buat Akun (Sign Up)",
            font=("Segoe UI", 10, "bold"),
            bg="#059669",
            fg="#ffffff",
            activebackground="#047857",
            activeforeground="#ffffff",
            relief="flat",
            cursor="hand2",
            command=self._handle_register,
        ).pack(fill="x", ipady=7)

        switch_row = tk.Frame(self.container, bg="#ffffff")
        switch_row.pack(pady=(14, 0))

        tk.Label(
            switch_row,
            text="Sudah punya akun?",
            bg="#ffffff",
            fg="#64748b",
            font=("Segoe UI", 9),
        ).pack(side="left")

        tk.Button(
            switch_row,
            text="Kembali ke Sign In",
            bg="#ffffff",
            fg="#2563eb",
            activebackground="#ffffff",
            activeforeground="#1d4ed8",
            font=("Segoe UI", 9, "bold"),
            bd=0,
            relief="flat",
            cursor="hand2",
            command=self.show_login_view,
        ).pack(side="left", padx=(4, 0))

    def _toggle_reg_pass(self) -> None:
        self.reg_show_pass = not self.reg_show_pass
        show_char = "" if self.reg_show_pass else "•"
        self.reg_pass_entry.configure(show=show_char)
        self.reg_confirm_entry.configure(show=show_char)

    def _handle_register(self) -> None:
        username = self.reg_user_var.get().strip()
        password = self.reg_pass_var.get()
        confirm = self.reg_confirm_var.get()

        if not username or not password or not confirm:
            self.reg_status_lbl.configure(
                text="Semua kolom wajib diisi.",
                fg="#dc2626",
            )
            return

        if len(username) < 3:
            self.reg_status_lbl.configure(
                text="Username minimal 3 karakter.",
                fg="#dc2626",
            )
            return

        if len(password) < 6:
            self.reg_status_lbl.configure(
                text="Password minimal 6 karakter.",
                fg="#dc2626",
            )
            return

        if password != confirm:
            self.reg_status_lbl.configure(
                text="Konfirmasi password tidak sama.",
                fg="#dc2626",
            )
            return

        if not save_user(username, hash_password(password)):
            self.reg_status_lbl.configure(
                text="Username sudah dipakai. Pilih username lain.",
                fg="#dc2626",
            )
            return

        self.reg_status_lbl.configure(
            text="Akun berhasil dibuat! Mengarahkan ke Sign In...",
            fg="#047857",
        )
        self.root.after(1000, self.show_login_view)

    # ------------------------------------------------------------------
    # HALAMAN SETELAH LOGIN BERHASIL
    # ------------------------------------------------------------------
    def show_welcome_view(self, username: str) -> None:
        self._clear_container()

        tk.Label(
            self.container,
            text="Berhasil Sign In",
            bg="#ffffff",
            fg="#047857",
            font=("Segoe UI", 18, "bold"),
        ).pack(pady=(35, 8))

        tk.Label(
            self.container,
            text=f"Halo, {username}!",
            bg="#ffffff",
            fg="#0f172a",
            font=("Segoe UI", 14, "bold"),
        ).pack(pady=(0, 6))

        tk.Label(
            self.container,
            text="Kamu sudah masuk menggunakan akun yang terdaftar.",
            bg="#ffffff",
            fg="#64748b",
            font=("Segoe UI", 9),
            wraplength=290,
            justify="center",
        ).pack(pady=(0, 28))

        tk.Button(
            self.container,
            text="Sign Out",
            font=("Segoe UI", 10, "bold"),
            bg="#dc2626",
            fg="#ffffff",
            activebackground="#b91c1c",
            activeforeground="#ffffff",
            relief="flat",
            padx=20,
            cursor="hand2",
            command=self.show_login_view,
        ).pack(ipady=6)


def main() -> None:
    root = tk.Tk()
    AuthWindow(root)
    root.mainloop()


if __name__ == "__main__":
    main()