from __future__ import annotations

import ctypes
import math
from collections import deque
from dataclasses import dataclass, field

try:
    import tkinter as tk
    from tkinter import font as tkfont
    from tkinter import ttk
    HAS_TK = True
except ModuleNotFoundError:
    tk = None  # type: ignore[assignment]
    tkfont = None  # type: ignore[assignment]
    ttk = None  # type: ignore[assignment]
    HAS_TK = False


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
# BAGIAN 3: TATA LETAK & VISUALISASI CANVAS (KHUSUS GUI DESKTOP TKINTER)
# ==============================================================================

if HAS_TK:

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

                sh = 2.5 * zoom
                canvas.create_rectangle(
                    x0 + sh, y0 + sh, x1 + sh, y1 + sh,
                    fill=THEME["shadow"], outline="",
                )

                canvas.create_rectangle(
                    x0, y0, x1, y1,
                    fill=THEME["bg_card"], outline=border, width=max(1.2, 1.7 * zoom),
                )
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
                        bbox[0] - pad,
                        bbox[1] - pad,
                        bbox[2] + pad,
                        bbox[3] + pad,
                    )
                )