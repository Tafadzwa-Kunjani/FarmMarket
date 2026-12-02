
import math
import sqlite3
import tkinter as tk
from datetime import datetime
from tkinter import filedialog, messagebox, ttk

# ----------------------------------------------------------------------
# 1. SETTINGS AND COLOURS
# ----------------------------------------------------------------------
DB_FILE = "farmmarket.db"
CURRENCY = "$"

FOREST = "#1f3d2b"      # dark forest green
FOREST_DARK = "#16301f"
GRASS = "#4c8c2b"       # natural grass green
GRASS_LIGHT = "#cfe8b5"  # highlight for the best price
BROWN = "#6b4423"       # earthy brown
CREAM = "#f5efdc"       # page background
BEIGE = "#e8dcc0"
WHITE = "#fffdf5"
GOLD = "#d4a72c"        # accent
RED = "#9c3b24"         # barn red / warnings
TEXT = "#2b2b22"

FONT = "Segoe UI"


# ----------------------------------------------------------------------
# 2. DATABASE FUNCTIONS (SQLite)
# ----------------------------------------------------------------------
def run_query(sql, params=()):
    """Run a SELECT statement and return all rows."""
    conn = sqlite3.connect(DB_FILE)
    try:
        return conn.execute(sql, params).fetchall()
    finally:
        conn.close()


def run_write(sql, params=()):
    """Run INSERT / UPDATE / DELETE and save the change."""
    conn = sqlite3.connect(DB_FILE)
    try:
        conn.execute("PRAGMA foreign_keys = ON")
        cursor = conn.execute(sql, params)
        conn.commit()
        return cursor.lastrowid
    finally:
        conn.close()


def init_database():
    """Create the tables (if missing) and add sample data on first run."""
    conn = sqlite3.connect(DB_FILE)
    try:
        conn.execute("PRAGMA foreign_keys = ON")
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS crops (
                id   INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL UNIQUE
            );
            CREATE TABLE IF NOT EXISTS markets (
                id             INTEGER PRIMARY KEY AUTOINCREMENT,
                name           TEXT NOT NULL UNIQUE,
                transport_cost REAL NOT NULL DEFAULT 0
            );
            CREATE TABLE IF NOT EXISTS prices (
                id        INTEGER PRIMARY KEY AUTOINCREMENT,
                crop_id   INTEGER NOT NULL REFERENCES crops(id)   ON DELETE CASCADE,
                market_id INTEGER NOT NULL REFERENCES markets(id) ON DELETE CASCADE,
                price     REAL NOT NULL,
                UNIQUE (crop_id, market_id)
            );
            CREATE TABLE IF NOT EXISTS estimates (
                id         INTEGER PRIMARY KEY AUTOINCREMENT,
                created_at TEXT NOT NULL,
                crop       TEXT NOT NULL,
                market     TEXT NOT NULL,
                quantity   REAL NOT NULL,
                price      REAL NOT NULL,
                transport  REAL NOT NULL,
                input_cost REAL NOT NULL,
                revenue    REAL NOT NULL,
                expenses   REAL NOT NULL,
                net_profit REAL NOT NULL
            );
            """
        )
        conn.commit()

        # Sample data only when the database is brand new
        if conn.execute("SELECT COUNT(*) FROM crops").fetchone()[0] == 0:
            crops = ["Maize", "Wheat", "Tomatoes", "Potatoes", "Soybeans", "Onions"]
            markets = [("Central Market", 120.0), ("Riverside Market", 80.0),
                       ("Hillside Co-op", 200.0), ("Harbour Exchange", 260.0)]
            conn.executemany("INSERT INTO crops (name) VALUES (?)", [(c,) for c in crops])
            conn.executemany("INSERT INTO markets (name, transport_cost) VALUES (?, ?)", markets)
            sample_prices = {
                "Maize":    [0.42, 0.38, 0.45, 0.50],
                "Wheat":    [0.55, 0.52, 0.58, 0.61],
                "Tomatoes": [0.90, 0.85, 0.80, 1.05],
                "Potatoes": [0.35, 0.40, 0.33, 0.44],
                "Soybeans": [0.70, 0.66, 0.74, 0.79],
                "Onions":   [0.48, 0.55, 0.50, 0.46],
            }
            for crop_id, crop in enumerate(crops, start=1):
                for market_id, price in enumerate(sample_prices[crop], start=1):
                    conn.execute(
                        "INSERT INTO prices (crop_id, market_id, price) VALUES (?, ?, ?)",
                        (crop_id, market_id, price),
                    )
            conn.commit()
    finally:
        conn.close()


def get_crops():
    """Return a list of (id, name)."""
    return run_query("SELECT id, name FROM crops ORDER BY name")


def get_markets():
    """Return a list of (id, name, transport_cost)."""
    return run_query("SELECT id, name, transport_cost FROM markets ORDER BY name")


def get_prices_for_crop(crop_name):
    """Return a list of dictionaries: one per market that buys this crop."""
    rows = run_query(
        """SELECT m.name, p.price, m.transport_cost
           FROM prices p
           JOIN crops   c ON c.id = p.crop_id
           JOIN markets m ON m.id = p.market_id
           WHERE c.name = ?""",
        (crop_name,),
    )
    return [{"market": r[0], "price": r[1], "transport": r[2]} for r in rows]


# ----------------------------------------------------------------------
# 3. BUSINESS LOGIC AND VALIDATION
# ----------------------------------------------------------------------
def read_number(text, label, allow_zero=True):
    """Convert text to a safe positive number or raise ValueError with a clear message."""
    text = text.strip().replace(",", "")
    if text == "":
        raise ValueError(f"{label} cannot be empty.")
    try:
        value = float(text)
    except ValueError:
        raise ValueError(f"{label} must be a number (for example 250 or 12.5).")
    if not math.isfinite(value):
        raise ValueError(f"{label} must be a real number.")
    if value < 0:
        raise ValueError(f"{label} cannot be negative.")
    if value == 0 and not allow_zero:
        raise ValueError(f"{label} must be greater than zero.")
    return value


def read_name(text, label):
    """Validate a crop or market name."""
    text = " ".join(text.split())
    if text == "":
        raise ValueError(f"{label} cannot be empty.")
    if len(text) > 40:
        raise ValueError(f"{label} must be 40 characters or fewer.")
    return text.title()


def calculate_profit(quantity, price, transport, input_costs):
    """Gross Revenue = Quantity x Price; Expenses = Transport + Inputs; Net = Revenue - Expenses."""
    revenue = quantity * price
    expenses = transport + input_costs
    return revenue, expenses, revenue - expenses


def money(value):
    sign = "-" if value < 0 else ""
    return f"{sign}{CURRENCY}{abs(value):,.2f}"


# ----------------------------------------------------------------------
# 4. DRAWING HELPERS (agricultural illustrations on a Canvas)
# ----------------------------------------------------------------------
def draw_barn(c, x, y, s=1.0):
    """Red barn. (x, y) = bottom-left corner."""
    w, h = 90 * s, 55 * s
    c.create_rectangle(x, y - h, x + w, y, fill="#9c3b24", outline="#5e2314", width=2)
    c.create_polygon(x - 6 * s, y - h, x + w / 2, y - h - 38 * s, x + w + 6 * s, y - h,
                     fill="#5b3a21", outline="#3a2414", width=2)
    c.create_rectangle(x + w * 0.35, y - h * 0.62, x + w * 0.65, y, fill="#6b2c1a", outline=CREAM, width=2)
    c.create_line(x + w * 0.35, y - h * 0.62, x + w * 0.65, y, fill=CREAM, width=2)
    c.create_line(x + w * 0.65, y - h * 0.62, x + w * 0.35, y, fill=CREAM, width=2)
    c.create_oval(x + w / 2 - 6 * s, y - h - 22 * s, x + w / 2 + 6 * s, y - h - 10 * s, fill=CREAM, outline="")
    # silo
    c.create_rectangle(x + w + 8 * s, y - h - 10 * s, x + w + 30 * s, y, fill="#c9c0a3", outline="#8d8566")
    c.create_arc(x + w + 8 * s, y - h - 24 * s, x + w + 30 * s, y - h + 4 * s, start=0, extent=180,
                 fill="#8d8566", outline="#8d8566")


def draw_tractor(c, x, y, s=1.0):
    """Green tractor. (x, y) = ground level under the rear wheel."""
    c.create_rectangle(x + 38 * s, y - 38 * s, x + 88 * s, y - 20 * s, fill=GRASS, outline=FOREST, width=2)   # hood
    c.create_rectangle(x + 8 * s, y - 62 * s, x + 46 * s, y - 22 * s, fill=GOLD, outline=BROWN, width=2)      # cab
    c.create_rectangle(x + 14 * s, y - 56 * s, x + 40 * s, y - 36 * s, fill="#bfe3ef", outline=BROWN)         # window
    c.create_rectangle(x + 78 * s, y - 52 * s, x + 82 * s, y - 38 * s, fill="#333", outline="")               # exhaust
    c.create_oval(x - 6 * s, y - 40 * s, x + 34 * s, y, fill="#222", outline="#000", width=2)                 # rear wheel
    c.create_oval(x + 4 * s, y - 30 * s, x + 24 * s, y - 10 * s, fill=GOLD, outline="")
    c.create_oval(x + 56 * s, y - 24 * s, x + 84 * s, y, fill="#222", outline="#000", width=2)                # front wheel
    c.create_oval(x + 63 * s, y - 17 * s, x + 77 * s, y - 7 * s, fill=GOLD, outline="")


def draw_wheat(c, x, y, h=40, colour=GOLD):
    """A single wheat stalk."""
    c.create_line(x, y, x, y - h, fill=colour, width=2)
    for i in range(4):
        yy = y - h + i * 7
        c.create_oval(x - 6, yy, x, yy + 9, fill=colour, outline="")
        c.create_oval(x, yy + 3, x + 6, yy + 12, fill=colour, outline="")


def draw_field_rows(c, width, top, bottom, base_colour=GRASS, row_colour="#3b7020"):
    """Crop rows fanning out from the horizon."""
    c.create_rectangle(0, top, width, bottom, fill=base_colour, outline="")
    centre = width / 2
    for x in range(-int(width), int(width * 2), 36):
        c.create_line(x, bottom, centre + (x - centre) * 0.35, top, fill=row_colour, width=2)


# ----------------------------------------------------------------------
# 5. MAIN APPLICATION
# ----------------------------------------------------------------------
class FarmMarketApp(tk.Tk):
    HEADER_HEIGHT = 130

    def __init__(self):
        super().__init__()
        self.title("FarmMarket - Crop Price Comparison and Profit Estimator")
        self.geometry("1180x760")
        self.minsize(1000, 680)
        self.configure(bg=CREAM)

        self.last_estimate = None    # result of the Profit Estimator page
        self.last_best = None        # result of the Most Profitable Market page

        self.setup_styles()
        self.build_layout()
        self.show_page("Dashboard")

    # ------------------------------------------------------------ styles
    def setup_styles(self):
        style = ttk.Style(self)
        style.theme_use("clam")
        style.configure("Treeview", background=WHITE, fieldbackground=WHITE, foreground=TEXT,
                        rowheight=28, font=(FONT, 10), bordercolor=BEIGE)
        style.configure("Treeview.Heading", background=FOREST, foreground=CREAM,
                        font=(FONT, 10, "bold"), relief="flat", padding=6)
        style.map("Treeview.Heading", background=[("active", GRASS)])
        style.map("Treeview", background=[("selected", GOLD)], foreground=[("selected", TEXT)])
        style.configure("TCombobox", padding=4, font=(FONT, 10))
        style.configure("Vertical.TScrollbar", background=BEIGE, troughcolor=CREAM)

    # ------------------------------------------------------------ layout
    def build_layout(self):
        # Header illustration
        self.header = tk.Canvas(self, height=self.HEADER_HEIGHT, highlightthickness=0, bg=FOREST)
        self.header.pack(fill="x")
        self.header.bind("<Configure>", self.draw_header)

        body = tk.Frame(self, bg=CREAM)
        body.pack(fill="both", expand=True)

        # Sidebar
        self.sidebar = tk.Frame(body, bg=FOREST, width=220)
        self.sidebar.pack(side="left", fill="y")
        self.sidebar.pack_propagate(False)

        tk.Label(self.sidebar, text="FARM MANAGER", bg=FOREST, fg=GOLD,
                 font=(FONT, 10, "bold")).pack(pady=(18, 8))

        self.nav_buttons = {}
        nav_items = [
            ("Dashboard", "\U0001F3E0  Dashboard"),
            ("Crops", "\U0001F33E  Crop Management"),
            ("Prices", "\U0001F4B0  Market Prices"),
            ("Profit", "\U0001F9EE  Profit Estimator"),
            ("Best", "\U0001F3C6  Best Market"),
            ("Records", "\U0001F4CB  Records & Reports"),
        ]
        for key, label in nav_items:
            btn = tk.Button(self.sidebar, text=label, anchor="w", padx=18, pady=10,
                            bg=FOREST, fg=CREAM, activebackground=GRASS, activeforeground=WHITE,
                            relief="flat", bd=0, cursor="hand2", font=(FONT, 11),
                            command=lambda k=key: self.show_page(k))
            btn.pack(fill="x", padx=8, pady=2)
            self.nav_buttons[key] = btn

        tk.Button(self.sidebar, text="\u23FB  Exit", anchor="w", padx=18, pady=10,
                  bg=BROWN, fg=CREAM, activebackground=RED, activeforeground=WHITE,
                  relief="flat", bd=0, cursor="hand2", font=(FONT, 11),
                  command=self.on_exit).pack(side="bottom", fill="x", padx=8, pady=14)

        # Decorative field at the bottom of the sidebar
        deco = tk.Canvas(self.sidebar, width=220, height=90, bg=FOREST, highlightthickness=0)
        deco.pack(side="bottom", fill="x")
        draw_field_rows(deco, 220, 40, 90, base_colour=GRASS, row_colour="#3b7020")
        for i in range(6):
            draw_wheat(deco, 25 + i * 34, 85, 38 + (i % 2) * 8)

        # Content area (pages stacked on top of each other)
        self.container = tk.Frame(body, bg=CREAM)
        self.container.pack(side="left", fill="both", expand=True, padx=18, pady=14)
        self.container.grid_rowconfigure(0, weight=1)
        self.container.grid_columnconfigure(0, weight=1)

        self.pages = {}
        builders = {
            "Dashboard": self.build_dashboard,
            "Crops": self.build_crops_page,
            "Prices": self.build_prices_page,
            "Profit": self.build_profit_page,
            "Best": self.build_best_page,
            "Records": self.build_records_page,
        }
        for name, builder in builders.items():
            frame = tk.Frame(self.container, bg=CREAM)
            frame.grid(row=0, column=0, sticky="nsew")
            self.pages[name] = frame
            builder(frame)

        # Status bar
        self.status = tk.Label(self, text="Ready", anchor="w", bg=BROWN, fg=CREAM,
                               font=(FONT, 9), padx=12, pady=4)
        self.status.pack(side="bottom", fill="x")

    def draw_header(self, event=None):
        c = self.header
        c.delete("all")
        w = max(c.winfo_width(), 900)
        h = self.HEADER_HEIGHT

        # sky + hills + field
        c.create_rectangle(0, 0, w, h, fill="#cfe6d0", outline="")
        c.create_rectangle(0, 0, w, 45, fill="#e9f3dc", outline="")
        c.create_oval(w - 150, 14, w - 100, 64, fill=GOLD, outline="#f2d77a", width=4)       # sun
        c.create_oval(w - 520, -20, w - 120, 90, fill="#7fae5a", outline="")                  # hills
        c.create_oval(w - 300, 10, w + 100, 110, fill="#6a9c48", outline="")
        draw_field_rows(c, w, 88, h, base_colour=GRASS, row_colour="#3b7020")

        # scene objects
        draw_barn(c, w - 330, 100, 0.95)
        draw_tractor(c, w - 175, 124, 0.9)
        for i in range(7):
            draw_wheat(c, w - 560 + i * 26, h - 4, 30, GOLD)

        # title panel on the left
        c.create_rectangle(0, 0, 470, h, fill=FOREST, outline="")
        c.create_polygon(470, 0, 500, 0, 470, h, fill=FOREST, outline="")
        c.create_rectangle(0, h - 5, w, h, fill=GOLD, outline="")
        c.create_text(26, 44, anchor="w", text="\U0001F33E FarmMarket", fill=GOLD,
                      font=("Georgia", 30, "bold"))
        c.create_text(28, 84, anchor="w", text="Crop Price Comparison & Profit Estimator",
                      fill=CREAM, font=(FONT, 12))
        c.create_text(28, 106, anchor="w", text="Agricultural management dashboard",
                      fill="#a9c79a", font=(FONT, 9, "italic"))

    def show_page(self, name):
        self.pages[name].tkraise()
        for key, btn in self.nav_buttons.items():
            if key == name:
                btn.configure(bg=GRASS, fg=WHITE)
            else:
                btn.configure(bg=FOREST, fg=CREAM)
        refresh = getattr(self, f"refresh_{name.lower()}", None)
        if refresh:
            refresh()

    def set_status(self, text):
        self.status.configure(text=text)

    def on_exit(self):
        if messagebox.askyesno("Exit FarmMarket", "Do you want to close FarmMarket?"):
            self.destroy()

    # ------------------------------------------------------ small widgets
    def page_title(self, parent, title, subtitle=""):
        tk.Label(parent, text=title, bg=CREAM, fg=FOREST, font=("Georgia", 20, "bold")).pack(anchor="w")
        if subtitle:
            tk.Label(parent, text=subtitle, bg=CREAM, fg=BROWN, font=(FONT, 10)).pack(anchor="w", pady=(0, 8))

    def make_button(self, parent, text, command, colour=GRASS):
        return tk.Button(parent, text=text, command=command, bg=colour, fg=WHITE,
                         activebackground=FOREST, activeforeground=WHITE, relief="flat", bd=0,
                         padx=14, pady=7, cursor="hand2", font=(FONT, 10, "bold"))

    def make_panel(self, parent, title):
        frame = tk.LabelFrame(parent, text=f"  {title}  ", bg=WHITE, fg=BROWN,
                              font=(FONT, 10, "bold"), bd=1, relief="solid", padx=10, pady=8)
        return frame

    def make_entry(self, parent):
        return tk.Entry(parent, font=(FONT, 11), relief="solid", bd=1, bg=WHITE, fg=TEXT,
                        insertbackground=TEXT)

    def make_tree(self, parent, columns, widths, height=8):
        """columns: list of (id, heading). Returns a Treeview with a scrollbar."""
        holder = tk.Frame(parent, bg=CREAM)
        ids = [c[0] for c in columns]
        tree = ttk.Treeview(holder, columns=ids, show="headings", height=height)
        for (col_id, heading), width in zip(columns, widths):
            tree.heading(col_id, text=heading)
            tree.column(col_id, width=width, anchor="w" if col_id in ("crop", "market", "name", "date") else "e")
        scrollbar = ttk.Scrollbar(holder, orient="vertical", command=tree.yview)
        tree.configure(yscrollcommand=scrollbar.set)
        tree.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        tree.tag_configure("best", background=GRASS_LIGHT, foreground=FOREST, font=(FONT, 10, "bold"))
        tree.tag_configure("loss", foreground=RED)
        tree.tag_configure("odd", background="#faf6e8")
        return holder, tree

    @staticmethod
    def clear_tree(tree):
        for item in tree.get_children():
            tree.delete(item)

    # ============================================================ DASHBOARD
    def build_dashboard(self, page):
        self.page_title(page, "Farm Dashboard", "Overview of your crops, markets and estimated earnings")

        cards_frame = tk.Frame(page, bg=CREAM)
        cards_frame.pack(fill="x")
        self.card_values = {}
        cards = [
            ("crops", "\U0001F33D", "Total Crops Available", GRASS),
            ("markets", "\U0001F3EA", "Number of Markets", BROWN),
            ("top_price", "\U0001F4B5", "Highest Crop Price", GOLD),
            ("revenue", "\U0001F4C8", "Estimated Total Revenue", FOREST),
            ("profit", "\U0001F69C", "Estimated Net Profit", GRASS),
            ("best_market", "\U0001F3C6", "Most Profitable Market", BROWN),
        ]
        for index, (key, icon, caption, colour) in enumerate(cards):
            card = tk.Frame(cards_frame, bg=WHITE, highlightbackground=BEIGE, highlightthickness=1)
            card.grid(row=index // 3, column=index % 3, sticky="nsew", padx=6, pady=6)
            cards_frame.grid_columnconfigure(index % 3, weight=1, uniform="cards")
            tk.Frame(card, bg=colour, width=8).pack(side="left", fill="y")
            tk.Label(card, text=icon, bg=WHITE, font=(FONT, 26)).pack(side="left", padx=(12, 6), pady=10)
            text_box = tk.Frame(card, bg=WHITE)
            text_box.pack(side="left", fill="both", expand=True, pady=10)
            value = tk.Label(text_box, text="-", bg=WHITE, fg=FOREST, font=(FONT, 16, "bold"), anchor="w")
            value.pack(anchor="w")
            tk.Label(text_box, text=caption, bg=WHITE, fg=BROWN, font=(FONT, 9), anchor="w").pack(anchor="w")
            self.card_values[key] = value

        tk.Label(page, text="Current Crop Prices", bg=CREAM, fg=FOREST,
                 font=(FONT, 13, "bold")).pack(anchor="w", pady=(14, 4))
        holder, self.dash_tree = self.make_tree(
            page,
            [("crop", "Crop"), ("best_market", "Best Market"), ("best_price", f"Best Price ({CURRENCY}/kg)"),
             ("lowest", f"Lowest ({CURRENCY}/kg)"), ("markets", "Markets Listed")],
            [180, 220, 150, 130, 120], height=9)
        holder.pack(fill="both", expand=True)

    def refresh_dashboard(self):
        try:
            crops = get_crops()
            markets = get_markets()
            self.card_values["crops"].configure(text=str(len(crops)))
            self.card_values["markets"].configure(text=str(len(markets)))

            self.clear_tree(self.dash_tree)
            overall_best = 0.0
            for _, crop_name in crops:
                options = get_prices_for_crop(crop_name)
                if options:
                    best = max(options, key=lambda o: o["price"])
                    lowest = min(o["price"] for o in options)
                    overall_best = max(overall_best, best["price"])
                    self.dash_tree.insert("", "end", values=(
                        crop_name, best["market"], f"{best['price']:.2f}", f"{lowest:.2f}", len(options)))
                else:
                    self.dash_tree.insert("", "end", values=(crop_name, "No prices yet", "-", "-", 0))
            self.card_values["top_price"].configure(text=f"{CURRENCY}{overall_best:.2f}/kg")

            totals = run_query("SELECT COALESCE(SUM(revenue),0), COALESCE(SUM(net_profit),0) FROM estimates")[0]
            self.card_values["revenue"].configure(text=money(totals[0]))
            self.card_values["profit"].configure(text=money(totals[1]))

            best_record = run_query("SELECT market FROM estimates ORDER BY net_profit DESC LIMIT 1")
            if best_record:
                self.card_values["best_market"].configure(text=best_record[0][0])
            else:
                by_price = run_query(
                    """SELECT m.name FROM prices p JOIN markets m ON m.id = p.market_id
                       GROUP BY m.id ORDER BY AVG(p.price) DESC LIMIT 1""")
                self.card_values["best_market"].configure(text=by_price[0][0] if by_price else "-")
            self.set_status("Dashboard updated.")
        except sqlite3.Error as error:
            messagebox.showerror("Database error", f"Could not load the dashboard:\n{error}")

    # ============================================================ CROP MANAGEMENT
    def build_crops_page(self, page):
        self.page_title(page, "Crop Management", "Add crops and markets, and record the price each market pays")

        forms = tk.Frame(page, bg=CREAM)
        forms.pack(fill="x")
        for col in range(3):
            forms.grid_columnconfigure(col, weight=1, uniform="forms")

        # --- Add crop
        crop_panel = self.make_panel(forms, "Add Crop")
        crop_panel.grid(row=0, column=0, sticky="nsew", padx=(0, 6))
        tk.Label(crop_panel, text="Crop name", bg=WHITE, fg=TEXT, font=(FONT, 10)).pack(anchor="w")
        self.new_crop_entry = self.make_entry(crop_panel)
        self.new_crop_entry.pack(fill="x", pady=(2, 8))
        self.make_button(crop_panel, "Add Crop", self.add_crop).pack(anchor="w")

        # --- Add market
        market_panel = self.make_panel(forms, "Add Market")
        market_panel.grid(row=0, column=1, sticky="nsew", padx=6)
        tk.Label(market_panel, text="Market name", bg=WHITE, fg=TEXT, font=(FONT, 10)).pack(anchor="w")
        self.new_market_entry = self.make_entry(market_panel)
        self.new_market_entry.pack(fill="x", pady=(2, 4))
        tk.Label(market_panel, text=f"Transport cost per trip ({CURRENCY})", bg=WHITE, fg=TEXT,
                 font=(FONT, 10)).pack(anchor="w")
        self.new_market_transport = self.make_entry(market_panel)
        self.new_market_transport.pack(fill="x", pady=(2, 8))
        self.make_button(market_panel, "Add Market", self.add_market, BROWN).pack(anchor="w")

        # --- Set price
        price_panel = self.make_panel(forms, "Set / Update Price")
        price_panel.grid(row=0, column=2, sticky="nsew", padx=(6, 0))
        tk.Label(price_panel, text="Crop", bg=WHITE, fg=TEXT, font=(FONT, 10)).grid(row=0, column=0, sticky="w")
        self.price_crop_combo = ttk.Combobox(price_panel, state="readonly", width=16)
        self.price_crop_combo.grid(row=0, column=1, padx=6, pady=2, sticky="ew")
        tk.Label(price_panel, text="Market", bg=WHITE, fg=TEXT, font=(FONT, 10)).grid(row=1, column=0, sticky="w")
        self.price_market_combo = ttk.Combobox(price_panel, state="readonly", width=16)
        self.price_market_combo.grid(row=1, column=1, padx=6, pady=2, sticky="ew")
        tk.Label(price_panel, text=f"Price ({CURRENCY}/kg)", bg=WHITE, fg=TEXT,
                 font=(FONT, 10)).grid(row=2, column=0, sticky="w")
        self.price_entry = self.make_entry(price_panel)
        self.price_entry.grid(row=2, column=1, padx=6, pady=2, sticky="ew")
        self.make_button(price_panel, "Save Price", self.save_price).grid(row=3, column=1, sticky="w", padx=6, pady=(6, 0))
        price_panel.grid_columnconfigure(1, weight=1)

        # --- Lists
        lists = tk.Frame(page, bg=CREAM)
        lists.pack(fill="both", expand=True, pady=(12, 0))
        lists.grid_columnconfigure(0, weight=1, uniform="lists")
        lists.grid_columnconfigure(1, weight=1, uniform="lists")
        lists.grid_rowconfigure(1, weight=1)

        tk.Label(lists, text="Crops", bg=CREAM, fg=FOREST, font=(FONT, 12, "bold")).grid(row=0, column=0, sticky="w")
        tk.Label(lists, text="Markets", bg=CREAM, fg=FOREST, font=(FONT, 12, "bold")).grid(row=0, column=1, sticky="w", padx=(8, 0))

        holder, self.crops_tree = self.make_tree(
            lists, [("name", "Crop"), ("prices", "Prices Recorded")], [200, 130], height=8)
        holder.grid(row=1, column=0, sticky="nsew", padx=(0, 8))
        holder, self.markets_tree = self.make_tree(
            lists, [("name", "Market"), ("transport", f"Transport ({CURRENCY})")], [200, 130], height=8)
        holder.grid(row=1, column=1, sticky="nsew", padx=(8, 0))

        self.make_button(lists, "Delete Selected Crop", self.delete_crop, RED).grid(row=2, column=0, sticky="w", pady=8)
        self.make_button(lists, "Delete Selected Market", self.delete_market, RED).grid(row=2, column=1, sticky="w", pady=8, padx=(8, 0))

    def refresh_crops(self):
        try:
            self.clear_tree(self.crops_tree)
            for crop_id, name in get_crops():
                count = run_query("SELECT COUNT(*) FROM prices WHERE crop_id = ?", (crop_id,))[0][0]
                self.crops_tree.insert("", "end", values=(name, count))
            self.clear_tree(self.markets_tree)
            for _, name, transport in get_markets():
                self.markets_tree.insert("", "end", values=(name, f"{transport:,.2f}"))
        except sqlite3.Error as error:
            messagebox.showerror("Database error", str(error))
        self.refresh_combos()

    def refresh_combos(self):
        """Update every drop-down list so new crops/markets appear straight away."""
        crop_names = [c[1] for c in get_crops()]
        market_names = [m[1] for m in get_markets()]
        for combo in (self.price_crop_combo, self.prices_crop_combo, self.profit_crop_combo, self.best_crop_combo):
            combo["values"] = crop_names
            if combo.get() not in crop_names:
                combo.set("")
        for combo in (self.price_market_combo, self.profit_market_combo):
            combo["values"] = market_names
            if combo.get() not in market_names:
                combo.set("")

    def add_crop(self):
        try:
            name = read_name(self.new_crop_entry.get(), "Crop name")
            run_write("INSERT INTO crops (name) VALUES (?)", (name,))
            self.new_crop_entry.delete(0, "end")
            self.set_status(f"Crop '{name}' added.")
            self.refresh_crops()
        except ValueError as error:
            messagebox.showwarning("Invalid input", str(error))
        except sqlite3.IntegrityError:
            messagebox.showwarning("Duplicate crop", "That crop already exists.")
        except sqlite3.Error as error:
            messagebox.showerror("Database error", str(error))

    def add_market(self):
        try:
            name = read_name(self.new_market_entry.get(), "Market name")
            transport = read_number(self.new_market_transport.get(), "Transport cost")
            run_write("INSERT INTO markets (name, transport_cost) VALUES (?, ?)", (name, transport))
            self.new_market_entry.delete(0, "end")
            self.new_market_transport.delete(0, "end")
            self.set_status(f"Market '{name}' added.")
            self.refresh_crops()
        except ValueError as error:
            messagebox.showwarning("Invalid input", str(error))
        except sqlite3.IntegrityError:
            messagebox.showwarning("Duplicate market", "That market already exists.")
        except sqlite3.Error as error:
            messagebox.showerror("Database error", str(error))

    def save_price(self):
        try:
            crop = self.price_crop_combo.get()
            market = self.price_market_combo.get()
            if not crop or not market:
                raise ValueError("Please choose both a crop and a market.")
            price = read_number(self.price_entry.get(), "Price", allow_zero=False)
            run_write(
                """INSERT INTO prices (crop_id, market_id, price)
                   VALUES ((SELECT id FROM crops WHERE name = ?), (SELECT id FROM markets WHERE name = ?), ?)
                   ON CONFLICT(crop_id, market_id) DO UPDATE SET price = excluded.price""",
                (crop, market, price))
            self.price_entry.delete(0, "end")
            self.set_status(f"Price saved: {crop} at {market} = {CURRENCY}{price:.2f}/kg")
            self.refresh_crops()
        except ValueError as error:
            messagebox.showwarning("Invalid input", str(error))
        except sqlite3.Error as error:
            messagebox.showerror("Database error", str(error))

    def delete_crop(self):
        selected = self.crops_tree.selection()
        if not selected:
            messagebox.showinfo("Select a crop", "Click a crop in the list first.")
            return
        name = self.crops_tree.item(selected[0])["values"][0]
        if messagebox.askyesno("Delete crop", f"Delete '{name}' and all of its prices?"):
            try:
                run_write("DELETE FROM crops WHERE name = ?", (str(name),))
                self.set_status(f"Crop '{name}' deleted.")
                self.refresh_crops()
            except sqlite3.Error as error:
                messagebox.showerror("Database error", str(error))

    def delete_market(self):
        selected = self.markets_tree.selection()
        if not selected:
            messagebox.showinfo("Select a market", "Click a market in the list first.")
            return
        name = self.markets_tree.item(selected[0])["values"][0]
        if messagebox.askyesno("Delete market", f"Delete '{name}' and all of its prices?"):
            try:
                run_write("DELETE FROM markets WHERE name = ?", (str(name),))
                self.set_status(f"Market '{name}' deleted.")
                self.refresh_crops()
            except sqlite3.Error as error:
                messagebox.showerror("Database error", str(error))

    # ============================================================ MARKET PRICES
    def build_prices_page(self, page):
        self.page_title(page, "Market Price Comparison", "Select a crop to compare what each market pays")

        controls = tk.Frame(page, bg=CREAM)
        controls.pack(fill="x", pady=(0, 8))
        tk.Label(controls, text="Crop:", bg=CREAM, fg=TEXT, font=(FONT, 11)).pack(side="left")
        self.prices_crop_combo = ttk.Combobox(controls, state="readonly", width=20)
        self.prices_crop_combo.pack(side="left", padx=(6, 18))
        self.prices_crop_combo.bind("<<ComboboxSelected>>", lambda e: self.show_price_table())

        tk.Label(controls, text="Sort by:", bg=CREAM, fg=TEXT, font=(FONT, 11)).pack(side="left")
        self.sort_combo = ttk.Combobox(controls, state="readonly", width=22,
                                       values=["Price: High to Low", "Price: Low to High", "Market Name (A-Z)"])
        self.sort_combo.set("Price: High to Low")
        self.sort_combo.pack(side="left", padx=6)
        self.sort_combo.bind("<<ComboboxSelected>>", lambda e: self.show_price_table())

        self.best_banner = tk.Label(page, text="Choose a crop to see its market prices.", bg=GRASS_LIGHT,
                                    fg=FOREST, font=(FONT, 12, "bold"), anchor="w", padx=14, pady=10)
        self.best_banner.pack(fill="x", pady=(0, 8))

        holder, self.prices_tree = self.make_tree(
            page,
            [("rank", "Rank"), ("market", "Market"), ("price", f"Price ({CURRENCY}/kg)"),
             ("transport", f"Transport ({CURRENCY})"), ("diff", "Difference vs Best")],
            [70, 260, 140, 140, 160], height=12)
        holder.pack(fill="both", expand=True)
        tk.Label(page, text="Green row = highest selling price.", bg=CREAM, fg=BROWN,
                 font=(FONT, 9, "italic")).pack(anchor="w", pady=4)

    def refresh_prices(self):
        self.refresh_combos()
        self.show_price_table()

    def show_price_table(self):
        self.clear_tree(self.prices_tree)
        crop = self.prices_crop_combo.get()
        if not crop:
            self.best_banner.configure(text="Choose a crop to see its market prices.")
            return
        try:
            options = get_prices_for_crop(crop)
        except sqlite3.Error as error:
            messagebox.showerror("Database error", str(error))
            return
        if not options:
            self.best_banner.configure(text=f"No prices recorded for {crop} yet. Add some in Crop Management.")
            return

        best = max(options, key=lambda o: o["price"])
        self.best_banner.configure(
            text=f"\U0001F3C6 Best selling price for {crop}: {CURRENCY}{best['price']:.2f}/kg at {best['market']}")

        sort_choice = self.sort_combo.get()
        if sort_choice == "Price: Low to High":
            options.sort(key=lambda o: o["price"])
        elif sort_choice == "Market Name (A-Z)":
            options.sort(key=lambda o: o["market"])
        else:
            options.sort(key=lambda o: o["price"], reverse=True)

        # rank is always based on price, whichever sort order is shown
        ranking = {o["market"]: i for i, o in enumerate(sorted(options, key=lambda o: -o["price"]), start=1)}
        for option in options:
            diff = option["price"] - best["price"]
            tag = ("best",) if option["market"] == best["market"] else ()
            self.prices_tree.insert("", "end", tags=tag, values=(
                ranking[option["market"]], option["market"], f"{option['price']:.2f}",
                f"{option['transport']:,.2f}", "Best price" if diff == 0 else f"{diff:+.2f}"))
        self.set_status(f"Showing {len(options)} market prices for {crop}.")

    # ============================================================ PROFIT ESTIMATOR
    def build_profit_page(self, page):
        self.page_title(page, "Profit Estimator", "Enter your figures to see revenue, expenses and net profit")

        top = tk.Frame(page, bg=CREAM)
        top.pack(fill="both", expand=True)
        top.grid_columnconfigure(0, weight=1, uniform="p")
        top.grid_columnconfigure(1, weight=1, uniform="p")
        top.grid_rowconfigure(0, weight=1)

        form = self.make_panel(top, "Estimate Details")
        form.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        form.grid_columnconfigure(1, weight=1)

        tk.Label(form, text="Crop (optional)", bg=WHITE, fg=TEXT, font=(FONT, 10)).grid(row=0, column=0, sticky="w", pady=4)
        self.profit_crop_combo = ttk.Combobox(form, state="readonly")
        self.profit_crop_combo.grid(row=0, column=1, sticky="ew", padx=8)
        tk.Label(form, text="Market (optional)", bg=WHITE, fg=TEXT, font=(FONT, 10)).grid(row=1, column=0, sticky="w", pady=4)
        self.profit_market_combo = ttk.Combobox(form, state="readonly")
        self.profit_market_combo.grid(row=1, column=1, sticky="ew", padx=8)
        self.make_button(form, "Auto-fill Price & Transport", self.autofill_profit, BROWN).grid(
            row=2, column=1, sticky="w", padx=8, pady=(2, 10))

        labels = [("Quantity (kg)", "qty"), (f"Selling price ({CURRENCY}/kg)", "price"),
                  (f"Transportation cost ({CURRENCY})", "transport"), (f"Input costs ({CURRENCY})", "inputs")]
        self.profit_entries = {}
        for row, (text, key) in enumerate(labels, start=3):
            tk.Label(form, text=text, bg=WHITE, fg=TEXT, font=(FONT, 10)).grid(row=row, column=0, sticky="w", pady=4)
            entry = self.make_entry(form)
            entry.grid(row=row, column=1, sticky="ew", padx=8)
            self.profit_entries[key] = entry

        buttons = tk.Frame(form, bg=WHITE)
        buttons.grid(row=7, column=0, columnspan=2, sticky="w", pady=(14, 0))
        self.make_button(buttons, "Calculate", self.calculate_estimate).pack(side="left", padx=(0, 6))
        self.save_estimate_btn = self.make_button(buttons, "Save Estimate", self.save_estimate, BROWN)
        self.save_estimate_btn.pack(side="left", padx=6)
        self.make_button(buttons, "Clear", self.clear_estimate, "#8a8a7a").pack(side="left", padx=6)

        report_panel = self.make_panel(top, "Agricultural Business Report")
        report_panel.grid(row=0, column=1, sticky="nsew", padx=(8, 0))
        self.report_text = tk.Text(report_panel, font=("Consolas", 11), bg="#fbf7e8", fg=TEXT, relief="flat",
                                   wrap="word", height=16, state="disabled", padx=10, pady=10)
        self.report_text.pack(fill="both", expand=True)
        self.report_text.tag_configure("title", font=("Georgia", 13, "bold"), foreground=FOREST)
        self.report_text.tag_configure("profit", font=("Consolas", 13, "bold"), foreground=GRASS)
        self.report_text.tag_configure("loss", font=("Consolas", 13, "bold"), foreground=RED)
        self.write_report("Fill in the form and press Calculate.\n")

    def refresh_profit(self):
        self.refresh_combos()

    def write_report(self, text, tag=None):
        self.report_text.configure(state="normal")
        self.report_text.delete("1.0", "end")
        self.report_text.insert("end", text, tag or "")
        self.report_text.configure(state="disabled")

    def autofill_profit(self):
        crop, market = self.profit_crop_combo.get(), self.profit_market_combo.get()
        if not crop or not market:
            messagebox.showinfo("Auto-fill", "Choose both a crop and a market first.")
            return
        for option in get_prices_for_crop(crop):
            if option["market"] == market:
                self.profit_entries["price"].delete(0, "end")
                self.profit_entries["price"].insert(0, f"{option['price']:.2f}")
                self.profit_entries["transport"].delete(0, "end")
                self.profit_entries["transport"].insert(0, f"{option['transport']:.2f}")
                self.set_status("Price and transport cost filled in from the database.")
                return
        messagebox.showinfo("No price", f"{market} has no recorded price for {crop}.")

    def calculate_estimate(self):
        try:
            quantity = read_number(self.profit_entries["qty"].get(), "Quantity", allow_zero=False)
            price = read_number(self.profit_entries["price"].get(), "Selling price", allow_zero=False)
            transport = read_number(self.profit_entries["transport"].get(), "Transportation cost")
            inputs = read_number(self.profit_entries["inputs"].get(), "Input costs")
        except ValueError as error:
            messagebox.showwarning("Invalid input", str(error))
            return

        revenue, expenses, net = calculate_profit(quantity, price, transport, inputs)
        crop = self.profit_crop_combo.get() or "Not specified"
        market = self.profit_market_combo.get() or "Not specified"
        self.last_estimate = {"crop": crop, "market": market, "quantity": quantity, "price": price,
                              "transport": transport, "inputs": inputs, "revenue": revenue,
                              "expenses": expenses, "net": net}

        verdict = "PROFIT" if net >= 0 else "LOSS"
        report = (
            "  FARM PROFIT REPORT\n"
            "  ==============================\n"
            f"  Crop              : {crop}\n"
            f"  Market            : {market}\n"
            f"  Quantity          : {quantity:,.2f} kg\n"
            f"  Selling price     : {CURRENCY}{price:,.2f} / kg\n"
            "  ------------------------------\n"
            f"  Gross revenue     : {money(revenue)}\n"
            f"  Transport cost    : {money(transport)}\n"
            f"  Input costs       : {money(inputs)}\n"
            f"  Total expenses    : {money(expenses)}\n"
            "  ------------------------------\n"
            f"  NET {verdict:<6}       : {money(net)}\n"
        )
        self.write_report(report, "profit" if net >= 0 else "loss")
        self.set_status("Estimate calculated. Press Save Estimate to keep it in Records.")

    def save_estimate(self):
        if not self.last_estimate:
            messagebox.showinfo("Nothing to save", "Calculate an estimate first.")
            return
        self.store_estimate(self.last_estimate)

    def store_estimate(self, e):
        try:
            run_write(
                """INSERT INTO estimates (created_at, crop, market, quantity, price, transport,
                                         input_cost, revenue, expenses, net_profit)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (datetime.now().strftime("%Y-%m-%d %H:%M"), e["crop"], e["market"], e["quantity"],
                 e["price"], e["transport"], e["inputs"], e["revenue"], e["expenses"], e["net"]))
            self.set_status("Estimate saved to Records & Reports.")
            messagebox.showinfo("Saved", "The estimate was saved to Records & Reports.")
        except sqlite3.Error as error:
            messagebox.showerror("Database error", str(error))

    def clear_estimate(self):
        for entry in self.profit_entries.values():
            entry.delete(0, "end")
        self.profit_crop_combo.set("")
        self.profit_market_combo.set("")
        self.last_estimate = None
        self.write_report("Fill in the form and press Calculate.\n")

    # ============================================================ MOST PROFITABLE MARKET
    def build_best_page(self, page):
        self.page_title(page, "Most Profitable Market",
                        "Compares net profit in every market after transport and input costs")

        controls = self.make_panel(page, "Compare Markets")
        controls.pack(fill="x")
        row = tk.Frame(controls, bg=WHITE)
        row.pack(fill="x")
        tk.Label(row, text="Crop:", bg=WHITE, font=(FONT, 10)).pack(side="left")
        self.best_crop_combo = ttk.Combobox(row, state="readonly", width=18)
        self.best_crop_combo.pack(side="left", padx=(6, 16))
        tk.Label(row, text="Quantity (kg):", bg=WHITE, font=(FONT, 10)).pack(side="left")
        self.best_qty = self.make_entry(row)
        self.best_qty.configure(width=10)
        self.best_qty.pack(side="left", padx=(6, 16))
        tk.Label(row, text=f"Input costs ({CURRENCY}):", bg=WHITE, font=(FONT, 10)).pack(side="left")
        self.best_inputs = self.make_entry(row)
        self.best_inputs.configure(width=10)
        self.best_inputs.pack(side="left", padx=(6, 16))
        self.make_button(row, "Find Best Market", self.find_best_market).pack(side="left")

        self.best_panel = tk.Frame(page, bg=GRASS_LIGHT, highlightbackground=GRASS, highlightthickness=2)
        self.best_panel.pack(fill="x", pady=10)
        self.best_title = tk.Label(self.best_panel, text="\U0001F3C6 Run a comparison to see the winner.",
                                   bg=GRASS_LIGHT, fg=FOREST, font=("Georgia", 15, "bold"), anchor="w", padx=14, pady=6)
        self.best_title.pack(fill="x")
        self.best_details = tk.Label(self.best_panel, text="", bg=GRASS_LIGHT, fg=TEXT, justify="left",
                                     font=(FONT, 11), anchor="w", padx=14, pady=4)
        self.best_details.pack(fill="x")
        self.save_best_btn = self.make_button(self.best_panel, "Save This Result", self.save_best, BROWN)
        self.save_best_btn.pack(anchor="w", padx=14, pady=(2, 10))

        holder, self.best_tree = self.make_tree(
            page,
            [("market", "Market"), ("price", f"Price ({CURRENCY}/kg)"), ("transport", f"Transport ({CURRENCY})"),
             ("inputs", f"Inputs ({CURRENCY})"), ("revenue", "Revenue"), ("net", "Net Profit")],
            [220, 110, 120, 110, 130, 140], height=8)
        holder.pack(fill="both", expand=True)

    def refresh_best(self):
        self.refresh_combos()

    def find_best_market(self):
        crop = self.best_crop_combo.get()
        try:
            if not crop:
                raise ValueError("Please choose a crop.")
            quantity = read_number(self.best_qty.get(), "Quantity", allow_zero=False)
            inputs = read_number(self.best_inputs.get(), "Input costs")
            options = get_prices_for_crop(crop)
            if not options:
                raise ValueError(f"No market prices are recorded for {crop}.")
        except ValueError as error:
            messagebox.showwarning("Invalid input", str(error))
            return
        except sqlite3.Error as error:
            messagebox.showerror("Database error", str(error))
            return

        results = []
        for option in options:
            revenue, expenses, net = calculate_profit(quantity, option["price"], option["transport"], inputs)
            results.append({"crop": crop, "market": option["market"], "quantity": quantity,
                            "price": option["price"], "transport": option["transport"], "inputs": inputs,
                            "revenue": revenue, "expenses": expenses, "net": net})
        results.sort(key=lambda r: r["net"], reverse=True)
        winner = results[0]
        self.last_best = winner

        self.clear_tree(self.best_tree)
        for result in results:
            tags = []
            if result is winner:
                tags.append("best")
            elif result["net"] < 0:
                tags.append("loss")
            self.best_tree.insert("", "end", tags=tags, values=(
                result["market"], f"{result['price']:.2f}", f"{result['transport']:,.2f}",
                f"{result['inputs']:,.2f}", money(result["revenue"]), money(result["net"])))

        self.best_title.configure(text=f"\U0001F3C6 Most profitable market: {winner['market']}")
        self.best_details.configure(text=(
            f"Selling price: {CURRENCY}{winner['price']:.2f}/kg      "
            f"Transportation cost: {money(winner['transport'])}      Input costs: {money(winner['inputs'])}\n"
            f"Estimated revenue: {money(winner['revenue'])}      "
            f"Estimated net profit: {money(winner['net'])}"))
        self.set_status(f"Best market for {quantity:,.0f} kg of {crop}: {winner['market']}.")

    def save_best(self):
        if not self.last_best:
            messagebox.showinfo("Nothing to save", "Run a comparison first.")
            return
        self.store_estimate(self.last_best)

    # ============================================================ RECORDS & REPORTS
    def build_records_page(self, page):
        self.page_title(page, "Records & Reports", "Saved profit estimates")

        holder, self.records_tree = self.make_tree(
            page,
            [("date", "Date"), ("crop", "Crop"), ("market", "Market"), ("qty", "Qty (kg)"),
             ("price", f"Price ({CURRENCY})"), ("revenue", "Revenue"), ("expenses", "Expenses"), ("net", "Net Profit")],
            [120, 110, 150, 80, 80, 110, 110, 120], height=14)
        holder.pack(fill="both", expand=True)

        self.records_summary = tk.Label(page, text="", bg=CREAM, fg=FOREST, font=(FONT, 11, "bold"), anchor="w")
        self.records_summary.pack(fill="x", pady=6)

        buttons = tk.Frame(page, bg=CREAM)
        buttons.pack(fill="x")
        self.make_button(buttons, "Export Report (.txt)", self.export_report).pack(side="left", padx=(0, 6))
        self.make_button(buttons, "Delete Selected", self.delete_record, RED).pack(side="left", padx=6)
        self.make_button(buttons, "Clear All Records", self.clear_records, BROWN).pack(side="left", padx=6)

    def refresh_records(self):
        try:
            rows = run_query(
                """SELECT id, created_at, crop, market, quantity, price, revenue, expenses, net_profit
                   FROM estimates ORDER BY id DESC""")
        except sqlite3.Error as error:
            messagebox.showerror("Database error", str(error))
            return
        self.clear_tree(self.records_tree)
        total_revenue = total_net = 0.0
        for rec_id, date, crop, market, qty, price, revenue, expenses, net in rows:
            tag = ("loss",) if net < 0 else ()
            self.records_tree.insert("", "end", iid=str(rec_id), tags=tag, values=(
                date, crop, market, f"{qty:,.1f}", f"{price:.2f}", money(revenue), money(expenses), money(net)))
            total_revenue += revenue
            total_net += net
        self.records_summary.configure(
            text=f"{len(rows)} record(s)   |   Total revenue: {money(total_revenue)}   |   Total net profit: {money(total_net)}")

    def delete_record(self):
        selected = self.records_tree.selection()
        if not selected:
            messagebox.showinfo("Select a record", "Click a record in the table first.")
            return
        try:
            run_write("DELETE FROM estimates WHERE id = ?", (int(selected[0]),))
            self.refresh_records()
            self.set_status("Record deleted.")
        except (sqlite3.Error, ValueError) as error:
            messagebox.showerror("Error", str(error))

    def clear_records(self):
        if messagebox.askyesno("Clear all records", "Delete ALL saved estimates? This cannot be undone."):
            try:
                run_write("DELETE FROM estimates")
                self.refresh_records()
                self.set_status("All records cleared.")
            except sqlite3.Error as error:
                messagebox.showerror("Database error", str(error))

    def export_report(self):
        try:
            rows = run_query(
                """SELECT created_at, crop, market, quantity, price, transport, input_cost,
                          revenue, expenses, net_profit FROM estimates ORDER BY id""")
        except sqlite3.Error as error:
            messagebox.showerror("Database error", str(error))
            return
        if not rows:
            messagebox.showinfo("No records", "There are no saved estimates to export.")
            return
        path = filedialog.asksaveasfilename(defaultextension=".txt", initialfile="farmmarket_report.txt",
                                            filetypes=[("Text file", "*.txt")])
        if not path:
            return
        try:
            with open(path, "w", encoding="utf-8") as file:
                file.write("FARMMARKET - PROFIT ESTIMATE REPORT\n")
                file.write(f"Generated: {datetime.now():%Y-%m-%d %H:%M}\n")
                file.write("=" * 60 + "\n")
                total = 0.0
                for date, crop, market, qty, price, transport, inputs, revenue, expenses, net in rows:
                    file.write(f"{date} | {crop} -> {market}\n")
                    file.write(f"  Quantity {qty:,.2f} kg x {CURRENCY}{price:.2f} = {money(revenue)}\n")
                    file.write(f"  Transport {money(transport)} + Inputs {money(inputs)} = {money(expenses)}\n")
                    file.write(f"  Net profit: {money(net)}\n")
                    file.write("-" * 60 + "\n")
                    total += net
                file.write(f"TOTAL NET PROFIT: {money(total)}\n")
            self.set_status(f"Report exported to {path}")
            messagebox.showinfo("Exported", "Report saved successfully.")
        except OSError as error:
            messagebox.showerror("File error", f"Could not save the report:\n{error}")


# ----------------------------------------------------------------------
# 6. PROGRAM START
# ----------------------------------------------------------------------
def main():
    try:
        init_database()
    except sqlite3.Error as error:
        print("Could not prepare the database:", error)
        return
    app = FarmMarketApp()
    app.mainloop()


if __name__ == "__main__":
    main()
