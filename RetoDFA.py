from __future__ import annotations

import ctypes
import math
from collections import deque
from dataclasses import dataclass, field
import tkinter as tk
from tkinter import font as tkfont
from tkinter import ttk


# ==============================================================================
# KONFIGURASI TEMA & KONSTANTA GLOBAL
# ==============================================================================

THEME = {
    "bg_app": "#f1f5f9",
    "bg_card": "#ffffff",
    "bg_subtle": "#f8fafc",
    "bg_header_strip": "#f1f5f9",
    "border": "#cbd5e1",
    "border_soft": "#e2e8f0",
    "text_primary": "#0f172a",
    "text_secondary": "#475569",
    "text_muted": "#64748b",
    "accent": "#2563eb",
    "accent_hover": "#1d4ed8",
    "accent_soft": "#eff6ff",
    "accent_border": "#93c5fd",
    "success": "#047857",
    "success_badge": "#059669",
    "success_soft": "#ecfdf5",
    "success_border": "#6ee7b7",
    "amber": "#b45309",
    "amber_soft": "#fffbeb",
    "amber_border": "#fcd34d",
    "danger": "#b91c1c",
    "danger_badge": "#dc2626",
    "danger_soft": "#fef2f2",
    "danger_border": "#fecaca",
    "edge": "#64748b",
    "tree_edge": "#94a3b8",
    "shadow": "#e2e8f0",
}

BINARY_OPERATORS = {"|", "."}
UNARY_OPERATORS = {"*"}
ALL_OPERATORS = BINARY_OPERATORS | UNARY_OPERATORS
EPSILON_SYMBOL = "ε"
END_MARKER = "#"

PRESET_REGEXES = [
    ("(a|b)*abb", "Klasik: akhiran 'abb'"),
    ("a(a|b)*b", "Awal 'a' & akhir 'b'"),
    ("(a|b)*a(a|b)*a(a|b)*", "Minimal dua 'a'"),
    ("(0|1)*101", "Biner akhir '101'"),
    ("(a|ε)b*", "Dengan epsilon (ε)"),
]


# ==============================================================================
# BAGIAN 1: PARSER & SYNTAX TREE
# ==============================================================================


class RegexSyntaxError(ValueError):
    """Pengecualian khusus untuk kesalahan sintaks pada ekspresi regular."""


@dataclass
class SyntaxNode:
    """Representasi simpul pada Syntax Tree untuk Direct Method."""

    val: str
    kind: str  # "LEAF" | "EPS" | "CAT" | "OR" | "STAR"
    left: SyntaxNode | None = None
    right: SyntaxNode | None = None
    pos: int | None = None
    nullable: bool = False
    firstpos: set[int] = field(default_factory=set)
    lastpos: set[int] = field(default_factory=set)
    # Properti tata letak canvas
    x: float = 0.0
    y: float = 0.0
    box_w: float = 148.0
    box_h: float = 68.0
    subtree_w: float = 148.0


def preprocess_and_validate(raw_regex: str) -> str:
    """Membersihkan spasi dan memvalidasi aturan sintaks ekspresi regular."""
    cleaned = "".join(raw_regex.split())
    if not cleaned:
        raise RegexSyntaxError("Masukkan ekspresi regular terlebih dahulu.")

    if END_MARKER in cleaned:
        raise RegexSyntaxError(
            "Simbol '#' dicadangkan secara otomatis sebagai penanda akhir (augmented symbol)."
        )

    # Validasi keseimbangan tanda kurung dan deteksi kurung kosong '()'
    paren_stack: list[int] = []
    for idx, ch in enumerate(cleaned):
        if ch == "(":
            paren_stack.append(idx)
        elif ch == ")":
            if not paren_stack:
                raise RegexSyntaxError(
                    f"Tanda kurung tidak seimbang: ')' pada posisi {idx + 1} tidak memiliki pasangan '('."
                )
            open_idx = paren_stack.pop()
            if idx == open_idx + 1:
                raise RegexSyntaxError(
                    f"Tanda kurung kosong '()' pada posisi {open_idx + 1} tidak valid."
                )

    if paren_stack:
        raise RegexSyntaxError(
            f"Tanda kurung tidak seimbang: '(' pada posisi {paren_stack[-1] + 1} belum ditutup dengan ')'."
        )

    # Validasi posisi operator di awal/akhir serta kombinasi operator yang tidak valid
    if cleaned[0] in ALL_OPERATORS:
        raise RegexSyntaxError(
            f"Ekspresi tidak boleh diawali oleh operator '{cleaned[0]}'."
        )
    if cleaned[-1] in BINARY_OPERATORS:
        raise RegexSyntaxError(
            f"Ekspresi tidak boleh diakhiri oleh operator '{cleaned[-1]}'."
        )

    for idx in range(1, len(cleaned)):
        prev = cleaned[idx - 1]
        curr = cleaned[idx]
        if prev == "(" and curr in ALL_OPERATORS:
            raise RegexSyntaxError(
                f"Operator '{curr}' pada posisi {idx + 1} tidak memiliki operand kiri setelah '('."
            )
        if prev in BINARY_OPERATORS and curr == ")":
            raise RegexSyntaxError(
                f"Operator '{prev}' pada posisi {idx} tidak memiliki operand kanan sebelum ')'."
            )
        if prev in BINARY_OPERATORS and curr in BINARY_OPERATORS:
            raise RegexSyntaxError(
                f"Operator '{prev}{curr}' berturut-turut pada posisi {idx} tidak valid."
            )
        if prev in BINARY_OPERATORS and curr == "*":
            raise RegexSyntaxError(
                f"Operator '*' pada posisi {idx + 1} tidak memiliki operand setelah '{prev}'."
            )
        if prev == "*" and curr == "*":
            raise RegexSyntaxError(
                f"Operator '*' ganda pada posisi {idx + 1} tidak valid; gunakan tanda kurung seperti (a*)*."
            )

    return cleaned


def insert_concat_and_augment(clean_regex: str) -> str:
    """Menyisipkan operator konkatenasi eksplisit '.' lalu mengaugmentasi dengan '#'."""
    explicit_tokens: list[str] = []
    non_left_concat = {"(", "|", "."}
    non_right_concat = {")", "|", ".", "*"}

    for idx, ch in enumerate(clean_regex):
        explicit_tokens.append(ch)
        if idx + 1 < len(clean_regex):
            nxt = clean_regex[idx + 1]
            if ch not in non_left_concat and nxt not in non_right_concat:
                explicit_tokens.append(".")

    explicit_expr = "".join(explicit_tokens)
    return f"({explicit_expr}).{END_MARKER}"


def infix_to_postfix(augmented_infix: str) -> str:
    """Mengonversi ekspresi regular infix (dengan '.') menjadi bentuk postfix."""
    precedence = {"*": 3, ".": 2, "|": 1}
    output: list[str] = []
    op_stack: list[str] = []

    for token in augmented_infix:
        if token not in ("(", ")", "*", ".", "|"):
            output.append(token)
        elif token == "(":
            op_stack.append(token)
        elif token == ")":
            while op_stack and op_stack[-1] != "(":
                output.append(op_stack.pop())
            if not op_stack:
                raise RegexSyntaxError("Tanda kurung '(' dan ')' tidak seimbang.")
            op_stack.pop()
        else:
            while (
                op_stack
                and op_stack[-1] != "("
                and precedence.get(op_stack[-1], 0) >= precedence.get(token, 0)
            ):
                output.append(op_stack.pop())
            op_stack.append(token)

    while op_stack:
        if op_stack[-1] == "(":
            raise RegexSyntaxError("Ada tanda kurung '(' yang belum ditutup.")
        output.append(op_stack.pop())

    return "".join(output)


def build_syntax_tree(postfix: str) -> tuple[SyntaxNode, dict[int, str], int]:
    """Membangun Syntax Tree dari ekspresi postfix dan memberi nomor posisi pada daun."""
    stack: list[SyntaxNode] = []
    pos_map: dict[int, str] = {}
    pos_index = 1

    for ch in postfix:
        if ch == "*":
            if not stack:
                raise RegexSyntaxError("Operator '*' tidak memiliki operand.")
            stack.append(SyntaxNode(val="*", kind="STAR", left=stack.pop()))
        elif ch in (".", "|"):
            if len(stack) < 2:
                raise RegexSyntaxError(f"Operator '{ch}' kekurangan operand.")
            right = stack.pop()
            left = stack.pop()
            kind = "CAT" if ch == "." else "OR"
            stack.append(SyntaxNode(val=ch, kind=kind, left=left, right=right))
        elif ch == EPSILON_SYMBOL:
            stack.append(SyntaxNode(val=EPSILON_SYMBOL, kind="EPS"))
        else:
            stack.append(SyntaxNode(val=ch, kind="LEAF", pos=pos_index))
            pos_map[pos_index] = ch
            pos_index += 1

    if len(stack) != 1:
        raise RegexSyntaxError("Struktur ekspresi regular tidak valid.")

    return stack[0], pos_map, pos_index - 1


# ==============================================================================
# BAGIAN 2: FOLLOWPOS & PEMBENTUK DFA
# ==============================================================================


@dataclass
class DFAModel:
    """Representasi lengkap DFA hasil konstruksi Direct Method."""

    states: list[frozenset[int]]
    state_names: dict[frozenset[int], str]
    transitions: dict[frozenset[int], dict[str, frozenset[int]]]
    start_state: frozenset[int]
    accepting_states: set[frozenset[int]]
    alphabet: list[str]
    end_pos: int
    include_dead_state: bool = False


def format_pos_set(pos_set: set[int] | frozenset[int], empty_symbol: str = "∅") -> str:
    """Memformat himpunan posisi menjadi string yang rapi dan terurut."""
    if not pos_set:
        return empty_symbol
    return "{" + ",".join(str(p) for p in sorted(pos_set)) + "}"


def compute_tree_functions(root: SyntaxNode, total_positions: int) -> dict[int, set[int]]:
    """Menghitung nullable, firstpos, lastpos, serta tabel followpos secara rekursif."""
    followpos: dict[int, set[int]] = {i: set() for i in range(1, total_positions + 1)}

    def dfs(node: SyntaxNode) -> None:
        if node.kind == "EPS":
            node.nullable = True
            node.firstpos = set()
            node.lastpos = set()
            return

        if node.kind == "LEAF":
            node.nullable = False
            assert node.pos is not None
            node.firstpos = {node.pos}
            node.lastpos = {node.pos}
            return

        if node.left is not None:
            dfs(node.left)
        if node.right is not None:
            dfs(node.right)

        if node.kind == "OR":
            assert node.left is not None and node.right is not None
            node.nullable = node.left.nullable or node.right.nullable
            node.firstpos = node.left.firstpos | node.right.firstpos
            node.lastpos = node.left.lastpos | node.right.lastpos

        elif node.kind == "CAT":
            assert node.left is not None and node.right is not None
            node.nullable = node.left.nullable and node.right.nullable
            node.firstpos = set(node.left.firstpos)
            if node.left.nullable:
                node.firstpos |= node.right.firstpos

            node.lastpos = set(node.right.lastpos)
            if node.right.nullable:
                node.lastpos |= node.left.lastpos

            for p in node.left.lastpos:
                followpos[p] |= node.right.firstpos

        elif node.kind == "STAR":
            assert node.left is not None
            node.nullable = True
            node.firstpos = set(node.left.firstpos)
            node.lastpos = set(node.left.lastpos)
            for p in node.left.lastpos:
                followpos[p] |= node.left.firstpos

    dfs(root)
    return followpos


def build_dfa(
    root: SyntaxNode,
    followpos: dict[int, set[int]],
    pos_map: dict[int, str],
    include_dead_state: bool = False,
) -> DFAModel:
    """Membentuk DFA dari firstpos akar dan tabel followpos."""
    alphabet = sorted({sym for sym in pos_map.values() if sym != END_MARKER})
    end_positions = [pos for pos, sym in pos_map.items() if sym == END_MARKER]
    if not end_positions:
        raise RegexSyntaxError("Penanda akhir '#' tidak ditemukan pada syntax tree.")
    end_pos = end_positions[0]

    start_state = frozenset(root.firstpos)
    states: list[frozenset[int]] = [start_state]
    queue: deque[frozenset[int]] = deque([start_state])
    transitions: dict[frozenset[int], dict[str, frozenset[int]]] = {}
    accepting_states: set[frozenset[int]] = set()

    while queue:
        current = queue.popleft()
        transitions[current] = {}
        if end_pos in current:
            accepting_states.add(current)

        for sym in alphabet:
            next_positions: set[int] = set()
            for p in current:
                if pos_map[p] == sym:
                    next_positions |= followpos[p]
            nxt = frozenset(next_positions)

            if nxt or include_dead_state:
                if nxt not in states:
                    states.append(nxt)
                    queue.append(nxt)
                transitions[current][sym] = nxt

    state_names: dict[frozenset[int], str] = {}
    normal_idx = 0
    for s in states:
        if not s:
            state_names[s] = "∅"
        else:
            state_names[s] = f"S{normal_idx}"
            normal_idx += 1

    return DFAModel(
        states=states,
        state_names=state_names,
        transitions=transitions,
        start_state=start_state,
        accepting_states=accepting_states,
        alphabet=alphabet,
        end_pos=end_pos,
        include_dead_state=include_dead_state,
    )


@dataclass(frozen=True)
class TraceStep:
    """Satu langkah dalam lintasan simulasi DFA."""

    step_index: int
    from_state: frozenset[int]
    from_name: str
    symbol: str
    to_state: frozenset[int] | None
    to_name: str
    is_dead: bool = False


@dataclass
class SimulationResult:
    """Hasil lengkap simulasi pengujian string pada DFA."""

    input_string: str
    accepted: bool
    status_label: str  # "ACCEPT" | "REJECT"
    reason: str
    start_state: frozenset[int]
    final_state: frozenset[int] | None
    steps: list[TraceStep] = field(default_factory=list)
    invalid_symbol: str | None = None

    def display_input(self) -> str:
        return EPSILON_SYMBOL if self.input_string == "" else self.input_string

    def trace_summary(self, max_step: int | None = None) -> str:
        if not self.steps:
            return ""
        limit = len(self.steps) if max_step is None else max(0, min(max_step, len(self.steps)))
        parts: list[str] = [self.steps[0].from_name]
        for i in range(limit):
            st = self.steps[i]
            parts.append(f"—{st.symbol}→{st.to_name}")
        return "".join(parts)


def simulate_dfa(dfa: DFAModel, test_string: str) -> SimulationResult:
    """Menguji apakah string input diterima oleh DFA serta mengembalikan hasil simulasi."""
    current = dfa.start_state
    steps: list[TraceStep] = []

    for idx, ch in enumerate(test_string):
        if ch not in dfa.alphabet:
            alpha_str = ", ".join(dfa.alphabet) if dfa.alphabet else "kosong"
            return SimulationResult(
                input_string=test_string,
                accepted=False,
                status_label="REJECT",
                reason=f"Simbol '{ch}' tidak termasuk alfabet {{{alpha_str}}}.",
                start_state=dfa.start_state,
                final_state=None,
                steps=steps,
                invalid_symbol=ch,
            )

        nxt = dfa.transitions.get(current, {}).get(ch)
        if nxt is None:
            steps.append(
                TraceStep(
                    step_index=idx,
                    from_state=current,
                    from_name=dfa.state_names[current],
                    symbol=ch,
                    to_state=None,
                    to_name="∅",
                    is_dead=True,
                )
            )
            return SimulationResult(
                input_string=test_string,
                accepted=False,
                status_label="REJECT",
                reason=f"Tidak ada transisi dari {dfa.state_names[current]} pada simbol '{ch}' (menuju dead state ∅).",
                start_state=dfa.start_state,
                final_state=None,
                steps=steps,
            )

        steps.append(
            TraceStep(
                step_index=idx,
                from_state=current,
                from_name=dfa.state_names[current],
                symbol=ch,
                to_state=nxt,
                to_name=dfa.state_names[nxt],
                is_dead=(len(nxt) == 0),
            )
        )
        current = nxt

    if current in dfa.accepting_states:
        return SimulationResult(
            input_string=test_string,
            accepted=True,
            status_label="ACCEPT",
            reason=f"Berakhir di {dfa.state_names[current]} (accepting state).",
            start_state=dfa.start_state,
            final_state=current,
            steps=steps,
        )
    return SimulationResult(
        input_string=test_string,
        accepted=False,
        status_label="REJECT",
        reason=f"Berakhir di {dfa.state_names[current]}, bukan accepting state.",
        start_state=dfa.start_state,
        final_state=current,
        steps=steps,
    )



def generate_sample_test_strings(
    dfa: DFAModel,
    max_accept: int = 3,
    max_reject: int = 3,
) -> list[tuple[str, bool]]:
    """Menghasilkan contoh string Accept & Reject secara otomatis menggunakan BFS."""
    accepted_samples: list[str] = []
    rejected_samples: list[str] = []
    seen_strings: set[str] = set()
    visited_states_depth: dict[frozenset[int], int] = {}

    queue: deque[tuple[frozenset[int], str]] = deque([(dfa.start_state, "")])
    explorations = 0

    while queue and explorations < 160 and (
        len(accepted_samples) < max_accept or len(rejected_samples) < max_reject
    ):
        state, text = queue.popleft()
        explorations += 1

        if text not in seen_strings:
            seen_strings.add(text)
            is_acc = state in dfa.accepting_states
            if is_acc and len(accepted_samples) < max_accept:
                accepted_samples.append(text)
            elif not is_acc and len(rejected_samples) < max_reject:
                rejected_samples.append(text)

        if len(text) >= 6:
            continue

        # Batasi kunjungan berulang pada state yang sama agar variasi panjang tetap kaya
        prev_count = visited_states_depth.get(state, 0)
        if prev_count >= 5:
            continue
        visited_states_depth[state] = prev_count + 1

        for sym in dfa.alphabet:
            nxt = dfa.transitions.get(state, {}).get(sym)
            cand = text + sym
            if nxt is None:
                if cand not in seen_strings and len(rejected_samples) < max_reject:
                    seen_strings.add(cand)
                    rejected_samples.append(cand)
            else:
                queue.append((nxt, cand))

    combined: list[tuple[str, bool]] = [(s, True) for s in accepted_samples]
    combined.extend((s, False) for s in rejected_samples)
    return combined


# ==============================================================================
# BAGIAN 3: TATA LETAK & VISUALISASI CANVAS
# ==============================================================================


class ScrollableCanvas(ttk.Frame):
    """Canvas dengan scrollbar vertikal/horizontal, mouse wheel, pan drag, dan zoom."""

    def __init__(self, parent: tk.Misc, bg: str = THEME["bg_subtle"], on_zoom=None) -> None:
        super().__init__(parent)
        self.on_zoom = on_zoom
        self._pan_active = False

        self.rowconfigure(0, weight=1)
        self.columnconfigure(0, weight=1)

        self.canvas = tk.Canvas(self, bg=bg, highlightthickness=0, bd=0)
        self.vbar = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.hbar = ttk.Scrollbar(self, orient="horizontal", command=self.canvas.xview)
        self.canvas.configure(yscrollcommand=self.vbar.set, xscrollcommand=self.hbar.set)

        self.canvas.grid(row=0, column=0, sticky="nsew")
        self.vbar.grid(row=0, column=1, sticky="ns")
        self.hbar.grid(row=1, column=0, sticky="ew")

        self.canvas.bind("<Enter>", self._bind_wheel)
        self.canvas.bind("<Leave>", self._unbind_wheel)
        self.canvas.bind("<Unmap>", self._unbind_wheel)
        self.canvas.bind("<Destroy>", self._unbind_wheel)

        # Pan menggunakan tombol tengah atau tombol kiri pada area kosong canvas
        self.canvas.bind("<ButtonPress-2>", self._start_pan)
        self.canvas.bind("<B2-Motion>", self._move_pan)

    def _start_pan(self, event: tk.Event) -> None:
        self.canvas.scan_mark(event.x, event.y)
        self._pan_active = True

    def _move_pan(self, event: tk.Event) -> None:
        if self._pan_active:
            self.canvas.scan_dragto(event.x, event.y, gain=1)

    def _bind_wheel(self, _event: tk.Event | None = None) -> None:
        self.canvas.bind_all("<MouseWheel>", self._on_mousewheel)
        self.canvas.bind_all("<Shift-MouseWheel>", self._on_shift_wheel)
        self.canvas.bind_all("<Control-MouseWheel>", self._on_ctrl_wheel)
        self.canvas.bind_all("<Button-4>", self._on_linux_wheel_up)
        self.canvas.bind_all("<Button-5>", self._on_linux_wheel_down)

    def _unbind_wheel(self, _event: tk.Event | None = None) -> None:
        self.canvas.unbind_all("<MouseWheel>")
        self.canvas.unbind_all("<Shift-MouseWheel>")
        self.canvas.unbind_all("<Control-MouseWheel>")
        self.canvas.unbind_all("<Button-4>")
        self.canvas.unbind_all("<Button-5>")

    @staticmethod
    def _wheel_units(delta: int) -> int:
        if delta == 0:
            return 0
        if abs(delta) < 120:
            return -1 if delta > 0 else 1
        return int(-delta / 120)

    def _on_mousewheel(self, event: tk.Event) -> None:
        if self.winfo_ismapped():
            self.canvas.yview_scroll(self._wheel_units(event.delta), "units")

    def _on_shift_wheel(self, event: tk.Event) -> None:
        if self.winfo_ismapped():
            self.canvas.xview_scroll(self._wheel_units(event.delta), "units")

    def _on_ctrl_wheel(self, event: tk.Event) -> None:
        if self.winfo_ismapped() and callable(self.on_zoom):
            self.on_zoom(1 if event.delta > 0 else -1)

    def _on_linux_wheel_up(self, _event: tk.Event) -> None:
        if self.winfo_ismapped():
            self.canvas.yview_scroll(-1, "units")

    def _on_linux_wheel_down(self, _event: tk.Event) -> None:
        if self.winfo_ismapped():
            self.canvas.yview_scroll(1, "units")


def _node_header_and_body(node: SyntaxNode) -> tuple[str, str, str, str]:
    """Menyiapkan teks tampilan untuk satu simpul Syntax Tree."""
    if node.kind == "LEAF":
        symbol_label = f"'{node.val}'" if node.val != END_MARKER else "#"
        badge = f"pos {node.pos}"
    elif node.kind == "EPS":
        symbol_label = EPSILON_SYMBOL
        badge = "null: T"
    else:
        op_name = "·" if node.val == "." else node.val
        symbol_label = op_name
        badge = f"null: {'T' if node.nullable else 'F'}"

    fp_text = f"fp: {format_pos_set(node.firstpos)}"
    lp_text = f"lp: {format_pos_set(node.lastpos)}"
    return symbol_label, badge, fp_text, lp_text


def layout_syntax_tree(
    root: SyntaxNode,
    header_font: tkfont.Font,
    badge_font: tkfont.Font,
    meta_font: tkfont.Font,
    zoom: float = 1.0,
) -> tuple[float, float]:
    """Menghitung ukuran kotak dinamis serta koordinat bertingkat bebas tumpang-tindih."""
    h_gap = 26.0 * zoom
    y_gap = 108.0 * zoom
    pad_x = 16.0 * zoom
    min_w = 134.0 * zoom
    box_h = 68.0 * zoom

    def measure_subtree(node: SyntaxNode) -> None:
        sym, badge, fp_txt, lp_txt = _node_header_and_body(node)
        top_w = header_font.measure(sym) + badge_font.measure(badge) + 28.0 * zoom
        if node.kind == "LEAF":
            extra_null = badge_font.measure("N: F") + 10.0 * zoom
            top_w += extra_null
        body_w = max(meta_font.measure(fp_txt), meta_font.measure(lp_txt)) + pad_x * 2
        node.box_w = max(min_w, top_w + pad_x, body_w)
        node.box_h = box_h

        if node.kind in ("LEAF", "EPS"):
            node.subtree_w = node.box_w
            return

        if node.left is not None:
            measure_subtree(node.left)
        if node.right is not None:
            measure_subtree(node.right)

        if node.left is not None and node.right is not None:
            children_w = node.left.subtree_w + h_gap + node.right.subtree_w
            node.subtree_w = max(node.box_w, children_w)
        elif node.left is not None:
            node.subtree_w = max(node.box_w, node.left.subtree_w)
        elif node.right is not None:
            node.subtree_w = max(node.box_w, node.right.subtree_w)
        else:
            node.subtree_w = node.box_w

    max_y = 0.0

    def assign_coords(node: SyntaxNode, left_bound: float, depth: int) -> None:
        nonlocal max_y
        node.y = 64.0 * zoom + depth * y_gap
        max_y = max(max_y, node.y + node.box_h / 2.0)

        if node.kind in ("LEAF", "EPS") or (node.left is None and node.right is None):
            node.x = left_bound + node.subtree_w / 2.0
            return

        if node.left is not None and node.right is not None:
            children_w = node.left.subtree_w + h_gap + node.right.subtree_w
            start_x = left_bound + max(0.0, (node.subtree_w - children_w) / 2.0)
            assign_coords(node.left, start_x, depth + 1)
            assign_coords(node.right, start_x + node.left.subtree_w + h_gap, depth + 1)
            node.x = (node.left.x + node.right.x) / 2.0
        elif node.left is not None:
            start_x = left_bound + max(0.0, (node.subtree_w - node.left.subtree_w) / 2.0)
            assign_coords(node.left, start_x, depth + 1)
            node.x = node.left.x
        elif node.right is not None:
            start_x = left_bound + max(0.0, (node.subtree_w - node.right.subtree_w) / 2.0)
            assign_coords(node.right, start_x, depth + 1)
            node.x = node.right.x

    measure_subtree(root)
    assign_coords(root, 60.0 * zoom, 0)
    total_w = root.subtree_w + 120.0 * zoom
    total_h = max_y + 70.0 * zoom
    return total_w, total_h


class SyntaxTreeRenderer:
    """Merender Syntax Tree beserta atribut nullable, firstpos, lastpos, dan pos."""

    def render(self, canvas: tk.Canvas, root: SyntaxNode, zoom: float = 1.0) -> None:
        canvas.delete("all")

        sym_size = max(8, round(11 * zoom))
        badge_size = max(7, round(8 * zoom))
        meta_size = max(7, round(8.5 * zoom))

        header_font = tkfont.Font(family="Consolas", size=sym_size, weight="bold")
        badge_font = tkfont.Font(family="Segoe UI", size=badge_size, weight="bold")
        meta_font = tkfont.Font(family="Consolas", size=meta_size)

        total_w, total_h = layout_syntax_tree(root, header_font, badge_font, meta_font, zoom=zoom)

        # Pastikan tree terpusat apabila lebih sempit daripada area viewport
        view_w = canvas.winfo_width()
        if view_w <= 1:
            view_w = canvas.winfo_reqwidth()
        offset_x = max(0.0, (view_w - total_w) / 2.0)

        def draw_edges(node: SyntaxNode) -> None:
            for child in (node.left, node.right):
                if child is None:
                    continue
                x1, y1 = node.x + offset_x, node.y + node.box_h / 2.0
                x2, y2 = child.x + offset_x, child.y - child.box_h / 2.0
                mid_y = (y1 + y2) / 2.0
                canvas.create_line(
                    x1, y1,
                    x1, mid_y,
                    x2, mid_y,
                    x2, y2,
                    fill=THEME["tree_edge"],
                    width=max(1.2, 1.8 * zoom),
                )
                # Titik simpul kecil di pangkal cabang
                r_dot = 2.6 * zoom
                canvas.create_oval(
                    x2 - r_dot, y2 - r_dot, x2 + r_dot, y2 + r_dot,
                    fill=THEME["tree_edge"], outline="",
                )
                draw_edges(child)

        def draw_nodes(node: SyntaxNode) -> None:
            cx = node.x + offset_x
            cy = node.y
            hw = node.box_w / 2.0
            hh = node.box_h / 2.0
            x0, y0, x1, y1 = cx - hw, cy - hh, cx + hw, cy + hh
            head_h = 24.0 * zoom

            if node.kind == "LEAF" and node.val == END_MARKER:
                hdr_bg = THEME["amber_soft"]
                border = THEME["amber"]
                badge_bg = "#fef3c7"
                badge_fg = THEME["amber"]
            elif node.kind == "LEAF":
                hdr_bg = THEME["accent_soft"]
                border = THEME["accent"]
                badge_bg = "#dbeafe"
                badge_fg = THEME["accent_hover"]
            elif node.kind == "EPS":
                hdr_bg = THEME["success_soft"]
                border = THEME["success"]
                badge_bg = "#d1fae5"
                badge_fg = THEME["success"]
            else:
                hdr_bg = THEME["bg_header_strip"]
                border = THEME["text_secondary"]
                badge_bg = "#d1fae5" if node.nullable else "#e2e8f0"
                badge_fg = THEME["success"] if node.nullable else THEME["text_secondary"]

            # Bayangan halus di belakang kartu
            sh = 2.5 * zoom
            canvas.create_rectangle(
                x0 + sh, y0 + sh, x1 + sh, y1 + sh,
                fill=THEME["shadow"], outline="",
            )

            # Badan utama kartu
            canvas.create_rectangle(
                x0, y0, x1, y1,
                fill=THEME["bg_card"], outline=border, width=max(1.2, 1.7 * zoom),
            )
            # Header strip berwarna
            canvas.create_rectangle(
                x0, y0, x1, y0 + head_h,
                fill=hdr_bg, outline=border, width=max(1.2, 1.7 * zoom),
            )

            sym, badge, fp_txt, lp_txt = _node_header_and_body(node)
            canvas.create_text(
                x0 + 10.0 * zoom,
                y0 + head_h / 2.0,
                text=sym,
                anchor="w",
                fill=THEME["text_primary"],
                font=header_font,
            )

            # Badge kanan pada header (pos untuk leaf, nullable untuk operator/epsilon)
            b_pad_x = 6.0 * zoom
            b_w = badge_font.measure(badge) + b_pad_x * 2
            b_h = 16.0 * zoom
            bx1 = x1 - 7.0 * zoom
            bx0 = bx1 - b_w
            by0 = y0 + (head_h - b_h) / 2.0
            by1 = by0 + b_h

            canvas.create_rectangle(bx0, by0, bx1, by1, fill=badge_bg, outline="")
            canvas.create_text(
                (bx0 + bx1) / 2.0,
                (by0 + by1) / 2.0,
                text=badge,
                fill=badge_fg,
                font=badge_font,
            )

            # Untuk daun biasa, tampilkan indikator nullable ringkas 'N: F'
            if node.kind == "LEAF":
                null_txt = "N: F"
                nw = badge_font.measure(null_txt) + 8.0 * zoom
                nx1 = bx0 - 5.0 * zoom
                nx0 = nx1 - nw
                canvas.create_rectangle(nx0, by0, nx1, by1, fill="#e2e8f0", outline="")
                canvas.create_text(
                    (nx0 + nx1) / 2.0,
                    (by0 + by1) / 2.0,
                    text=null_txt,
                    fill=THEME["text_secondary"],
                    font=badge_font,
                )

            # Baris firstpos & lastpos di bagian isi kartu
            body_top = y0 + head_h
            body_h = y1 - body_top
            canvas.create_text(
                cx,
                body_top + body_h * 0.31,
                text=fp_txt,
                fill=THEME["text_primary"],
                font=meta_font,
            )
            canvas.create_text(
                cx,
                body_top + body_h * 0.72,
                text=lp_txt,
                fill=THEME["text_secondary"],
                font=meta_font,
            )

            if node.left is not None:
                draw_nodes(node.left)
            if node.right is not None:
                draw_nodes(node.right)

        draw_edges(root)
        draw_nodes(root)

        bbox = canvas.bbox("all")
        if bbox:
            pad = 48
            canvas.configure(
                scrollregion=(
                    min(0, bbox[0] - pad),
                    min(0, bbox[1] - pad),
                    max(total_w + offset_x, bbox[2] + pad),
                    max(total_h, bbox[3] + pad),
                )
            )


def compute_default_dfa_positions(dfa: DFAModel) -> dict[frozenset[int], tuple[float, float]]:
    """Menghitung koordinat awal state DFA pada layout melingkar/elips yang lapang."""
    n = len(dfa.states)
    positions: dict[frozenset[int], tuple[float, float]] = {}
    if n == 0:
        return positions

    if n == 1:
        positions[dfa.states[0]] = (360.0, 260.0)
        return positions

    if n == 2:
        positions[dfa.states[0]] = (260.0, 260.0)
        positions[dfa.states[1]] = (540.0, 260.0)
        return positions

    min_chord = 195.0
    radius = max(165.0, min_chord / (2.0 * math.sin(math.pi / n)))
    rx = radius * 1.18
    ry = radius * 0.94
    cx = rx + 170.0
    cy = ry + 130.0

    # Tempatkan start state (S0) di sisi kiri (pi rad), lalu searah jarum jam
    for idx, state in enumerate(dfa.states):
        angle = math.pi + (2.0 * math.pi * idx / n)
        positions[state] = (cx + rx * math.cos(angle), cy + ry * math.sin(angle))

    return positions


def _sample_quadratic_bezier(
    p0: tuple[float, float],
    pc: tuple[float, float],
    p1: tuple[float, float],
    steps: int = 24,
) -> list[float]:
    coords: list[float] = []
    for i in range(steps + 1):
        t = i / steps
        mt = 1.0 - t
        x = mt * mt * p0[0] + 2.0 * mt * t * pc[0] + t * t * p1[0]
        y = mt * mt * p0[1] + 2.0 * mt * t * pc[1] + t * t * p1[1]
        coords.extend((x, y))
    return coords


def _sample_cubic_bezier(
    p0: tuple[float, float],
    c1: tuple[float, float],
    c2: tuple[float, float],
    p1: tuple[float, float],
    steps: int = 26,
) -> list[float]:
    coords: list[float] = []
    for i in range(steps + 1):
        t = i / steps
        mt = 1.0 - t
        x = (
            mt**3 * p0[0]
            + 3.0 * mt**2 * t * c1[0]
            + 3.0 * mt * t**2 * c2[0]
            + t**3 * p1[0]
        )
        y = (
            mt**3 * p0[1]
            + 3.0 * mt**2 * t * c1[1]
            + 3.0 * mt * t**2 * c2[1]
            + t**3 * p1[1]
        )
        coords.extend((x, y))
    return coords


@dataclass
class SimulationHighlight:
    """Data sorotan visual lintasan simulasi pada Diagram DFA."""

    active_state: frozenset[int] | None = None
    visited_states: set[frozenset[int]] = field(default_factory=set)
    traversed_edges: set[tuple[frozenset[int], frozenset[int]]] = field(default_factory=set)
    active_edge: tuple[frozenset[int], frozenset[int]] | None = None
    verdict: str = "STEP"  # "ACCEPT" | "REJECT" | "STEP"


class DFADiagramRenderer:
    """Merender Diagram DFA lengkap dengan panah tepi, self-loop keluar, drag state, dan sorotan simulasi."""

    def __init__(self, on_positions_changed=None) -> None:
        self.on_positions_changed = on_positions_changed
        self._drag_state: frozenset[int] | None = None
        self._drag_offset: tuple[float, float] = (0.0, 0.0)
        self._tag_to_state: dict[str, frozenset[int]] = {}
        self._active_canvas: tk.Canvas | None = None
        self._active_dfa: DFAModel | None = None
        self._active_positions: dict[frozenset[int], tuple[float, float]] = {}
        self._active_zoom: float = 1.0
        self._active_highlight: SimulationHighlight | None = None
        self._display_offset: tuple[float, float] = (0.0, 0.0)
        self._user_dragged: bool = False
        self._panning = False

    def reset_user_drag(self) -> None:
        self._user_dragged = False

    def attach(self, canvas: tk.Canvas) -> None:
        canvas.bind("<ButtonPress-1>", self._on_press)
        canvas.bind("<B1-Motion>", self._on_drag)
        canvas.bind("<ButtonRelease-1>", self._on_release)

    def _on_press(self, event: tk.Event) -> None:
        canvas = self._active_canvas
        if canvas is None:
            return
        cx = canvas.canvasx(event.x)
        cy = canvas.canvasy(event.y)
        ox, oy = self._display_offset
        items = canvas.find_overlapping(cx - 2, cy - 2, cx + 2, cy + 2)
        for item in reversed(items):
            for tag in canvas.gettags(item):
                if tag in self._tag_to_state:
                    state = self._tag_to_state[tag]
                    sx, sy = self._active_positions[state]
                    z = self._active_zoom
                    self._drag_state = state
                    self._drag_offset = (sx * z + ox - cx, sy * z + oy - cy)
                    self._panning = False
                    return

        # Klik di ruang kosong canvas -> pan canvas
        self._drag_state = None
        self._panning = True
        canvas.scan_mark(event.x, event.y)

    def _on_drag(self, event: tk.Event) -> None:
        canvas = self._active_canvas
        if canvas is None or self._active_dfa is None:
            return
        if self._drag_state is not None:
            cx = canvas.canvasx(event.x)
            cy = canvas.canvasy(event.y)
            z = self._active_zoom
            ox, oy = self._display_offset
            new_x = (cx + self._drag_offset[0] - ox) / z
            new_y = (cy + self._drag_offset[1] - oy) / z
            self._user_dragged = True
            self._active_positions[self._drag_state] = (new_x, new_y)
            self.render(
                canvas,
                self._active_dfa,
                self._active_positions,
                zoom=z,
                sim_highlight=self._active_highlight,
                preserve_scroll=True,
            )
            if callable(self.on_positions_changed):
                self.on_positions_changed()
        elif self._panning:
            canvas.scan_dragto(event.x, event.y, gain=1)

    def _on_release(self, _event: tk.Event) -> None:
        self._drag_state = None
        self._panning = False

    def _edge_visual_style(
        self,
        pair: tuple[frozenset[int], frozenset[int]],
        zoom: float,
    ) -> tuple[str, float, bool]:
        """Menentukan warna, ketebalan, dan status sorotan sebuah transisi."""
        hi = self._active_highlight
        base_width = max(1.3, 1.8 * zoom)
        if hi is None:
            return THEME["edge"], base_width, False
        if hi.active_edge == pair:
            color = (
                THEME["success_badge"]
                if hi.verdict == "ACCEPT"
                else THEME["danger_badge"]
                if hi.verdict == "REJECT"
                else THEME["accent"]
            )
            return color, max(2.2, 3.0 * zoom), True
        if pair in hi.traversed_edges:
            color = (
                THEME["success"]
                if hi.verdict == "ACCEPT"
                else THEME["danger"]
                if hi.verdict == "REJECT"
                else THEME["accent"]
            )
            return color, max(1.8, 2.4 * zoom), True
        return THEME["edge"], base_width, False

    def render(
        self,
        canvas: tk.Canvas,
        dfa: DFAModel,
        positions: dict[frozenset[int], tuple[float, float]],
        zoom: float = 1.0,
        sim_highlight: SimulationHighlight | None = None,
        preserve_scroll: bool = False,
    ) -> None:
        self._active_canvas = canvas
        self._active_dfa = dfa
        self._active_positions = positions
        self._active_zoom = zoom
        self._active_highlight = sim_highlight
        self._tag_to_state.clear()

        if preserve_scroll:
            x_view = canvas.xview()
            y_view = canvas.yview()

        canvas.delete("all")
        if not dfa.states:
            return

        r = 36.0 * zoom
        name_font = tkfont.Font(family="Segoe UI", size=max(8, round(10.5 * zoom)), weight="bold")
        pos_font = tkfont.Font(family="Consolas", size=max(6, round(7.5 * zoom)))
        edge_font = tkfont.Font(family="Consolas", size=max(7, round(9 * zoom)), weight="bold")
        start_font = tkfont.Font(family="Segoe UI", size=max(7, round(9 * zoom)), weight="bold")

        raw_scaled: dict[frozenset[int], tuple[float, float]] = {
            s: (positions[s][0] * zoom, positions[s][1] * zoom) for s in dfa.states
        }

        if not self._user_dragged:
            view_w = canvas.winfo_width()
            view_h = canvas.winfo_height()
            if view_w > 1 and view_h > 1:
                min_x = min(pt[0] for pt in raw_scaled.values()) - r - 110.0 * zoom
                max_x = max(pt[0] for pt in raw_scaled.values()) + r + 90.0 * zoom
                min_y = min(pt[1] for pt in raw_scaled.values()) - r - 90.0 * zoom
                max_y = max(pt[1] for pt in raw_scaled.values()) + r + 90.0 * zoom
                content_w = max_x - min_x
                content_h = max_y - min_y
                ox = (view_w - content_w) / 2.0 - min_x if content_w < view_w else 0.0
                oy = (view_h - content_h) / 2.0 - min_y if content_h < view_h else 0.0
                self._display_offset = (ox, oy)
            else:
                self._display_offset = (0.0, 0.0)

        ox, oy = self._display_offset
        scaled: dict[frozenset[int], tuple[float, float]] = {
            s: (pt[0] + ox, pt[1] + oy) for s, pt in raw_scaled.items()
        }

        # Pusat massa graf untuk menentukan arah self-loop & panah start keluar
        cx_all = sum(pt[0] for pt in scaled.values()) / len(scaled)
        cy_all = sum(pt[1] for pt in scaled.values()) / len(scaled)

        # Arah panah start
        sx, sy = scaled[dfa.start_state]
        if len(dfa.states) == 1:
            start_ux, start_uy = -1.0, 0.0
        else:
            vx, vy = sx - cx_all, sy - cy_all
            vlen = math.hypot(vx, vy)
            if vlen < 1e-4 or sx <= cx_all + 20.0 * zoom:
                # Default masuk dari kiri bila start state berada di sisi kiri
                start_ux, start_uy = -1.0, 0.0
            else:
                start_ux, start_uy = vx / vlen, vy / vlen
        start_angle = math.atan2(start_uy, start_ux)

        # Kelompokkan transisi dengan pasangan (asal, tujuan) yang sama
        grouped: dict[tuple[frozenset[int], frozenset[int]], list[str]] = {}
        for cur, mapping in dfa.transitions.items():
            for sym, nxt in mapping.items():
                grouped.setdefault((cur, nxt), []).append(sym)

        labels_to_draw: list[tuple[float, float, str, bool, str]] = []
        arrow_shape = (max(7, round(10 * zoom)), max(9, round(12 * zoom)), max(4, round(5 * zoom)))

        for (cur, nxt), syms in grouped.items():
            label = ", ".join(syms)
            x1, y1 = scaled[cur]
            x2, y2 = scaled[nxt]
            edge_color, edge_width, edge_hi = self._edge_visual_style((cur, nxt), zoom)

            if cur == nxt:
                # Self-loop mengarah keluar dari pusat diagram
                if len(dfa.states) == 1:
                    theta = -math.pi / 2.0
                else:
                    dx_c, dy_c = x1 - cx_all, y1 - cy_all
                    if math.hypot(dx_c, dy_c) < 1e-4:
                        theta = -math.pi / 2.0
                    else:
                        theta = math.atan2(dy_c, dx_c)

                # Hindari tabrakan dengan panah 'start'
                if cur == dfa.start_state:
                    diff = math.atan2(math.sin(theta - start_angle), math.cos(theta - start_angle))
                    if abs(diff) < 0.85:
                        theta = start_angle + (0.95 if diff >= 0 else -0.95)

                a_exit = theta - 0.42
                a_entry = theta + 0.42
                p0 = (x1 + r * math.cos(a_exit), y1 + r * math.sin(a_exit))
                p1 = (x1 + (r + 2.5 * zoom) * math.cos(a_entry), y1 + (r + 2.5 * zoom) * math.sin(a_entry))
                ctrl_dist = r + 76.0 * zoom
                c1 = (x1 + ctrl_dist * math.cos(theta - 0.52), y1 + ctrl_dist * math.sin(theta - 0.52))
                c2 = (x1 + ctrl_dist * math.cos(theta + 0.52), y1 + ctrl_dist * math.sin(theta + 0.52))

                pts = _sample_cubic_bezier(p0, c1, c2, p1)
                canvas.create_line(
                    *pts,
                    fill=edge_color,
                    width=edge_width,
                    arrow=tk.LAST,
                    arrowshape=arrow_shape,
                )

                # Posisi label di puncak lengkungan (t = 0.5)
                mid_x = 0.125 * p0[0] + 0.375 * c1[0] + 0.375 * c2[0] + 0.125 * p1[0]
                mid_y = 0.125 * p0[1] + 0.375 * c1[1] + 0.375 * c2[1] + 0.125 * p1[1]
                labels_to_draw.append(
                    (
                        mid_x + 15.0 * zoom * math.cos(theta),
                        mid_y + 15.0 * zoom * math.sin(theta),
                        label,
                        edge_hi,
                        edge_color,
                    )
                )
                continue

            dx, dy = x2 - x1, y2 - y1
            dist = math.hypot(dx, dy)
            if dist < 1e-4:
                continue
            ux, uy = dx / dist, dy / dist

            has_reverse = (nxt, cur) in grouped
            if has_reverse:
                # Lengkungkan dua arah berlawanan agar tidak saling menimpa
                bend = max(34.0 * zoom, min(78.0 * zoom, dist * 0.22))
                mx, my = (x1 + x2) / 2.0, (y1 + y2) / 2.0
                pc = (mx - uy * bend, my + ux * bend)

                v0x, v0y = pc[0] - x1, pc[1] - y1
                v0d = math.hypot(v0x, v0y) or 1.0
                p0 = (x1 + (v0x / v0d) * r, y1 + (v0y / v0d) * r)

                v1x, v1y = x2 - pc[0], y2 - pc[1]
                v1d = math.hypot(v1x, v1y) or 1.0
                p1 = (x2 - (v1x / v1d) * (r + 2.5 * zoom), y2 - (v1y / v1d) * (r + 2.5 * zoom))

                pts = _sample_quadratic_bezier(p0, pc, p1)
                canvas.create_line(
                    *pts,
                    fill=edge_color,
                    width=edge_width,
                    arrow=tk.LAST,
                    arrowshape=arrow_shape,
                )
                lx = 0.25 * p0[0] + 0.5 * pc[0] + 0.25 * p1[0]
                ly = 0.25 * p0[1] + 0.5 * pc[1] + 0.25 * p1[1]
                labels_to_draw.append((lx, ly, label, edge_hi, edge_color))
            else:
                p0 = (x1 + ux * r, y1 + uy * r)
                p1 = (x2 - ux * (r + 2.5 * zoom), y2 - uy * (r + 2.5 * zoom))
                canvas.create_line(
                    p0[0], p0[1], p1[0], p1[1],
                    fill=edge_color,
                    width=edge_width,
                    arrow=tk.LAST,
                    arrowshape=arrow_shape,
                )
                # Letakkan label di 44% panjang garis agar jarang menumpuk di titik tengah poligon
                t_lbl = 0.44
                lx = p0[0] + (p1[0] - p0[0]) * t_lbl
                ly = p0[1] + (p1[1] - p0[1]) * t_lbl
                labels_to_draw.append((lx, ly, label, edge_hi, edge_color))

        # Panah indikator 'start'
        st_tail = (sx + start_ux * (r + 62.0 * zoom), sy + start_uy * (r + 62.0 * zoom))
        st_head = (sx + start_ux * (r + 3.0 * zoom), sy + start_uy * (r + 3.0 * zoom))
        canvas.create_line(
            st_tail[0], st_tail[1], st_head[0], st_head[1],
            fill=THEME["success"],
            width=max(1.8, 2.4 * zoom),
            arrow=tk.LAST,
            arrowshape=arrow_shape,
        )
        canvas.create_text(
            st_tail[0] + start_ux * 22.0 * zoom,
            st_tail[1] + start_uy * 16.0 * zoom,
            text="start",
            fill=THEME["success"],
            font=start_font,
        )

        # Gambar pill latar belakang untuk label transisi agar tidak terpotong garis
        for lx, ly, label, edge_hi, edge_color in labels_to_draw:
            lw = edge_font.measure(label) + 12.0 * zoom
            lh = 18.0 * zoom
            canvas.create_rectangle(
                lx - lw / 2.0,
                ly - lh / 2.0,
                lx + lw / 2.0,
                ly + lh / 2.0,
                fill=THEME["amber_soft"] if edge_hi else THEME["bg_card"],
                outline=edge_color if edge_hi else THEME["border"],
                width=1.4 if edge_hi else 1.0,
            )
            canvas.create_text(
                lx,
                ly,
                text=label,
                fill=edge_color if edge_hi else THEME["text_primary"],
                font=edge_font,
            )

        # Gambar simpul state DFA
        hi = self._active_highlight
        for idx, state in enumerate(dfa.states):
            x, y = scaled[state]
            is_acc = state in dfa.accepting_states
            is_dead = len(state) == 0
            is_active = hi is not None and hi.active_state == state
            is_visited = hi is not None and state in hi.visited_states

            if is_dead:
                fill = "#f8fafc"
                outline = "#94a3b8"
            elif is_acc:
                fill = THEME["success_soft"]
                outline = THEME["success"]
            else:
                fill = THEME["bg_card"]
                outline = THEME["accent"]

            if is_active:
                if hi.verdict == "ACCEPT":
                    fill = "#d1fae5"
                    outline = THEME["success_badge"]
                elif hi.verdict == "REJECT":
                    fill = "#fee2e2"
                    outline = THEME["danger_badge"]
                else:
                    fill = "#dbeafe"
                    outline = THEME["accent"]
            elif is_visited:
                fill = THEME["amber_soft"]
                outline = THEME["amber"]

            tag = f"dfa_state_{idx}"
            self._tag_to_state[tag] = state

            # Bayangan lembut
            sh = 2.5 * zoom
            canvas.create_oval(
                x - r + sh, y - r + sh, x + r + sh, y + r + sh,
                fill=THEME["shadow"], outline="",
            )

            # Halo fokus untuk state aktif saat simulasi
            if is_active:
                halo = 6.0 * zoom
                canvas.create_oval(
                    x - r - halo,
                    y - r - halo,
                    x + r + halo,
                    y + r + halo,
                    outline=outline,
                    width=max(1.5, 2.2 * zoom),
                    dash=(5, 3),
                )

            canvas.create_oval(
                x - r, y - r, x + r, y + r,
                fill=fill,
                outline=outline,
                width=max(1.6, 2.6 * zoom if is_active else 2.3 * zoom),
                tags=(tag, "state_node"),
            )
            if is_acc:
                inner = 5.5 * zoom
                canvas.create_oval(
                    x - r + inner,
                    y - r + inner,
                    x + r - inner,
                    y + r - inner,
                    outline=outline,
                    width=max(1.2, 1.6 * zoom),
                    tags=(tag, "state_node"),
                )

            name_txt = dfa.state_names[state]
            pos_txt = format_pos_set(state)
            canvas.create_text(
                x,
                y - 7.5 * zoom,
                text=name_txt,
                fill=THEME["text_primary"],
                font=name_font,
                tags=(tag, "state_node"),
            )
            canvas.create_text(
                x,
                y + 10.5 * zoom,
                text=pos_txt,
                fill=THEME["text_secondary"],
                font=pos_font,
                tags=(tag, "state_node"),
            )

        bbox = canvas.bbox("all")
        if bbox:
            pad = 72
            canvas.configure(
                scrollregion=(
                    bbox[0] - pad,
                    bbox[1] - pad,
                    bbox[2] + pad,
                    bbox[3] + pad,
                )
            )
            if preserve_scroll:
                canvas.xview_moveto(x_view[0])
                canvas.yview_moveto(y_view[0])


# ==============================================================================
# BAGIAN 4: ANTARMUKA GUI DESKTOP (TKINTER)
# ==============================================================================


class RegexDFAApp:
    """Aplikasi GUI Tkinter untuk konversi Regular Expression -> DFA (Direct Method)."""

    def __init__(self, root_win: tk.Tk) -> None:
        self.win = root_win
        self.win.title("Konverter RE -> DFA (Direct Method / Followpos)")
        self.win.geometry("1220x750")
        self.win.minsize(880, 580)
        self.win.configure(bg=THEME["bg_app"])

        # State model terkini
        self.current_root: SyntaxNode | None = None
        self.current_followpos: dict[int, set[int]] = {}
        self.current_pos_map: dict[int, str] = {}
        self.current_dfa: DFAModel | None = None
        self.dfa_positions: dict[frozenset[int], tuple[float, float]] = {}

        # State simulasi Accept / Reject
        self.current_sim: SimulationResult | None = None
        self.current_sim_step: int | None = None
        self.current_sim_highlight: SimulationHighlight | None = None

        self.tree_zoom = 1.0
        self.dfa_zoom = 1.0
        self.show_dead_var = tk.BooleanVar(value=False)
        self._last_tree_canvas_size: tuple[int, int] = (0, 0)
        self._last_dfa_canvas_size: tuple[int, int] = (0, 0)

        self.tree_renderer = SyntaxTreeRenderer()
        self.dfa_renderer = DFADiagramRenderer()

        self._configure_styles()
        self._build_header()
        self._build_workspace()

        self.dfa_renderer.attach(self.dfa_scroll.canvas)
        self.tree_scroll.canvas.bind("<Configure>", self._on_tree_canvas_configure)
        self.dfa_scroll.canvas.bind("<Configure>", self._on_dfa_canvas_configure)
        self.run_convert()

    def _configure_styles(self) -> None:
        style = ttk.Style()
        style.theme_use("clam")

        style.configure("TFrame", background=THEME["bg_app"])
        style.configure("Card.TFrame", background=THEME["bg_card"])
        style.configure(
            "Treeview",
            background=THEME["bg_card"],
            foreground=THEME["text_primary"],
            fieldbackground=THEME["bg_card"],
            rowheight=27,
            font=("Segoe UI", 9),
            borderwidth=0,
        )
        style.configure(
            "Treeview.Heading",
            background="#e2e8f0",
            foreground=THEME["text_primary"],
            font=("Segoe UI", 9, "bold"),
            relief="flat",
            padding=(6, 5),
        )
        style.map(
            "Treeview",
            background=[("selected", "#dbeafe")],
            foreground=[("selected", THEME["text_primary"])],
        )
        style.configure("TNotebook", background=THEME["bg_card"], borderwidth=0)
        style.configure(
            "TNotebook.Tab",
            padding=[16, 8],
            font=("Segoe UI", 9, "bold"),
            background="#e2e8f0",
            foreground=THEME["text_secondary"],
        )
        style.map(
            "TNotebook.Tab",
            background=[("selected", THEME["bg_card"]), ("active", "#f1f5f9")],
            foreground=[("selected", THEME["accent"])],
        )
        style.configure(
            "Toolbar.TCheckbutton",
            background=THEME["bg_subtle"],
            foreground=THEME["text_primary"],
            font=("Segoe UI", 9),
        )

    def _build_header(self) -> None:
        header = tk.Frame(
            self.win,
            bg=THEME["bg_card"],
            padx=20,
            pady=14,
            highlightbackground=THEME["border"],
            highlightthickness=1,
        )
        header.pack(fill="x", padx=14, pady=(14, 10))

        # Baris judul & deskripsi ringkas
        title_row = tk.Frame(header, bg=THEME["bg_card"])
        title_row.pack(fill="x", pady=(0, 10))

        tk.Label(
            title_row,
            text="Regular Expression -> DFA",
            bg=THEME["bg_card"],
            fg=THEME["text_primary"],
            font=("Segoe UI", 13, "bold"),
        ).pack(side="left")

        tk.Label(
            title_row,
            text="Direct Method  •  Syntax Tree  •  Nullable / Firstpos / Lastpos  •  Followpos",
            bg=THEME["bg_card"],
            fg=THEME["text_muted"],
            font=("Segoe UI", 9),
        ).pack(side="left", padx=(14, 0), pady=(2, 0))

        # Baris input utama
        input_row = tk.Frame(header, bg=THEME["bg_card"])
        input_row.pack(fill="x")

        tk.Label(
            input_row,
            text="Ekspresi Regular:",
            bg=THEME["bg_card"],
            fg=THEME["text_primary"],
            font=("Segoe UI", 9, "bold"),
        ).pack(side="left")

        self.entry_wrap = tk.Frame(
            input_row,
            bg=THEME["bg_subtle"],
            highlightbackground=THEME["border"],
            highlightthickness=1,
        )
        self.entry_wrap.pack(side="left", padx=(10, 6))

        self.entry = tk.Entry(
            self.entry_wrap,
            width=30,
            bg=THEME["bg_subtle"],
            fg=THEME["text_primary"],
            insertbackground=THEME["text_primary"],
            relief="flat",
            bd=0,
            font=("Consolas", 11),
        )
        self.entry.insert(0, "(a|b)*abb")
        self.entry.pack(side="left", padx=8, pady=5)
        self.entry.bind("<Return>", lambda _e: self.run_convert())

        # Tombol bantu sisip epsilon
        tk.Button(
            input_row,
            text="ε",
            bg="#f1f5f9",
            fg=THEME["text_primary"],
            activebackground="#e2e8f0",
            relief="flat",
            font=("Consolas", 10, "bold"),
            padx=9,
            pady=5,
            cursor="hand2",
            command=self._insert_epsilon,
        ).pack(side="left", padx=(0, 8))

        tk.Button(
            input_row,
            text="Konversi ke DFA",
            bg=THEME["accent"],
            fg="#ffffff",
            activebackground=THEME["accent_hover"],
            activeforeground="#ffffff",
            font=("Segoe UI", 9, "bold"),
            relief="flat",
            padx=16,
            pady=6,
            cursor="hand2",
            command=self.run_convert,
        ).pack(side="left", padx=(0, 12))

        tk.Label(
            input_row,
            text="Operator:  |  (or)   •   *  (closure)   •   .  (konkatenasi)   •   ( )   •   ε",
            bg=THEME["bg_card"],
            fg=THEME["text_muted"],
            font=("Segoe UI", 8),
        ).pack(side="right")

        # Baris preset contoh
        preset_row = tk.Frame(header, bg=THEME["bg_card"])
        preset_row.pack(fill="x", pady=(8, 0))

        tk.Label(
            preset_row,
            text="Contoh Preset:",
            bg=THEME["bg_card"],
            fg=THEME["text_muted"],
            font=("Segoe UI", 8, "bold"),
        ).pack(side="left", padx=(0, 6))

        for preset, desc in PRESET_REGEXES:
            tk.Button(
                preset_row,
                text=preset,
                bg="#f1f5f9",
                fg=THEME["text_primary"],
                activebackground="#e2e8f0",
                relief="flat",
                font=("Consolas", 9),
                padx=9,
                pady=3,
                cursor="hand2",
                command=lambda p=preset: self.set_preset(p),
            ).pack(side="left", padx=(0, 5))

        # Strip informasi hasil preprocessing & ringkasan
        meta_row = tk.Frame(header, bg=THEME["bg_card"])
        meta_row.pack(fill="x", pady=(10, 0))

        self.aug_lbl = self._make_pill(meta_row, "Augmented: -")
        self.postfix_lbl = self._make_pill(meta_row, "Postfix: -")
        self.stats_lbl = self._make_pill(meta_row, "Posisi: -  |  State: -  |  Alfabet: -", bg=THEME["accent_soft"], fg=THEME["accent_hover"])

        # Banner error validasi (tersembunyi saat input valid)
        self.error_banner = tk.Frame(
            header,
            bg=THEME["danger_soft"],
            highlightbackground=THEME["danger_border"],
            highlightthickness=1,
            padx=12,
            pady=7,
        )
        self.error_lbl = tk.Label(
            self.error_banner,
            text="",
            bg=THEME["danger_soft"],
            fg=THEME["danger"],
            font=("Segoe UI", 9, "bold"),
            anchor="w",
        )
        self.error_lbl.pack(fill="x")

    @staticmethod
    def _make_pill(parent: tk.Misc, text: str, bg: str = "#f1f5f9", fg: str = THEME["text_secondary"]) -> tk.Label:
        lbl = tk.Label(
            parent,
            text=text,
            bg=bg,
            fg=fg,
            font=("Consolas", 9),
            padx=10,
            pady=4,
        )
        lbl.pack(side="left", padx=(0, 8))
        return lbl

    def _build_workspace(self) -> None:
        main_split = tk.PanedWindow(
            self.win,
            orient="horizontal",
            bg=THEME["bg_app"],
            sashwidth=7,
            sashrelief="flat",
        )
        main_split.pack(fill="both", expand=True, padx=14, pady=(0, 14))

        # PANEL KIRI: TABEL FOLLOWPOS & TABEL TRANSISI DFA
        left_card = tk.Frame(
            main_split,
            bg=THEME["bg_card"],
            highlightbackground=THEME["border"],
            highlightthickness=1,
        )
        main_split.add(left_card, width=400, minsize=330, stretch="never")

        table_split = tk.PanedWindow(
            left_card,
            orient="vertical",
            bg=THEME["border_soft"],
            sashwidth=6,
            sashrelief="flat",
        )
        table_split.pack(fill="both", expand=True)

        # Bagian Atas Kiri: Tabel Followpos
        fp_frame = tk.Frame(table_split, bg=THEME["bg_card"], padx=12, pady=10)
        table_split.add(fp_frame, height=225, minsize=140, stretch="always")

        tk.Label(
            fp_frame,
            text="Tabel Followpos",
            bg=THEME["bg_card"],
            fg=THEME["text_primary"],
            font=("Segoe UI", 10, "bold"),
            anchor="w",
        ).pack(fill="x", pady=(0, 6))

        fp_box = tk.Frame(fp_frame, bg=THEME["bg_card"])
        fp_box.pack(fill="both", expand=True)
        fp_box.rowconfigure(0, weight=1)
        fp_box.columnconfigure(0, weight=1)

        self.fp_tree = ttk.Treeview(fp_box, columns=("pos", "sym", "fp"), show="headings")
        self.fp_tree.heading("pos", text="Pos")
        self.fp_tree.heading("sym", text="Simbol")
        self.fp_tree.heading("fp", text="Followpos")
        self.fp_tree.column("pos", width=54, minwidth=46, anchor="center", stretch=False)
        self.fp_tree.column("sym", width=72, minwidth=56, anchor="center", stretch=False)
        self.fp_tree.column("fp", width=240, minwidth=140, anchor="w", stretch=True)

        fp_v = ttk.Scrollbar(fp_box, orient="vertical", command=self.fp_tree.yview)
        fp_h = ttk.Scrollbar(fp_box, orient="horizontal", command=self.fp_tree.xview)
        self.fp_tree.configure(yscrollcommand=fp_v.set, xscrollcommand=fp_h.set)
        self.fp_tree.grid(row=0, column=0, sticky="nsew")
        fp_v.grid(row=0, column=1, sticky="ns")
        fp_h.grid(row=1, column=0, sticky="ew")

        self.fp_tree.tag_configure("even", background="#ffffff")
        self.fp_tree.tag_configure("odd", background="#f8fafc")
        self.fp_tree.tag_configure("end_marker", background=THEME["amber_soft"])

        # Bagian Bawah Kiri: Tabel Transisi DFA
        dfa_tbl_frame = tk.Frame(table_split, bg=THEME["bg_card"], padx=12, pady=10)
        table_split.add(dfa_tbl_frame, height=255, minsize=150, stretch="always")

        tk.Label(
            dfa_tbl_frame,
            text="Tabel Transisi DFA",
            bg=THEME["bg_card"],
            fg=THEME["text_primary"],
            font=("Segoe UI", 10, "bold"),
            anchor="w",
        ).pack(fill="x", pady=(0, 6))

        dfa_box = tk.Frame(dfa_tbl_frame, bg=THEME["bg_card"])
        dfa_box.pack(fill="both", expand=True)
        dfa_box.rowconfigure(0, weight=1)
        dfa_box.columnconfigure(0, weight=1)

        self.dfa_tree = ttk.Treeview(
            dfa_box,
            columns=("state", "pos", "trans", "status"),
            show="headings",
        )
        self.dfa_tree.heading("state", text="State")
        self.dfa_tree.heading("pos", text="Posisi")
        self.dfa_tree.heading("trans", text="Transisi")
        self.dfa_tree.heading("status", text="Status")
        self.dfa_tree.column("state", width=60, minwidth=50, anchor="center", stretch=False)
        self.dfa_tree.column("pos", width=98, minwidth=80, anchor="w", stretch=False)
        self.dfa_tree.column("trans", width=155, minwidth=110, anchor="w", stretch=True)
        self.dfa_tree.column("status", width=86, minwidth=72, anchor="center", stretch=False)

        dfa_v = ttk.Scrollbar(dfa_box, orient="vertical", command=self.dfa_tree.yview)
        dfa_h = ttk.Scrollbar(dfa_box, orient="horizontal", command=self.dfa_tree.xview)
        self.dfa_tree.configure(yscrollcommand=dfa_v.set, xscrollcommand=dfa_h.set)
        self.dfa_tree.grid(row=0, column=0, sticky="nsew")
        dfa_v.grid(row=0, column=1, sticky="ns")
        dfa_h.grid(row=1, column=0, sticky="ew")

        self.dfa_tree.tag_configure("normal", background="#ffffff")
        self.dfa_tree.tag_configure("odd", background="#f8fafc")
        self.dfa_tree.tag_configure("final", background=THEME["success_soft"])
        self.dfa_tree.tag_configure("start", background=THEME["accent_soft"])
        self.dfa_tree.tag_configure("start_final", background=THEME["success_soft"])
        self.dfa_tree.tag_configure("dead", background="#f1f5f9", foreground=THEME["text_muted"])

        # PANEL KANAN: NOTEBOOK VISUALISASI
        right_card = tk.Frame(
            main_split,
            bg=THEME["bg_card"],
            highlightbackground=THEME["border"],
            highlightthickness=1,
        )
        main_split.add(right_card, minsize=500, stretch="always")

        self.notebook = ttk.Notebook(right_card)
        self.notebook.pack(fill="both", expand=True, padx=8, pady=8)

        # TAB 1: SYNTAX TREE & FOLLOWPOS
        tree_tab = tk.Frame(self.notebook, bg=THEME["bg_card"])
        self.notebook.add(tree_tab, text="Syntax Tree & Atribut")

        tree_bar = tk.Frame(
            tree_tab,
            bg=THEME["bg_subtle"],
            padx=12,
            pady=7,
            highlightbackground=THEME["border_soft"],
            highlightthickness=1,
        )
        tree_bar.pack(fill="x")

        tk.Label(
            tree_bar,
            text="Biru = Daun [pos]  •  Kuning = #  •  Abu = Operator (null T/F)  •  Scroll / Shift+Scroll",
            bg=THEME["bg_subtle"],
            fg=THEME["text_secondary"],
            font=("Segoe UI", 8),
        ).pack(side="left")

        self._build_zoom_controls(
            tree_bar,
            on_out=lambda: self._zoom_tree(-1),
            on_in=lambda: self._zoom_tree(1),
            on_reset=self._reset_tree_view,
            reset_text="100%",
        )
        self.tree_zoom_lbl = self._last_zoom_label

        self.tree_scroll = ScrollableCanvas(tree_tab, bg=THEME["bg_subtle"], on_zoom=self._zoom_tree)
        self.tree_scroll.pack(fill="both", expand=True)

        # TAB 2: DIAGRAM DFA
        dfa_tab = tk.Frame(self.notebook, bg=THEME["bg_card"])
        self.notebook.add(dfa_tab, text="Diagram DFA")

        dfa_bar = tk.Frame(
            dfa_tab,
            bg=THEME["bg_subtle"],
            padx=12,
            pady=7,
            highlightbackground=THEME["border_soft"],
            highlightthickness=1,
        )
        dfa_bar.pack(fill="x")

        tk.Label(
            dfa_bar,
            text="Panah Hijau = Start  •  Lingkaran Ganda = Final  •  Seret state untuk atur posisi",
            bg=THEME["bg_subtle"],
            fg=THEME["text_secondary"],
            font=("Segoe UI", 8),
        ).pack(side="left")

        self._build_zoom_controls(
            dfa_bar,
            on_out=lambda: self._zoom_dfa(-1),
            on_in=lambda: self._zoom_dfa(1),
            on_reset=self._reset_dfa_layout,
            reset_text="Reset Layout",
        )
        self.dfa_zoom_lbl = self._last_zoom_label

        ttk.Checkbutton(
            dfa_bar,
            text="Dead State (∅)",
            variable=self.show_dead_var,
            style="Toolbar.TCheckbutton",
            command=self._toggle_dead_state,
        ).pack(side="right", padx=(0, 12))

        self.dfa_scroll = ScrollableCanvas(dfa_tab, bg=THEME["bg_subtle"], on_zoom=self._zoom_dfa)
        self.dfa_scroll.pack(fill="both", expand=True)

        # Strip bawah Tab DFA untuk simulasi Accept / Reject & step-by-step
        test_bar = tk.Frame(
            dfa_tab,
            bg=THEME["bg_card"],
            padx=12,
            pady=8,
            highlightbackground=THEME["border_soft"],
            highlightthickness=1,
        )
        test_bar.pack(fill="x")

        test_row1 = tk.Frame(test_bar, bg=THEME["bg_card"])
        test_row1.pack(fill="x")

        tk.Label(
            test_row1,
            text="Uji String:",
            bg=THEME["bg_card"],
            fg=THEME["text_primary"],
            font=("Segoe UI", 9, "bold"),
        ).pack(side="left")

        self.test_entry = tk.Entry(
            test_row1,
            width=13,
            bg=THEME["bg_subtle"],
            fg=THEME["text_primary"],
            relief="solid",
            bd=1,
            font=("Consolas", 9),
        )
        self.test_entry.insert(0, "abb")
        self.test_entry.pack(side="left", padx=(6, 5), ipady=2)
        self.test_entry.bind("<Return>", lambda _e: self._run_string_test())

        tk.Button(
            test_row1,
            text="Cek",
            bg=THEME["accent"],
            fg="#ffffff",
            activebackground=THEME["accent_hover"],
            activeforeground="#ffffff",
            relief="flat",
            font=("Segoe UI", 8, "bold"),
            padx=9,
            pady=3,
            cursor="hand2",
            command=self._run_string_test,
        ).pack(side="left", padx=(0, 5))

        step_btn_kw = {
            "bg": "#f1f5f9",
            "fg": THEME["text_primary"],
            "activebackground": "#e2e8f0",
            "relief": "flat",
            "font": ("Segoe UI", 8, "bold"),
            "padx": 6,
            "pady": 3,
            "cursor": "hand2",
        }
        tk.Button(test_row1, text="|<", command=self._step_sim_start, **step_btn_kw).pack(side="left", padx=1)
        tk.Button(test_row1, text="Step >", command=self._step_sim_next, **step_btn_kw).pack(side="left", padx=1)
        tk.Button(test_row1, text=">>", command=self._step_sim_end, **step_btn_kw).pack(side="left", padx=1)
        tk.Button(test_row1, text="Reset", command=self._clear_simulation, **step_btn_kw).pack(side="left", padx=(2, 4))

        self.sample_chips_frame = tk.Frame(test_row1, bg=THEME["bg_card"])
        self.sample_chips_frame.pack(side="right")

        test_row2 = tk.Frame(test_bar, bg=THEME["bg_card"])
        test_row2.pack(fill="x", pady=(6, 0))

        self.sim_badge_lbl = tk.Label(
            test_row2,
            text="SIAP",
            bg="#e2e8f0",
            fg=THEME["text_secondary"],
            font=("Segoe UI", 8, "bold"),
            padx=9,
            pady=2,
        )
        self.sim_badge_lbl.pack(side="left", padx=(0, 8))

        self.test_result_lbl = tk.Label(
            test_row2,
            text="Klik Cek / Enter untuk uji ACCEPT atau REJECT.",
            bg=THEME["bg_card"],
            fg=THEME["text_muted"],
            font=("Segoe UI", 8),
            anchor="w",
        )
        self.test_result_lbl.pack(side="left")

        self.sim_trace_lbl = tk.Label(
            test_row2,
            text="Lintasan: -",
            bg=THEME["bg_card"],
            fg=THEME["text_secondary"],
            font=("Consolas", 8),
            anchor="e",
        )
        self.sim_trace_lbl.pack(side="right", padx=(10, 0))

        # TAB 3: UJI STRING (ACCEPT / REJECT & BATCH TESTER)
        self._build_accept_reject_tab()

    def _build_accept_reject_tab(self) -> None:
        tab = tk.Frame(self.notebook, bg=THEME["bg_card"])
        self.notebook.add(tab, text="Uji String (Accept / Reject)")

        split = tk.PanedWindow(
            tab,
            orient="vertical",
            bg=THEME["border_soft"],
            sashwidth=6,
            sashrelief="flat",
        )
        split.pack(fill="both", expand=True)

        # Bagian Atas: Trace Langkah demi Langkah
        trace_card = tk.Frame(split, bg=THEME["bg_card"], padx=14, pady=8)
        split.add(trace_card, height=175, minsize=120, stretch="always")

        trace_hdr = tk.Frame(trace_card, bg=THEME["bg_card"])
        trace_hdr.pack(fill="x", pady=(0, 6))

        tk.Label(
            trace_hdr,
            text="Trace Langkah demi Langkah",
            bg=THEME["bg_card"],
            fg=THEME["text_primary"],
            font=("Segoe UI", 10, "bold"),
        ).pack(side="left")

        self.tab3_verdict_lbl = tk.Label(
            trace_hdr,
            text="Pilih atau uji string untuk melihat trace",
            bg=THEME["bg_card"],
            fg=THEME["text_muted"],
            font=("Segoe UI", 8),
        )
        self.tab3_verdict_lbl.pack(side="right")

        trace_box = tk.Frame(trace_card, bg=THEME["bg_card"])
        trace_box.pack(fill="both", expand=True)
        trace_box.rowconfigure(0, weight=1)
        trace_box.columnconfigure(0, weight=1)

        self.trace_tree = ttk.Treeview(
            trace_box,
            columns=("step", "from", "sym", "to", "note"),
            show="headings",
        )
        self.trace_tree.heading("step", text="Langkah")
        self.trace_tree.heading("from", text="Dari State")
        self.trace_tree.heading("sym", text="Simbol")
        self.trace_tree.heading("to", text="Ke State")
        self.trace_tree.heading("note", text="Keterangan")
        self.trace_tree.column("step", width=68, minwidth=54, anchor="center", stretch=False)
        self.trace_tree.column("from", width=78, minwidth=60, anchor="center", stretch=False)
        self.trace_tree.column("sym", width=64, minwidth=50, anchor="center", stretch=False)
        self.trace_tree.column("to", width=78, minwidth=60, anchor="center", stretch=False)
        self.trace_tree.column("note", width=240, minwidth=140, anchor="w", stretch=True)

        tr_v = ttk.Scrollbar(trace_box, orient="vertical", command=self.trace_tree.yview)
        tr_h = ttk.Scrollbar(trace_box, orient="horizontal", command=self.trace_tree.xview)
        self.trace_tree.configure(yscrollcommand=tr_v.set, xscrollcommand=tr_h.set)
        self.trace_tree.grid(row=0, column=0, sticky="nsew")
        tr_v.grid(row=0, column=1, sticky="ns")
        tr_h.grid(row=1, column=0, sticky="ew")

        self.trace_tree.tag_configure("step_normal", background="#ffffff")
        self.trace_tree.tag_configure("step_active", background="#dbeafe")
        self.trace_tree.tag_configure("verdict_accept", background=THEME["success_soft"], foreground=THEME["success"])
        self.trace_tree.tag_configure("verdict_reject", background=THEME["danger_soft"], foreground=THEME["danger"])

        # Bagian Bawah: Pengujian Batch Banyak String
        batch_card = tk.Frame(split, bg=THEME["bg_card"], padx=14, pady=8)
        split.add(batch_card, height=225, minsize=140, stretch="always")

        batch_hdr = tk.Frame(batch_card, bg=THEME["bg_card"])
        batch_hdr.pack(fill="x", pady=(0, 4))

        tk.Label(
            batch_hdr,
            text="Uji Batch (Accept / Reject)",
            bg=THEME["bg_card"],
            fg=THEME["text_primary"],
            font=("Segoe UI", 10, "bold"),
        ).pack(side="left")

        self.batch_summary_lbl = tk.Label(
            batch_hdr,
            text="Accept: 0  •  Reject: 0",
            bg="#f1f5f9",
            fg=THEME["text_secondary"],
            font=("Segoe UI", 8, "bold"),
            padx=9,
            pady=3,
        )
        self.batch_summary_lbl.pack(side="right")

        tk.Label(
            batch_card,
            text="1 string per baris (tulis 'ε' untuk string kosong)  •  Klik ganda baris hasil untuk sorot diagram",
            bg=THEME["bg_card"],
            fg=THEME["text_muted"],
            font=("Segoe UI", 8),
            anchor="w",
        ).pack(fill="x", pady=(0, 6))

        batch_body = tk.Frame(batch_card, bg=THEME["bg_card"])
        batch_body.pack(fill="both", expand=True)
        batch_body.rowconfigure(0, weight=1)
        batch_body.columnconfigure(1, weight=1)

        # Panel input batch (kiri)
        batch_in_panel = tk.Frame(batch_body, bg=THEME["bg_card"])
        batch_in_panel.grid(row=0, column=0, sticky="ns", padx=(0, 12))

        self.batch_text = tk.Text(
            batch_in_panel,
            width=18,
            height=5,
            bg=THEME["bg_subtle"],
            fg=THEME["text_primary"],
            relief="solid",
            bd=1,
            font=("Consolas", 9),
            padx=6,
            pady=6,
        )
        self.batch_text.pack(fill="both", expand=True)

        batch_btns = tk.Frame(batch_in_panel, bg=THEME["bg_card"])
        batch_btns.pack(fill="x", pady=(6, 0))

        tk.Button(
            batch_btns,
            text="Jalankan Batch",
            bg=THEME["accent"],
            fg="#ffffff",
            activebackground=THEME["accent_hover"],
            activeforeground="#ffffff",
            relief="flat",
            font=("Segoe UI", 8, "bold"),
            padx=10,
            pady=4,
            cursor="hand2",
            command=self._run_batch_test,
        ).pack(side="left", fill="x", expand=True)

        tk.Button(
            batch_btns,
            text="Isi Contoh",
            bg="#f1f5f9",
            fg=THEME["text_primary"],
            activebackground="#e2e8f0",
            relief="flat",
            font=("Segoe UI", 8),
            padx=8,
            pady=4,
            cursor="hand2",
            command=self._populate_sample_tests,
        ).pack(side="left", padx=(6, 0))

        # Tabel hasil batch (kanan)
        batch_tbl_box = tk.Frame(batch_body, bg=THEME["bg_card"])
        batch_tbl_box.grid(row=0, column=1, sticky="nsew")
        batch_tbl_box.rowconfigure(0, weight=1)
        batch_tbl_box.columnconfigure(0, weight=1)

        self.batch_tree = ttk.Treeview(
            batch_tbl_box,
            columns=("no", "str", "status", "end_state", "path"),
            show="headings",
        )
        self.batch_tree.heading("no", text="No")
        self.batch_tree.heading("str", text="String")
        self.batch_tree.heading("status", text="Hasil")
        self.batch_tree.heading("end_state", text="State Akhir")
        self.batch_tree.heading("path", text="Lintasan & Alasan")
        self.batch_tree.column("no", width=36, minwidth=30, anchor="center", stretch=False)
        self.batch_tree.column("str", width=84, minwidth=60, anchor="w", stretch=False)
        self.batch_tree.column("status", width=80, minwidth=68, anchor="center", stretch=False)
        self.batch_tree.column("end_state", width=76, minwidth=60, anchor="center", stretch=False)
        self.batch_tree.column("path", width=180, minwidth=120, anchor="w", stretch=True)

        bt_v = ttk.Scrollbar(batch_tbl_box, orient="vertical", command=self.batch_tree.yview)
        bt_h = ttk.Scrollbar(batch_tbl_box, orient="horizontal", command=self.batch_tree.xview)
        self.batch_tree.configure(yscrollcommand=bt_v.set, xscrollcommand=bt_h.set)
        self.batch_tree.grid(row=0, column=0, sticky="nsew")
        bt_v.grid(row=0, column=1, sticky="ns")
        bt_h.grid(row=1, column=0, sticky="ew")

        self.batch_tree.tag_configure("accept", background=THEME["success_soft"], foreground=THEME["success"])
        self.batch_tree.tag_configure("reject", background=THEME["danger_soft"], foreground=THEME["danger"])
        self.batch_tree.bind("<Double-1>", self._on_batch_row_activate)

    def _build_zoom_controls(
        self,
        parent: tk.Misc,
        on_out,
        on_in,
        on_reset,
        reset_text: str,
    ) -> None:
        box = tk.Frame(parent, bg=THEME["bg_subtle"])
        box.pack(side="right")

        btn_kw = {
            "bg": THEME["bg_card"],
            "fg": THEME["text_primary"],
            "activebackground": "#e2e8f0",
            "relief": "solid",
            "bd": 1,
            "font": ("Segoe UI", 8, "bold"),
            "cursor": "hand2",
            "padx": 7,
            "pady": 2,
        }
        tk.Button(box, text="-", command=on_out, **btn_kw).pack(side="left")
        self._last_zoom_label = tk.Label(
            box,
            text="100%",
            width=5,
            bg=THEME["bg_subtle"],
            fg=THEME["text_secondary"],
            font=("Consolas", 8, "bold"),
        )
        self._last_zoom_label.pack(side="left", padx=2)
        tk.Button(box, text="+", command=on_in, **btn_kw).pack(side="left")
        tk.Button(box, text=reset_text, command=on_reset, **btn_kw).pack(side="left", padx=(6, 0))

    # --------------------------------------------------------------------------
    # AKSI & EVENT HANDLER
    # --------------------------------------------------------------------------

    def _insert_epsilon(self) -> None:
        idx = self.entry.index(tk.INSERT)
        self.entry.insert(idx, EPSILON_SYMBOL)
        self.entry.focus_set()

    def set_preset(self, regex: str) -> None:
        self.entry.delete(0, "end")
        self.entry.insert(0, regex)
        self.run_convert()

    def _show_error(self, message: str) -> None:
        self.entry_wrap.configure(highlightbackground=THEME["danger"], highlightthickness=2)
        self.error_lbl.configure(text=f"Validasi Input: {message}")
        if not self.error_banner.winfo_manager():
            self.error_banner.pack(fill="x", pady=(10, 0))
        self.entry.focus_set()

    def _clear_error(self) -> None:
        self.entry_wrap.configure(highlightbackground=THEME["border"], highlightthickness=1)
        if self.error_banner.winfo_manager():
            self.error_banner.pack_forget()

    def run_convert(self) -> None:
        raw_regex = self.entry.get()
        try:
            clean_regex = preprocess_and_validate(raw_regex)
            augmented = insert_concat_and_augment(clean_regex)
            postfix = infix_to_postfix(augmented)
            root, pos_map, total_pos = build_syntax_tree(postfix)
            followpos = compute_tree_functions(root, total_pos)
            dfa = build_dfa(
                root,
                followpos,
                pos_map,
                include_dead_state=self.show_dead_var.get(),
            )
        except RegexSyntaxError as err:
            self._show_error(str(err))
            return
        except Exception as err:
            self._show_error(f"Gagal memproses ekspresi: {err}")
            return

        self._clear_error()
        self.current_root = root
        self.current_followpos = followpos
        self.current_pos_map = pos_map
        self.current_dfa = dfa
        self.dfa_positions = compute_default_dfa_positions(dfa)
        self.dfa_renderer.reset_user_drag()

        alpha_txt = "{" + ", ".join(dfa.alphabet) + "}" if dfa.alphabet else "∅"
        self.aug_lbl.configure(text=f"Augmented: {augmented}")
        self.postfix_lbl.configure(text=f"Postfix: {postfix}")
        self.stats_lbl.configure(
            text=f"Posisi: {total_pos}  |  State DFA: {len(dfa.states)}  |  Alfabet: {alpha_txt}"
        )

        self._populate_followpos_table()
        self._populate_dfa_table()
        self._render_tree()
        self._clear_simulation(render=False)
        self._render_dfa()
        self._populate_sample_tests()

    def _on_tree_canvas_configure(self, event: tk.Event) -> None:
        size = (event.width, event.height)
        if size != self._last_tree_canvas_size and event.width > 10:
            self._last_tree_canvas_size = size
            self._render_tree()

    def _on_dfa_canvas_configure(self, event: tk.Event) -> None:
        size = (event.width, event.height)
        if size != self._last_dfa_canvas_size and event.width > 10:
            self._last_dfa_canvas_size = size
            self._render_dfa()

    def _toggle_dead_state(self) -> None:
        if self.current_root is None:
            return
        self.current_dfa = build_dfa(
            self.current_root,
            self.current_followpos,
            self.current_pos_map,
            include_dead_state=self.show_dead_var.get(),
        )
        self.dfa_positions = compute_default_dfa_positions(self.current_dfa)
        self.dfa_renderer.reset_user_drag()
        self._populate_dfa_table()
        self._clear_simulation(render=False)
        self._render_dfa()
        self._run_batch_test()
        alpha_txt = "{" + ", ".join(self.current_dfa.alphabet) + "}" if self.current_dfa.alphabet else "∅"
        self.stats_lbl.configure(
            text=f"Posisi: {len(self.current_pos_map)}  |  State DFA: {len(self.current_dfa.states)}  |  Alfabet: {alpha_txt}"
        )

    def _populate_followpos_table(self) -> None:
        for item in self.fp_tree.get_children():
            self.fp_tree.delete(item)

        for idx, pos in enumerate(sorted(self.current_followpos.keys())):
            sym = self.current_pos_map[pos]
            fp_txt = format_pos_set(self.current_followpos[pos])
            if sym == END_MARKER:
                tag = "end_marker"
            else:
                tag = "even" if idx % 2 == 0 else "odd"
            self.fp_tree.insert("", "end", values=(pos, sym, fp_txt), tags=(tag,))

    def _populate_dfa_table(self) -> None:
        for item in self.dfa_tree.get_children():
            self.dfa_tree.delete(item)

        dfa = self.current_dfa
        if dfa is None:
            return

        for idx, state in enumerate(dfa.states):
            name = dfa.state_names[state]
            pos_txt = format_pos_set(state)
            trans_map = dfa.transitions.get(state, {})
            trans_txt = ", ".join(f"{sym} -> {dfa.state_names[nxt]}" for sym, nxt in trans_map.items()) or "-"

            is_start = state == dfa.start_state
            is_final = state in dfa.accepting_states
            is_dead = len(state) == 0

            if is_start and is_final:
                status = "Start, Final"
                tag = "start_final"
            elif is_start:
                status = "Start"
                tag = "start"
            elif is_final:
                status = "Final"
                tag = "final"
            elif is_dead:
                status = "Dead"
                tag = "dead"
            else:
                status = "-"
                tag = "normal" if idx % 2 == 0 else "odd"

            self.dfa_tree.insert("", "end", values=(name, pos_txt, trans_txt, status), tags=(tag,))

    def _render_tree(self) -> None:
        if self.current_root is None:
            return
        self.tree_renderer.render(self.tree_scroll.canvas, self.current_root, zoom=self.tree_zoom)
        self.tree_zoom_lbl.configure(text=f"{round(self.tree_zoom * 100)}%")

    def _render_dfa(self, sim_highlight: SimulationHighlight | None = None) -> None:
        if self.current_dfa is None:
            return
        active_hi = sim_highlight if sim_highlight is not None else self.current_sim_highlight
        self.dfa_renderer.render(
            self.dfa_scroll.canvas,
            self.current_dfa,
            self.dfa_positions,
            zoom=self.dfa_zoom,
            sim_highlight=active_hi,
        )
        self.dfa_zoom_lbl.configure(text=f"{round(self.dfa_zoom * 100)}%")

    def _zoom_tree(self, step: int) -> None:
        new_zoom = min(1.8, max(0.5, round(self.tree_zoom + step * 0.1, 2)))
        if new_zoom != self.tree_zoom:
            self.tree_zoom = new_zoom
            self._render_tree()

    def _reset_tree_view(self) -> None:
        self.tree_zoom = 1.0
        self._render_tree()
        self.tree_scroll.canvas.xview_moveto(0.0)
        self.tree_scroll.canvas.yview_moveto(0.0)

    def _zoom_dfa(self, step: int) -> None:
        new_zoom = min(1.8, max(0.5, round(self.dfa_zoom + step * 0.1, 2)))
        if new_zoom != self.dfa_zoom:
            self.dfa_zoom = new_zoom
            self._render_dfa()

    def _reset_dfa_layout(self) -> None:
        if self.current_dfa is None:
            return
        self.dfa_zoom = 1.0
        self.dfa_positions = compute_default_dfa_positions(self.current_dfa)
        self.dfa_renderer.reset_user_drag()
        self._render_dfa()

    # --------------------------------------------------------------------------
    # SIMULASI ACCEPT / REJECT (TUNGGAL, STEP-BY-STEP, DAN BATCH)
    # --------------------------------------------------------------------------

    @staticmethod
    def _normalize_test_input(raw: str, alphabet: list[str]) -> str:
        if raw == EPSILON_SYMBOL and EPSILON_SYMBOL not in alphabet:
            return ""
        return raw

    def _build_simulation_highlight(
        self,
        sim: SimulationResult,
        step_limit: int | None = None,
    ) -> SimulationHighlight:
        """Membentuk sorotan state & transisi untuk diagram DFA."""
        limit = len(sim.steps) if step_limit is None else max(0, min(step_limit, len(sim.steps)))
        visited: set[frozenset[int]] = {sim.start_state}
        traversed: set[tuple[frozenset[int], frozenset[int]]] = set()
        active_edge: tuple[frozenset[int], frozenset[int]] | None = None
        active_state: frozenset[int] | None = sim.start_state

        for idx in range(limit):
            st = sim.steps[idx]
            if st.to_state is not None:
                pair = (st.from_state, st.to_state)
                traversed.add(pair)
                if idx == limit - 1:
                    active_edge = pair
                visited.add(st.to_state)
                active_state = st.to_state
            else:
                active_state = st.from_state

        is_finished = limit == len(sim.steps)
        verdict = sim.status_label if is_finished else "STEP"
        return SimulationHighlight(
            active_state=active_state,
            visited_states=visited,
            traversed_edges=traversed,
            active_edge=active_edge,
            verdict=verdict,
        )

    def _apply_simulation_view(self) -> None:
        """Menyinkronkan tampilan badge, diagram DFA, dan tabel trace langkah."""
        sim = self.current_sim
        if sim is None or self.current_dfa is None:
            return

        total_steps = len(sim.steps)
        step = total_steps if self.current_sim_step is None else self.current_sim_step
        is_finished = step >= total_steps

        self.current_sim_highlight = self._build_simulation_highlight(sim, step_limit=step)
        self._render_dfa(sim_highlight=self.current_sim_highlight)

        if is_finished:
            if sim.accepted:
                self.sim_badge_lbl.configure(
                    text="✓ ACCEPT",
                    bg=THEME["success_badge"],
                    fg="#ffffff",
                )
                self.test_result_lbl.configure(
                    text=f"String '{sim.display_input()}': {sim.reason}",
                    fg=THEME["success"],
                )
                self.tab3_verdict_lbl.configure(
                    text=f"✓ ACCEPT — String '{sim.display_input()}': {sim.reason}",
                    fg=THEME["success"],
                )
            else:
                self.sim_badge_lbl.configure(
                    text="✗ REJECT",
                    bg=THEME["danger_badge"],
                    fg="#ffffff",
                )
                self.test_result_lbl.configure(
                    text=f"String '{sim.display_input()}': {sim.reason}",
                    fg=THEME["danger"],
                )
                self.tab3_verdict_lbl.configure(
                    text=f"✗ REJECT — String '{sim.display_input()}': {sim.reason}",
                    fg=THEME["danger"],
                )
        else:
            cur_state = self.current_sim_highlight.active_state
            cur_name = self.current_dfa.state_names.get(cur_state, "-") if cur_state is not None else "-"
            next_sym = sim.steps[step].symbol if step < total_steps else "-"
            self.sim_badge_lbl.configure(
                text=f"LANGKAH {step}/{total_steps}",
                bg=THEME["accent"],
                fg="#ffffff",
            )
            self.test_result_lbl.configure(
                text=f"Di state {cur_name}; simbol berikutnya '{next_sym}'.",
                fg=THEME["accent_hover"],
            )
            self.tab3_verdict_lbl.configure(
                text=f"Simulasi '{sim.display_input()}' — Langkah {step}/{total_steps} (di {cur_name})",
                fg=THEME["accent_hover"],
            )

        trace_txt = sim.trace_summary(max_step=step) or self.current_dfa.state_names[sim.start_state]
        short_trace = trace_txt if len(trace_txt) <= 50 else "..." + trace_txt[-47:]
        self.sim_trace_lbl.configure(text=f"Lintasan: {short_trace}")

        # Perbarui tabel trace di Tab 3
        for item in self.trace_tree.get_children():
            self.trace_tree.delete(item)

        self.trace_tree.insert(
            "",
            "end",
            values=("0", "-", "-", self.current_dfa.state_names[sim.start_state], "Mulai dari start state"),
            tags=("step_active" if step == 0 and not is_finished else "step_normal",),
        )
        for idx, st in enumerate(sim.steps, start=1):
            note = "Dead state (tidak ada transisi)" if st.is_dead else f"Baca '{st.symbol}' -> {st.to_name}"
            tag = "step_active" if (idx == step and not is_finished) else "step_normal"
            self.trace_tree.insert(
                "",
                "end",
                values=(str(idx), st.from_name, st.symbol, st.to_name, note),
                tags=(tag,),
            )

        if is_finished:
            end_name = self.current_dfa.state_names[sim.final_state] if sim.final_state is not None else "∅"
            self.trace_tree.insert(
                "",
                "end",
                values=("Akhir", end_name, "-", sim.status_label, sim.reason),
                tags=("verdict_accept" if sim.accepted else "verdict_reject",),
            )

    def _run_string_test(self) -> None:
        if self.current_dfa is None:
            return
        normalized = self._normalize_test_input(self.test_entry.get(), self.current_dfa.alphabet)
        self.current_sim = simulate_dfa(self.current_dfa, normalized)
        self.current_sim_step = len(self.current_sim.steps)
        self._apply_simulation_view()

    def _ensure_simulation_ready(self) -> bool:
        if self.current_dfa is None:
            return False
        normalized = self._normalize_test_input(self.test_entry.get(), self.current_dfa.alphabet)
        if self.current_sim is None or self.current_sim.input_string != normalized:
            self.current_sim = simulate_dfa(self.current_dfa, normalized)
            self.current_sim_step = 0
        return True

    def _step_sim_start(self) -> None:
        if not self._ensure_simulation_ready():
            return
        self.current_sim_step = 0
        self._apply_simulation_view()

    def _step_sim_next(self) -> None:
        if not self._ensure_simulation_ready() or self.current_sim is None:
            return
        if self.current_sim_step is None:
            self.current_sim_step = 0
        elif self.current_sim_step < len(self.current_sim.steps):
            self.current_sim_step += 1
        self._apply_simulation_view()

    def _step_sim_end(self) -> None:
        if not self._ensure_simulation_ready() or self.current_sim is None:
            return
        self.current_sim_step = len(self.current_sim.steps)
        self._apply_simulation_view()

    def _clear_simulation(self, render: bool = True) -> None:
        self.current_sim = None
        self.current_sim_step = None
        self.current_sim_highlight = None
        self.sim_badge_lbl.configure(text="SIAP", bg="#e2e8f0", fg=THEME["text_secondary"])
        self.test_result_lbl.configure(
            text="Klik Cek / Enter untuk uji ACCEPT atau REJECT.",
            fg=THEME["text_muted"],
        )
        self.sim_trace_lbl.configure(text="Lintasan: -")
        self.tab3_verdict_lbl.configure(
            text="Pilih atau uji string untuk melihat trace",
            fg=THEME["text_muted"],
        )
        for item in self.trace_tree.get_children():
            self.trace_tree.delete(item)
        if render:
            self._render_dfa(sim_highlight=None)

    def _run_quick_sample(self, sample_str: str) -> None:
        self.test_entry.delete(0, "end")
        self.test_entry.insert(0, EPSILON_SYMBOL if sample_str == "" else sample_str)
        self._run_string_test()

    def _populate_sample_tests(self) -> None:
        for child in self.sample_chips_frame.winfo_children():
            child.destroy()

        if self.current_dfa is None:
            return

        samples = generate_sample_test_strings(self.current_dfa, max_accept=2, max_reject=2)
        if samples:
            tk.Label(
                self.sample_chips_frame,
                text="Contoh:",
                bg=THEME["bg_card"],
                fg=THEME["text_muted"],
                font=("Segoe UI", 8),
            ).pack(side="left", padx=(4, 3))

            for s_val, expected_acc in samples[:4]:
                disp = EPSILON_SYMBOL if s_val == "" else s_val
                chip_bg = THEME["success_soft"] if expected_acc else THEME["danger_soft"]
                chip_fg = THEME["success"] if expected_acc else THEME["danger"]
                prefix = "✓" if expected_acc else "✗"
                tk.Button(
                    self.sample_chips_frame,
                    text=f"{prefix} {disp}",
                    bg=chip_bg,
                    fg=chip_fg,
                    activebackground="#e2e8f0",
                    relief="flat",
                    font=("Consolas", 8, "bold"),
                    padx=5,
                    pady=1,
                    cursor="hand2",
                    command=lambda val=s_val: self._run_quick_sample(val),
                ).pack(side="left", padx=2)

        # Isi juga kotak uji batch dengan contoh Accept & Reject yang lengkap
        batch_samples = generate_sample_test_strings(self.current_dfa, max_accept=4, max_reject=4)
        self.batch_text.delete("1.0", "end")
        lines = [(EPSILON_SYMBOL if s == "" else s) for s, _ in batch_samples]
        self.batch_text.insert("1.0", "\n".join(lines))
        self._run_batch_test()

    def _run_batch_test(self) -> None:
        for item in self.batch_tree.get_children():
            self.batch_tree.delete(item)

        if self.current_dfa is None:
            return

        raw_lines = self.batch_text.get("1.0", "end").splitlines()
        accept_count = 0
        reject_count = 0
        row_no = 0

        for raw_line in raw_lines:
            cleaned = raw_line.strip()
            if not cleaned:
                continue
            row_no += 1
            test_input = self._normalize_test_input(cleaned, self.current_dfa.alphabet)
            sim = simulate_dfa(self.current_dfa, test_input)
            if sim.accepted:
                accept_count += 1
                badge = "✓ ACCEPT"
                tag = "accept"
            else:
                reject_count += 1
                badge = "✗ REJECT"
                tag = "reject"

            end_name = self.current_dfa.state_names[sim.final_state] if sim.final_state is not None else "∅"
            trace_str = sim.trace_summary() or self.current_dfa.state_names[sim.start_state]
            info_str = f"{trace_str}  •  {sim.reason}"
            self.batch_tree.insert(
                "",
                "end",
                values=(row_no, sim.display_input(), badge, end_name, info_str),
                tags=(tag,),
            )

        self.batch_summary_lbl.configure(text=f"Accept: {accept_count}  •  Reject: {reject_count}")

    def _on_batch_row_activate(self, _event: tk.Event) -> None:
        selection = self.batch_tree.selection()
        if not selection or self.current_dfa is None:
            return
        values = self.batch_tree.item(selection[0], "values")
        if not values or len(values) < 2:
            return
        selected_str = str(values[1])
        self.test_entry.delete(0, "end")
        self.test_entry.insert(0, selected_str)
        self._run_string_test()
        self.notebook.select(1)


def _enable_dpi_awareness() -> None:
    """Mengaktifkan DPI awareness pada Windows agar tipografi terlihat tajam."""
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass


def main() -> None:
    _enable_dpi_awareness()
    root = tk.Tk()
    RegexDFAApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
