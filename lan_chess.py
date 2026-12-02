import json
import socket
import sys
import threading
import tkinter as tk
from tkinter import messagebox, simpledialog
from urllib.parse import parse_qs, urlencode, urlsplit

HOST_BIND = "0.0.0.0"
DEFAULT_PORT = 5050


def parse_invite_link(link: str) -> tuple[str, int]:
    parsed = urlsplit(link)
    if parsed.scheme != "lan-chess" or parsed.netloc != "join":
        raise ValueError("This is not a valid LAN Chess invite link.")

    params = parse_qs(parsed.query)
    hosts = params.get("host", [])
    ports = params.get("port", [])
    if len(hosts) != 1 or len(ports) != 1:
        raise ValueError("The invite link must include one host and one port.")

    host = hosts[0].strip()
    if not host or any(char.isspace() for char in host) or "/" in host:
        raise ValueError("The invite link contains an invalid host.")
    try:
        port = int(ports[0])
    except ValueError as exc:
        raise ValueError("The invite link contains an invalid port.") from exc
    if not 1024 <= port <= 65535:
        raise ValueError("The invite link port must be between 1024 and 65535.")

    return host, port


START_BOARD = [
    ["r", "n", "b", "q", "k", "b", "n", "r"],
    ["p", "p", "p", "p", "p", "p", "p", "p"],
    ["",  "",  "",  "",  "",  "",  "",  ""],
    ["",  "",  "",  "",  "",  "",  "",  ""],
    ["",  "",  "",  "",  "",  "",  "",  ""],
    ["",  "",  "",  "",  "",  "",  "",  ""],
    ["P", "P", "P", "P", "P", "P", "P", "P"],
    ["R", "N", "B", "Q", "K", "B", "N", "R"],
]


def is_white(piece: str) -> bool:
    return bool(piece) and piece.isupper()


def same_color(a: str, b: str) -> bool:
    return bool(a) and bool(b) and (a.isupper() == b.isupper())


def in_bounds(r: int, c: int) -> bool:
    return 0 <= r < 8 and 0 <= c < 8


def clone_board(board):
    return [row[:] for row in board]


def find_king(board, white_turn: bool):
    target = "K" if white_turn else "k"
    for r in range(8):
        for c in range(8):
            if board[r][c] == target:
                return (r, c)
    return None


def is_square_attacked(board, target_r: int, target_c: int, by_white: bool) -> bool:
    pawn_dir = 1 if by_white else -1
    pawn_char = "P" if by_white else "p"
    for dc in (-1, 1):
        pr, pc = target_r + pawn_dir, target_c + dc
        if in_bounds(pr, pc) and board[pr][pc] == pawn_char:
            return True

    knight_char = "N" if by_white else "n"
    for dr, dc in [(-2, -1), (-2, 1), (-1, -2), (-1, 2), (1, -2), (1, 2), (2, -1), (2, 1)]:
        nr, nc = target_r + dr, target_c + dc
        if in_bounds(nr, nc) and board[nr][nc] == knight_char:
            return True

    rook_char = "R" if by_white else "r"
    queen_char = "Q" if by_white else "q"
    for dr, dc in [(-1, 0), (1, 0), (0, -1), (0, 1)]:
        r, c = target_r + dr, target_c + dc
        while in_bounds(r, c):
            p = board[r][c]
            if p:
                if p in (rook_char, queen_char):
                    return True
                break
            r += dr
            c += dc

    bishop_char = "B" if by_white else "b"
    for dr, dc in [(-1, -1), (-1, 1), (1, -1), (1, 1)]:
        r, c = target_r + dr, target_c + dc
        while in_bounds(r, c):
            p = board[r][c]
            if p:
                if p in (bishop_char, queen_char):
                    return True
                break
            r += dr
            c += dc

    king_char = "K" if by_white else "k"
    for dr in (-1, 0, 1):
        for dc in (-1, 0, 1):
            if dr == 0 and dc == 0:
                continue
            kr, kc = target_r + dr, target_c + dc
            if in_bounds(kr, kc) and board[kr][kc] == king_char:
                return True

    return False


def apply_move_raw(board, move, en_passant):
    nb = clone_board(board)
    fr, fc = move["from"]
    tr, tc = move["to"]
    piece = nb[fr][fc]
    nb[fr][fc] = ""

    if piece.lower() == "p" and en_passant == [tr, tc] and nb[tr][tc] == "":
        cap_r = tr + (1 if piece.isupper() else -1)
        nb[cap_r][tc] = ""

    if piece.lower() == "k" and abs(tc - fc) == 2:
        if tc == 6:
            nb[fr][5] = nb[fr][7]
            nb[fr][7] = ""
        elif tc == 2:
            nb[fr][3] = nb[fr][0]
            nb[fr][0] = ""

    nb[tr][tc] = piece

    if piece == "P" and tr == 0:
        nb[tr][tc] = "Q"
    elif piece == "p" and tr == 7:
        nb[tr][tc] = "q"

    return nb


def generate_pseudo_legal_moves(board, white_turn: bool, castling, en_passant):
    moves = []
    for r in range(8):
        for c in range(8):
            piece = board[r][c]
            if not piece or is_white(piece) != white_turn:
                continue
            kind = piece.lower()

            if kind == "p":
                step = -1 if white_turn else 1
                start_row = 6 if white_turn else 1

                nr = r + step
                if in_bounds(nr, c) and board[nr][c] == "":
                    moves.append({"from": [r, c], "to": [nr, c]})
                    nr2 = r + 2 * step
                    if r == start_row and board[nr2][c] == "":
                        moves.append({"from": [r, c], "to": [nr2, c]})

                for dc in (-1, 1):
                    nc = c + dc
                    if in_bounds(nr, nc):
                        target = board[nr][nc]
                        if target and not same_color(piece, target):
                            moves.append({"from": [r, c], "to": [nr, nc]})
                        elif en_passant == [nr, nc]:
                            moves.append({"from": [r, c], "to": [nr, nc]})

            elif kind == "n":
                for dr, dc in [(-2, -1), (-2, 1), (-1, -2), (-1, 2), (1, -2), (1, 2), (2, -1), (2, 1)]:
                    nr, nc = r + dr, c + dc
                    if in_bounds(nr, nc) and not same_color(piece, board[nr][nc]):
                        moves.append({"from": [r, c], "to": [nr, nc]})

            elif kind in ("b", "r", "q"):
                dirs = []
                if kind in ("b", "q"):
                    dirs += [(-1, -1), (-1, 1), (1, -1), (1, 1)]
                if kind in ("r", "q"):
                    dirs += [(-1, 0), (1, 0), (0, -1), (0, 1)]
                for dr, dc in dirs:
                    nr, nc = r + dr, c + dc
                    while in_bounds(nr, nc):
                        if board[nr][nc] == "":
                            moves.append({"from": [r, c], "to": [nr, nc]})
                        else:
                            if not same_color(piece, board[nr][nc]):
                                moves.append({"from": [r, c], "to": [nr, nc]})
                            break
                        nr += dr
                        nc += dc

            elif kind == "k":
                for dr in (-1, 0, 1):
                    for dc in (-1, 0, 1):
                        if dr == 0 and dc == 0:
                            continue
                        nr, nc = r + dr, c + dc
                        if in_bounds(nr, nc) and not same_color(piece, board[nr][nc]):
                            moves.append({"from": [r, c], "to": [nr, nc]})

                row = 7 if white_turn else 0
                if r == row and c == 4 and not is_square_attacked(board, row, 4, not white_turn):
                    can_k = castling["WK"] if white_turn else castling["BK"]
                    can_q = castling["WQ"] if white_turn else castling["BQ"]
                    if can_k and board[row][5] == "" and board[row][6] == "":
                        if not is_square_attacked(board, row, 5, not white_turn) and not is_square_attacked(board, row, 6, not white_turn):
                            moves.append({"from": [row, 4], "to": [row, 6]})
                    if can_q and board[row][3] == "" and board[row][2] == "" and board[row][1] == "":
                        if not is_square_attacked(board, row, 3, not white_turn) and not is_square_attacked(board, row, 2, not white_turn):
                            moves.append({"from": [row, 4], "to": [row, 2]})

    return moves


def generate_legal_moves(board, white_turn: bool, castling, en_passant):
    legal = []
    for m in generate_pseudo_legal_moves(board, white_turn, castling, en_passant):
        nb = apply_move_raw(board, m, en_passant)
        k_pos = find_king(nb, white_turn)
        if k_pos and not is_square_attacked(nb, k_pos[0], k_pos[1], not white_turn):
            legal.append(m)
    return legal


def format_clock(seconds: float) -> str:
    sec = max(0, int(seconds))
    mins = sec // 60
    rem = sec % 60
    return f"{mins}:{rem:02d}"


class LanChessApp:
    def __init__(self, root: tk.Tk, join_invite: tuple[str, int] | None = None):
        self.root = root
        self.root.title("LAN Chess")

        self.sock = None
        self.conn = None
        self.running = True
        self.role = None  # "host" (White) or "client" (Black)
        self.my_white = True
        self.connected = False
        self.host_port = None

        self.board = clone_board(START_BOARD)
        self.white_turn = True
        self.castling = {"WK": True, "WQ": True, "BK": True, "BQ": True}
        self.en_passant = None
        self.selected = None
        self.legal_for_selected = []
        self.game_over = False

        # Clock state (None = untimed)
        self.timed_game = False
        self.white_time = None
        self.black_time = None
        self.last_tick = None
        self.pending_draw_offer = False

        # Top connection & time bar
        top_frame = tk.Frame(root)
        top_frame.pack(pady=4)

        tk.Label(top_frame, text="Time:", font=("Arial", 10, "bold")).pack(side=tk.LEFT, padx=(0, 4))
        self.time_var = tk.StringVar(value="10 min")
        self.time_menu = tk.OptionMenu(top_frame, self.time_var, "10 min", "3 min", "No timer")
        self.time_menu.pack(side=tk.LEFT, padx=(0, 10))

        self.host_btn = tk.Button(top_frame, text="Host Game (White)", command=self.start_host)
        self.host_btn.pack(side=tk.LEFT, padx=4)
        self.join_btn = tk.Button(top_frame, text="Join Game (Black)", command=self.start_join)
        self.join_btn.pack(side=tk.LEFT, padx=4)
        self.invite_btn = tk.Button(
            top_frame, text="Copy Invite Link", command=self.copy_invite_link, state=tk.DISABLED
        )
        self.invite_btn.pack(side=tk.LEFT, padx=4)

        # Clocks
        clock_frame = tk.Frame(root)
        clock_frame.pack(pady=2)
        self.white_clock_var = tk.StringVar(value="White: --:--")
        self.black_clock_var = tk.StringVar(value="Black: --:--")
        tk.Label(clock_frame, textvariable=self.white_clock_var, font=("Courier", 12, "bold"), padx=12).pack(side=tk.LEFT)
        tk.Label(clock_frame, textvariable=self.black_clock_var, font=("Courier", 12, "bold"), padx=12).pack(side=tk.LEFT)

        # Status line
        self.status_var = tk.StringVar(value="Choose time & Host or Join to start.")
        tk.Label(root, textvariable=self.status_var, font=("Arial", 11, "bold"), pady=4).pack()

        # Action bar (Resign / Draw)
        action_frame = tk.Frame(root)
        action_frame.pack(pady=2)
        self.resign_btn = tk.Button(action_frame, text="Resign", command=self.resign_game, state=tk.DISABLED)
        self.resign_btn.pack(side=tk.LEFT, padx=6)
        self.draw_btn = tk.Button(action_frame, text="Offer Draw", command=self.offer_draw, state=tk.DISABLED)
        self.draw_btn.pack(side=tk.LEFT, padx=6)

        # Board canvas
        self.sq_size = 64
        self.canvas = tk.Canvas(root, width=self.sq_size * 8, height=self.sq_size * 8)
        self.canvas.pack(padx=10, pady=8)
        self.canvas.bind("<Button-1>", self.on_click)

        self.draw_board()
        self.update_clock_labels()
        self.root.after(100, self.tick_clock)
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)
        if join_invite:
            self.root.after(0, lambda: self.start_join(join_invite))

    def selected_minutes(self):
        val = self.time_var.get()
        if val == "10 min":
            return 10
        if val == "3 min":
            return 3
        return None

    def configure_clock(self, minutes):
        if minutes is None:
            self.timed_game = False
            self.white_time = None
            self.black_time = None
            self.last_tick = None
        else:
            self.timed_game = True
            secs = float(minutes * 60)
            self.white_time = secs
            self.black_time = secs
            self.last_tick = None
        self.update_clock_labels()

    def update_clock_labels(self):
        if not self.timed_game:
            self.white_clock_var.set("White: --:--")
            self.black_clock_var.set("Black: --:--")
        else:
            self.white_clock_var.set(f"White: {format_clock(self.white_time)}")
            self.black_clock_var.set(f"Black: {format_clock(self.black_time)}")

    def tick_clock(self):
        if not self.running:
            return
        if self.connected and not self.game_over and self.timed_game:
            import time
            now = time.monotonic()
            if self.last_tick is not None:
                elapsed = now - self.last_tick
                if self.white_turn:
                    self.white_time = max(0.0, self.white_time - elapsed)
                    if self.white_time <= 0.0:
                        self.end_game("Black wins on time!", broadcast=False)
                else:
                    self.black_time = max(0.0, self.black_time - elapsed)
                    if self.black_time <= 0.0:
                        self.end_game("White wins on time!", broadcast=False)
            self.last_tick = now
            self.update_clock_labels()
        else:
            self.last_tick = None

        self.root.after(100, self.tick_clock)

    def send_msg(self, payload: dict):
        target = self.conn if self.role == "host" else self.sock
        if not target:
            return
        try:
            data = (json.dumps(payload) + "\n").encode("utf-8")
            target.sendall(data)
        except OSError:
            self.status_var.set("Connection lost.")

    def on_connected(self, peer_desc: str):
        self.connected = True
        self.resign_btn.config(state=tk.NORMAL)
        self.draw_btn.config(state=tk.NORMAL)
        if self.role == "host":
            mins = self.selected_minutes()
            self.configure_clock(mins)
            self.send_msg({"type": "init", "minutes": mins})
            self.status_var.set(f"Connected to {peer_desc}! White's turn.")
        else:
            self.status_var.set("Connected! Waiting for White's move.")

    def start_host(self):
        port = simpledialog.askinteger("Host Port", "Port number:", initialvalue=DEFAULT_PORT, minvalue=1024, maxvalue=65535)
        if not port:
            return
        self.role = "host"
        self.my_white = True
        self.host_port = port
        self.host_btn.config(state=tk.DISABLED)
        self.join_btn.config(state=tk.DISABLED)
        self.time_menu.config(state=tk.DISABLED)
        self.invite_btn.config(state=tk.NORMAL)
        self.status_var.set(
            f"Hosting on port {port} ({self.time_var.get()})... Waiting for friend. "
            f"Forward TCP port {port} on your router for internet play."
        )

        def accept_thread():
            try:
                srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                srv.bind((HOST_BIND, port))
                srv.listen(1)
                self.sock = srv
                conn, addr = srv.accept()
                self.conn = conn
                self.root.after(0, lambda: self.on_connected(addr[0]))
                self.listen_loop(conn)
            except OSError as e:
                if self.running:
                    self.root.after(0, lambda error=str(e): self.status_var.set(f"Host error: {error}"))

        threading.Thread(target=accept_thread, daemon=True).start()

    def start_join(self, invite: tuple[str, int] | None = None):
        if invite is None:
            host_ip = simpledialog.askstring("Host Address", "Enter Host's local IP address or hostname:")
            if not host_ip:
                return
            port = simpledialog.askinteger(
                "Host Port", "Port number:", initialvalue=DEFAULT_PORT, minvalue=1024, maxvalue=65535
            )
            if not port:
                return
        else:
            host_ip, port = invite

        self.connect_to_host(host_ip.strip(), port)

    def connect_to_host(self, host_ip: str, port: int):
        self.role = "client"
        self.my_white = False
        self.host_btn.config(state=tk.DISABLED)
        self.join_btn.config(state=tk.DISABLED)
        self.time_menu.config(state=tk.DISABLED)
        self.status_var.set(f"Connecting to {host_ip}:{port}...")

        def connect_thread():
            try:
                cli = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                cli.connect((host_ip.strip(), port))
                self.sock = cli
                self.root.after(0, lambda: self.on_connected(host_ip.strip()))
                self.listen_loop(cli)
            except OSError as e:
                if self.running:
                    self.root.after(
                        0, lambda error=str(e): self.status_var.set(f"Connection failed: {error}")
                    )

        threading.Thread(target=connect_thread, daemon=True).start()

    def copy_invite_link(self):
        if self.role != "host" or not self.host_port:
            return
        host = simpledialog.askstring(
            "Share Invite",
            f"Enter the IP address or hostname your friend can reach.\n"
            f"For internet play, forward TCP port {self.host_port} on your router.",
        )
        if not host:
            return
        host = host.strip()
        if not host or any(char.isspace() for char in host) or "/" in host:
            messagebox.showerror("Invalid Host", "Enter a valid IP address or hostname.")
            return

        invite = "lan-chess://join?" + urlencode({"host": host, "port": self.host_port})
        self.root.clipboard_clear()
        self.root.clipboard_append(invite)
        self.status_var.set("Invite link copied. Share it with your opponent.")

    def listen_loop(self, peer_sock: socket.socket):
        buf = ""
        try:
            while self.running:
                chunk = peer_sock.recv(4096)
                if not chunk:
                    self.root.after(0, lambda: self.status_var.set("Opponent disconnected."))
                    break
                buf += chunk.decode("utf-8")
                while "\n" in buf:
                    line, buf = buf.split("\n", 1)
                    if line.strip():
                        msg = json.loads(line)
                        self.root.after(0, lambda m=msg: self.handle_remote_msg(m))
        except OSError:
            if self.running:
                self.root.after(0, lambda: self.status_var.set("Connection closed."))

    def handle_remote_msg(self, msg: dict):
        mtype = msg.get("type")
        if mtype == "init":
            self.configure_clock(msg.get("minutes"))
        elif mtype == "move":
            self.apply_move_state(msg["move"], broadcast=False)
        elif mtype == "resign":
            winner = "White" if not self.my_white else "Black"
            self.end_game(f"Opponent resigned. {winner} wins!", broadcast=False)
        elif mtype == "draw_offer":
            if self.game_over:
                return
            accept = messagebox.askyesno("Draw Offer", "Your opponent offers a draw. Do you accept?")
            self.send_msg({"type": "draw_response", "accept": bool(accept)})
            if accept:
                self.end_game("Game drawn by agreement.", broadcast=False)
        elif mtype == "draw_response":
            self.draw_btn.config(state=tk.NORMAL)
            if msg.get("accept"):
                self.end_game("Game drawn by agreement.", broadcast=False)
            else:
                messagebox.showinfo("Draw Declined", "Your opponent declined the draw offer.")

    def resign_game(self):
        if not self.connected or self.game_over:
            return
        if not messagebox.askyesno("Resign", "Are you sure you want to resign?"):
            return
        winner = "Black" if self.my_white else "White"
        self.send_msg({"type": "resign"})
        self.end_game(f"You resigned. {winner} wins.", broadcast=False)

    def offer_draw(self):
        if not self.connected or self.game_over:
            return
        self.draw_btn.config(state=tk.DISABLED)
        self.send_msg({"type": "draw_offer"})
        self.status_var.set("Draw offer sent... waiting for response.")

    def end_game(self, message: str, broadcast: bool = False):
        if self.game_over:
            return
        self.game_over = True
        self.selected = None
        self.legal_for_selected = []
        self.resign_btn.config(state=tk.DISABLED)
        self.draw_btn.config(state=tk.DISABLED)
        self.status_var.set(message)
        self.draw_board()
        messagebox.showinfo("Game Over", message)

    def update_castling_and_ep(self, move):
        fr, fc = move["from"]
        tr, tc = move["to"]
        piece = self.board[fr][fc]

        if piece == "K":
            self.castling["WK"] = False
            self.castling["WQ"] = False
        elif piece == "k":
            self.castling["BK"] = False
            self.castling["BQ"] = False
        elif piece == "R" and (fr, fc) == (7, 7):
            self.castling["WK"] = False
        elif piece == "R" and (fr, fc) == (7, 0):
            self.castling["WQ"] = False
        elif piece == "r" and (fr, fc) == (0, 7):
            self.castling["BK"] = False
        elif piece == "r" and (fr, fc) == (0, 0):
            self.castling["BQ"] = False

        if (tr, tc) == (7, 7):
            self.castling["WK"] = False
        elif (tr, tc) == (7, 0):
            self.castling["WQ"] = False
        elif (tr, tc) == (0, 7):
            self.castling["BK"] = False
        elif (tr, tc) == (0, 0):
            self.castling["BQ"] = False

        if piece.lower() == "p" and abs(tr - fr) == 2:
            self.en_passant = [(fr + tr) // 2, fc]
        else:
            self.en_passant = None

    def apply_move_state(self, move, broadcast: bool):
        self.update_castling_and_ep(move)
        self.board = apply_move_raw(self.board, move, self.en_passant)
        self.white_turn = not self.white_turn
        self.selected = None
        self.legal_for_selected = []
        self.last_tick = None

        if broadcast:
            self.send_msg({"type": "move", "move": move})

        next_legal = generate_legal_moves(self.board, self.white_turn, self.castling, self.en_passant)
        k_pos = find_king(self.board, self.white_turn)
        in_check = bool(k_pos and is_square_attacked(self.board, k_pos[0], k_pos[1], not self.white_turn))

        if not next_legal:
            if in_check:
                winner = "Black" if self.white_turn else "White"
                self.end_game(f"Checkmate! {winner} wins.")
            else:
                self.end_game("Stalemate! Draw.")
        else:
            turn_str = "White" if self.white_turn else "Black"
            your_turn = (self.white_turn == self.my_white)
            chk_str = " (Check!)" if in_check else ""
            self.status_var.set(f"{turn_str}'s turn{chk_str} - {'Your move' if your_turn else 'Waiting for opponent'}")

        self.draw_board()

    def display_coords(self, r: int, c: int):
        if self.my_white:
            return r, c
        return 7 - r, 7 - c

    def board_coords_from_click(self, x: int, y: int):
        dc = x // self.sq_size
        dr = y // self.sq_size
        if not in_bounds(dr, dc):
            return None
        if self.my_white:
            return dr, dc
        return 7 - dr, 7 - dc

    def on_click(self, event):
        if self.game_over or not self.connected:
            return
        if self.white_turn != self.my_white:
            return

        pos = self.board_coords_from_click(event.x, event.y)
        if not pos:
            return
        r, c = pos

        if self.selected:
            for m in self.legal_for_selected:
                if m["from"] == list(self.selected) and m["to"] == [r, c]:
                    self.apply_move_state(m, broadcast=True)
                    return

        piece = self.board[r][c]
        if piece and is_white(piece) == self.my_white:
            self.selected = (r, c)
            all_legal = generate_legal_moves(self.board, self.white_turn, self.castling, self.en_passant)
            self.legal_for_selected = [m for m in all_legal if m["from"] == [r, c]]
        else:
            self.selected = None
            self.legal_for_selected = []

        self.draw_board()

    def draw_solid_piece(self, x1: int, y1: int, piece: str):
        s = self.sq_size
        white = piece.isupper()
        fill = "#FFFDF7" if white else "#3B3835"
        outline = "#181818"
        w = 2

        def px(u: float) -> float:
            return x1 + u * s

        def py(v: float) -> float:
            return y1 + v * s

        kind = piece.lower()

        if kind == "p":
            # Solid pawn silhouette: base, stem, head
            self.canvas.create_polygon(
                px(0.24), py(0.84),
                px(0.76), py(0.84),
                px(0.68), py(0.72),
                px(0.58), py(0.54),
                px(0.42), py(0.54),
                px(0.32), py(0.72),
                fill=fill, outline=outline, width=w
            )
            self.canvas.create_oval(px(0.34), py(0.24), px(0.66), py(0.56), fill=fill, outline=outline, width=w)

        elif kind == "r":
            # Solid rook with crenellations
            self.canvas.create_polygon(
                px(0.22), py(0.84),
                px(0.78), py(0.84),
                px(0.74), py(0.74),
                px(0.66), py(0.70),
                px(0.66), py(0.36),
                px(0.76), py(0.36),
                px(0.76), py(0.18),
                px(0.64), py(0.18),
                px(0.64), py(0.26),
                px(0.56), py(0.26),
                px(0.56), py(0.18),
                px(0.44), py(0.18),
                px(0.44), py(0.26),
                px(0.36), py(0.26),
                px(0.36), py(0.18),
                px(0.24), py(0.18),
                px(0.24), py(0.36),
                px(0.34), py(0.36),
                px(0.34), py(0.70),
                px(0.26), py(0.74),
                fill=fill, outline=outline, width=w
            )

        elif kind == "n":
            # Solid knight head profile
            self.canvas.create_polygon(
                px(0.22), py(0.84),
                px(0.78), py(0.84),
                px(0.72), py(0.72),
                px(0.66), py(0.62),
                px(0.70), py(0.42),
                px(0.58), py(0.22),
                px(0.46), py(0.16),
                px(0.42), py(0.26),
                px(0.24), py(0.42),
                px(0.20), py(0.54),
                px(0.34), py(0.56),
                px(0.42), py(0.48),
                px(0.44), py(0.62),
                px(0.28), py(0.74),
                fill=fill, outline=outline, width=w
            )
            eye = outline if white else "#FFFDF7"
            self.canvas.create_oval(px(0.42), py(0.30), px(0.48), py(0.36), fill=eye, outline="")

        elif kind == "b":
            # Solid bishop mitre + finial
            self.canvas.create_polygon(
                px(0.22), py(0.84),
                px(0.78), py(0.84),
                px(0.70), py(0.72),
                px(0.58), py(0.62),
                px(0.70), py(0.46),
                px(0.60), py(0.26),
                px(0.50), py(0.18),
                px(0.40), py(0.26),
                px(0.30), py(0.46),
                px(0.42), py(0.62),
                px(0.30), py(0.72),
                fill=fill, outline=outline, width=w
            )
            self.canvas.create_oval(px(0.44), py(0.10), px(0.56), py(0.22), fill=fill, outline=outline, width=w)
            self.canvas.create_line(px(0.43), py(0.44), px(0.57), py(0.54), fill=outline, width=2)

        elif kind == "q":
            # Solid queen crown with 5 peaks
            self.canvas.create_polygon(
                px(0.20), py(0.84),
                px(0.80), py(0.84),
                px(0.74), py(0.72),
                px(0.84), py(0.32),
                px(0.66), py(0.52),
                px(0.58), py(0.24),
                px(0.50), py(0.48),
                px(0.42), py(0.24),
                px(0.34), py(0.52),
                px(0.16), py(0.32),
                px(0.26), py(0.72),
                fill=fill, outline=outline, width=w
            )
            for cx, cy in [(0.16, 0.28), (0.42, 0.20), (0.50, 0.16), (0.58, 0.20), (0.84, 0.28)]:
                self.canvas.create_oval(px(cx - 0.045), py(cy - 0.045), px(cx + 0.045), py(cy + 0.045), fill=fill, outline=outline, width=w)

        elif kind == "k":
            # Solid king body + cross
            self.canvas.create_polygon(
                px(0.20), py(0.84),
                px(0.80), py(0.84),
                px(0.72), py(0.72),
                px(0.68), py(0.38),
                px(0.54), py(0.32),
                px(0.46), py(0.32),
                px(0.32), py(0.38),
                px(0.28), py(0.72),
                fill=fill, outline=outline, width=w
            )
            # Cross on top
            self.canvas.create_rectangle(px(0.46), py(0.10), px(0.54), py(0.34), fill=fill, outline=outline, width=w)
            self.canvas.create_rectangle(px(0.38), py(0.16), px(0.62), py(0.24), fill=fill, outline=outline, width=w)

    def draw_board(self):
        self.canvas.delete("all")
        light_color = "#EBECD0"
        dark_color = "#779556"
        sel_color = "#F6F669"
        hint_color = "#4E4E4E"

        target_set = {(m["to"][0], m["to"][1]) for m in self.legal_for_selected}

        for r in range(8):
            for c in range(8):
                dr, dc = self.display_coords(r, c)
                x1, y1 = dc * self.sq_size, dr * self.sq_size
                x2, y2 = x1 + self.sq_size, y1 + self.sq_size

                fill = light_color if (r + c) % 2 == 0 else dark_color
                if self.selected == (r, c):
                    fill = sel_color
                self.canvas.create_rectangle(x1, y1, x2, y2, fill=fill, outline="")

                piece = self.board[r][c]
                if piece:
                    self.draw_solid_piece(x1, y1, piece)

                if (r, c) in target_set:
                    pad = self.sq_size // 3
                    self.canvas.create_oval(x1 + pad, y1 + pad, x2 - pad, y2 - pad, fill=hint_color, outline="")

    def on_close(self):
        self.running = False
        for s in (self.conn, self.sock):
            if s:
                try:
                    s.close()
                except OSError:
                    pass
        self.root.destroy()


if __name__ == "__main__":
    root = tk.Tk()
    join_invite = None
    if len(sys.argv) > 1:
        try:
            join_invite = parse_invite_link(sys.argv[1])
        except ValueError as error:
            messagebox.showerror("Invalid Invite Link", str(error))
    app = LanChessApp(root, join_invite=join_invite)
    root.mainloop()
