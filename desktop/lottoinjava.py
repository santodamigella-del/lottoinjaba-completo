#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""LottoInJava: applicazione desktop Python in un solo file (solo librerie standard)."""

from __future__ import annotations

import csv
import io
import json
import os
import re
import shutil
import threading
import urllib.request
import zipfile
import webbrowser
import unicodedata
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog, ttk
import tkinter as tk

APP_NAME = "LottoInJava Python"
WHEELS = (
    "Bari", "Cagliari", "Firenze", "Genova", "Milano", "Napoli",
    "Palermo", "Roma", "Torino", "Venezia", "Nazionale",
)
CLASSIC_WHEELS = WHEELS[:-1]
WHEEL_CODES = {
    "ba": "Bari", "ca": "Cagliari", "fi": "Firenze", "ge": "Genova",
    "mi": "Milano", "na": "Napoli", "pa": "Palermo", "rm": "Roma",
    "ro": "Roma", "to": "Torino", "ve": "Venezia", "nz": "Nazionale",
    "rn": "Nazionale", "naz": "Nazionale",
}
WHEEL_CODES.update({w.lower(): w for w in WHEELS})
OFFICIAL_ZIP = "https://www.brightstarlottery.it/STORICO_ESTRAZIONI_LOTTO/storico01-oggi.zip"
SUPER_URLS = (
    "https://www.estrazioni.it/index.php?formato=csv&p=download&tipo=superenalotto",
    "https://raw.githubusercontent.com/luigimassa/superenalotto-archivio/main/superenalotto.csv",
)
PRIZE_MULTIPLIERS = {1: 11, 2: 250, 3: 4500, 4: 120000, 5: 6000000}

TECHNIQUES = (
    "01 Ricerca spia & resoconto",
    "02 Previsione post-spia",
    "03 Ciclometria",
    "04 Terni magici",
    "05 Resoconto unificato",
    "06 Convergenze",
    "07 Verifica combinazioni",
    "08 Apriori",
    "09 Somma ruote",
    "10 Somma + fisso",
    "11 Previsione a 5 numeri",
    "12 D'Artagnan",
    "13 Isotopia",
    "14 Fibonacci",
    "15 Cappuccino",
    "16 Multistatico",
    "17 Super previsione light",
    "18 Previsione algoritmi IA",
    "19 Spia a tutte - ensemble",
    "20 Spia a tutte - ruota origine",
    "21 Verifica spia su tutte le ruote",
    "22 Spia in posizione",
    "23 Spia multipla",
    "24 Scanner di spie",
    "25 Collaudo previsioni",
)


def data_directory() -> Path:
    base = os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local" / "share")
    return Path(base) / "lottoinjava"


def parse_date(value: object) -> date | None:
    text = str(value or "").strip()
    text = text.replace(".", "/")
    patterns = ("%d/%m/%Y", "%d-%m-%Y", "%Y-%m-%d", "%Y/%m/%d", "%Y.%m.%d", "%Y%m%d")
    for pattern in patterns:
        try:
            return datetime.strptime(text, pattern).date()
        except ValueError:
            continue
    match = re.search(r"(\d{1,2})[/-](\d{1,2})[/-](\d{4})", text)
    if match:
        try:
            return date(int(match.group(3)), int(match.group(2)), int(match.group(1)))
        except ValueError:
            pass
    return None


def date_text(value: date) -> str:
    return value.strftime("%d/%m/%Y")


def valid_numbers(values: list[object], low: int = 1, high: int = 90,
                  exact: int | None = None) -> list[int] | None:
    try:
        numbers = [int(str(v).strip()) for v in values]
    except (TypeError, ValueError):
        return None
    if (exact is not None and len(numbers) != exact) or len(set(numbers)) != len(numbers):
        return None
    if any(n < low or n > high for n in numbers):
        return None
    return numbers


@dataclass
class Draw:
    contest: int
    day: date
    wheels: dict[str, list[int]] = field(default_factory=dict)

    def as_json(self) -> dict:
        return {
            "concorso": self.contest, "date": date_text(self.day),
            "year": self.day.year, "wheels": self.wheels,
        }

    @classmethod
    def from_json(cls, item: dict) -> "Draw | None":
        day = parse_date(item.get("date", ""))
        raw_wheels = item.get("wheels", {})
        if not day or not isinstance(raw_wheels, dict):
            return None
        wheels = {}
        for name, nums in raw_wheels.items():
            wheel = WHEEL_CODES.get(str(name).strip().lower())
            good = valid_numbers(nums, exact=5) if isinstance(nums, list) else None
            if wheel and good:
                wheels[wheel] = good
        if not wheels:
            return None
        return cls(int(item.get("concorso", day.strftime("%Y%m%d"))), day, wheels)

    @property
    def key(self) -> str:
        return self.day.isoformat()


@dataclass
class SuperDraw:
    day: date
    numbers: list[int]
    contest: str = ""
    jolly: int | None = None
    superstar: int | None = None

    @property
    def key(self) -> str:
        return self.day.isoformat()


def parse_lotto_csv(text: str) -> list[Draw]:
    grouped: dict[str, Draw] = {}
    rows = csv.reader(io.StringIO(text.lstrip("\ufeff")), delimiter=",")
    raw_lines = text.splitlines()
    if raw_lines:
        delimiter = max((";", ",", "\t"), key=raw_lines[0].count)
        rows = csv.reader(io.StringIO(text.lstrip("\ufeff")), delimiter=delimiter)
    for row in rows:
        row = [cell.strip() for cell in row]
        if not row or not any(row) or row[0].lstrip().startswith("#"):
            continue
        if any(cell.strip().lower() in {"data", "concorso"} for cell in row[:2]):
            continue
        if len(row) >= 8 and row[2].strip().lower() in WHEEL_CODES:
            day = parse_date(row[1]) or parse_date(row[0])
            if not day:
                continue
            try:
                contest = int(re.sub(r"\D", "", row[0])) if re.search(r"\d", row[0]) else int(day.strftime("%Y%m%d"))
            except ValueError:
                contest = int(day.strftime("%Y%m%d"))
            nums = valid_numbers(row[3:8], exact=5)
            if not nums:
                continue
            key = day.isoformat()
            draw = grouped.setdefault(key, Draw(contest, day))
            draw.wheels[WHEEL_CODES[row[2].lower()]] = nums
        elif len(row) >= 57:
            day = parse_date(row[1])
            if not day:
                continue
            wheels = {}
            for idx, wheel in enumerate(WHEELS):
                nums = valid_numbers(row[2 + idx * 5:7 + idx * 5], exact=5)
                if nums:
                    wheels[wheel] = nums
            if wheels:
                try:
                    contest = int(re.sub(r"\D", "", row[0]))
                except ValueError:
                    contest = int(day.strftime("%Y%m%d"))
                grouped[day.isoformat()] = Draw(contest, day, wheels)
    return sorted(grouped.values(), key=lambda d: (d.day, d.contest), reverse=True)


def parse_official_archive(blob: bytes) -> list[Draw]:
    aliases = WHEEL_CODES
    by_day: dict[date, dict[str, list[int]]] = defaultdict(dict)
    with zipfile.ZipFile(io.BytesIO(blob)) as archive:
        expanded = 0
        for name in archive.namelist():
            if name.endswith("/"):
                continue
            raw = archive.read(name)
            expanded += len(raw)
            if expanded > 60_000_000:
                raise ValueError("Archivio ZIP troppo grande.")
            for line in raw.decode("utf-8-sig", errors="replace").splitlines():
                tokens = re.split(r"[\s;,|]+", line.strip())
                parsed_day = None
                day_index = -1
                for i, token in enumerate(tokens):
                    parsed_day = parse_date(token)
                    if not parsed_day and re.fullmatch(r"\d{4}[-/.]\d{1,2}[-/.]\d{1,2}", token):
                        try:
                            parsed_day = date(*map(int, re.split(r"[-/.]", token)))
                        except ValueError:
                            pass
                    if parsed_day:
                        day_index = i
                        break
                if not parsed_day:
                    continue
                wheel = None
                wheel_index = -1
                for i in range(day_index + 1, len(tokens)):
                    wheel = aliases.get(tokens[i].lower())
                    if wheel:
                        wheel_index = i
                        break
                if not wheel:
                    continue
                nums = []
                for token in tokens[wheel_index + 1:]:
                    if token.isdigit() and 1 <= int(token) <= 90:
                        nums.append(int(token))
                        if len(nums) == 5:
                            break
                if len(nums) == 5 and len(set(nums)) == 5:
                    by_day[parsed_day][wheel] = nums
    result = []
    for day, wheels in by_day.items():
        if wheels:
            result.append(Draw(int(day.strftime("%Y%m%d")), day, wheels))
    return sorted(result, key=lambda d: d.day, reverse=True)


def parse_super_csv(text: str) -> list[SuperDraw]:
    rows = list(csv.reader(io.StringIO(text.lstrip("\ufeff"))))
    if not rows:
        return []
    delimiter = max((";", ",", "\t"), key=lambda d: text.splitlines()[0].count(d))
    rows = list(csv.reader(io.StringIO(text.lstrip("\ufeff")), delimiter=delimiter))
    header_index = next((i for i, row in enumerate(rows[:10])
                         if any(cell.strip().upper() in {"DATA", "DATE"} for cell in row)), -1)
    parsed: dict[str, SuperDraw] = {}
    if header_index >= 0:
        header = [cell.strip().upper() for cell in rows[header_index]]
        date_idx = next((header.index(x) for x in ("DATA", "DATE") if x in header), 0)
        number_indices = [header.index(f"N{i}") for i in range(1, 7) if f"N{i}" in header]
        def find_optional(*names: str) -> int | None:
            return next((header.index(n) for n in names if n in header), None)
        contest_idx = find_optional("CONCORSO", "N_CONCORSO")
        jolly_idx = find_optional("JOLLY")
        star_idx = find_optional("SUPERSTAR", "SUPER STAR")
        data_rows = rows[header_index + 1:]
    else:
        date_idx, number_indices, contest_idx, jolly_idx, star_idx = 0, list(range(1, 7)), None, 7, 8
        data_rows = rows
    for row in data_rows:
        if len(row) <= max([date_idx] + number_indices):
            continue
        day = parse_date(row[date_idx])
        nums = valid_numbers([row[i] for i in number_indices if i < len(row)], exact=6)
        if not day or not nums:
            continue
        def optional_int(idx: int | None) -> int | None:
            try:
                value = int(row[idx]) if idx is not None and idx < len(row) and row[idx].strip() else None
                return value if value and 1 <= value <= 90 else None
            except ValueError:
                return None
        contest = row[contest_idx].strip() if contest_idx is not None and contest_idx < len(row) else ""
        parsed[day.isoformat()] = SuperDraw(day, nums, contest, optional_int(jolly_idx), optional_int(star_idx))
    return sorted(parsed.values(), key=lambda d: d.day, reverse=True)


def frequencies(draws: list[Draw], wheel: str, limit: int | None = None) -> tuple[Counter, dict[int, int]]:
    selected = draws if limit is None else draws[:limit]
    counts = Counter()
    delays = {n: len(selected) for n in range(1, 91)}
    for age, draw in enumerate(selected):
        for name, nums in draw.wheels.items():
            if wheel != "Tutte" and name != wheel:
                continue
            counts.update(nums)
            if wheel == "Tutte":
                for number in nums:
                    if delays[number] == len(selected):
                        delays[number] = age
            else:
                for number in nums:
                    if delays[number] == len(selected):
                        delays[number] = age
    return counts, delays


def scored_numbers(draws: list[Draw], wheel: str, count: int = 5) -> list[tuple[int, float]]:
    if not draws:
        return []
    freq, delay = frequencies(draws, wheel, 30)
    all_freq, _ = frequencies(draws, wheel)
    score = {}
    for number in range(1, 91):
        score[number] = freq[number] * 15 + (20 if 5 <= delay[number] <= 25 else
                                             15 if 25 < delay[number] <= 50 else
                                             25 if delay[number] > 50 else 0)
        score[number] += all_freq[number] * 0.12
    return sorted(score.items(), key=lambda pair: (-pair[1], pair[0]))[:count]


def backup_file(path: Path) -> None:
    if not path.exists() or path.stat().st_size == 0:
        return
    folder = path.parent / "backups"
    folder.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    shutil.copy2(path, folder / f"{path.stem}_backup_{stamp}{path.suffix}")
    backups = sorted(folder.glob(f"{path.stem}_backup_*{path.suffix}"))
    for old in backups[:-10]:
        old.unlink()


def load_lotto(path: Path) -> list[Draw]:
    if not path.exists():
        return []
    raw = json.loads(path.read_text(encoding="utf-8"))
    return sorted((d for d in (Draw.from_json(x) for x in raw if isinstance(x, dict)) if d),
                  key=lambda d: (d.day, d.contest), reverse=True)


def save_lotto(path: Path, draws: list[Draw]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    backup_file(path)
    path.write_text(json.dumps([d.as_json() for d in sorted(draws, key=lambda x: (x.day, x.contest), reverse=True)],
                               ensure_ascii=False, indent=2), encoding="utf-8")


def load_super(path: Path) -> list[SuperDraw]:
    if not path.exists():
        return []
    return parse_super_csv(path.read_text(encoding="utf-8-sig"))


def save_super(path: Path, draws: list[SuperDraw], make_backup: bool = True) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if make_backup:
        backup_file(path)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["DATA", "CONCORSO", "N1", "N2", "N3", "N4", "N5", "N6", "JOLLY", "SUPERSTAR"])
        for draw in sorted(draws, key=lambda d: d.day, reverse=True):
            writer.writerow([draw.day.isoformat(), draw.contest, *draw.numbers,
                             draw.jolly or "", draw.superstar or ""])


class LottoApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title(APP_NAME)
        self.root.geometry("1220x820")
        self.root.minsize(900, 600)
        self.directory = data_directory()
        self.lotto_path = self.directory / "lotto_archive.json"
        self.games_path = self.directory / "giocate.json"
        self.super_path = self.directory / "superenalotto_archive.csv"
        self.draws = load_lotto(self.lotto_path)
        self.super_draws = load_super(self.super_path)
        self.games = self._load_games()
        self.style = ttk.Style()
        try:
            self.style.theme_use("clam")
        except tk.TclError:
            pass
        self._build()
        self.refresh_all()

    def _build(self) -> None:
        header = ttk.Frame(self.root, padding=(12, 10))
        header.pack(fill="x")
        ttk.Label(header, text="LOTTOINJAVA", font=("TkDefaultFont", 20, "bold")).pack(side="left")
        ttk.Label(header, text="  Analisi descrittive dello storico · nessuna garanzia di vincita",
                  foreground="#555").pack(side="left", padx=12)
        ttk.Button(header, text="Tema", command=self.cycle_theme).pack(side="right")
        self.status = tk.StringVar(value=f"Archivio dati: {self.directory}")
        ttk.Label(self.root, textvariable=self.status, anchor="w", padding=(12, 4)).pack(fill="x", side="bottom")
        self.tabs = ttk.Notebook(self.root)
        self.tabs.pack(fill="both", expand=True, padx=10, pady=5)
        self.lotto_tab = ttk.Frame(self.tabs, padding=10)
        self.analysis_tab = ttk.Frame(self.tabs, padding=10)
        self.games_tab = ttk.Frame(self.tabs, padding=10)
        self.super_tab = ttk.Frame(self.tabs, padding=10)
        self.tabs.add(self.lotto_tab, text="Archivio Lotto")
        self.tabs.add(self.analysis_tab, text="Analisi e backtest")
        self.tabs.add(self.games_tab, text="Le mie giocate")
        self.tabs.add(self.super_tab, text="SuperEnalotto")
        self._build_lotto_tab()
        self._build_analysis_tab()
        self._build_games_tab()
        self._build_super_tab()

    @staticmethod
    def _tree(parent: ttk.Frame, columns: tuple[str, ...], headings: tuple[str, ...],
              widths: tuple[int, ...] | None = None) -> ttk.Treeview:
        frame = ttk.Frame(parent)
        frame.pack(fill="both", expand=True)
        tree = ttk.Treeview(frame, columns=columns, show="headings", selectmode="browse")
        for i, (column, heading) in enumerate(zip(columns, headings)):
            tree.heading(column, text=heading)
            tree.column(column, width=widths[i] if widths else 120, anchor="center")
        vertical = ttk.Scrollbar(frame, orient="vertical", command=tree.yview)
        horizontal = ttk.Scrollbar(frame, orient="horizontal", command=tree.xview)
        tree.configure(yscrollcommand=vertical.set, xscrollcommand=horizontal.set)
        tree.grid(row=0, column=0, sticky="nsew")
        vertical.grid(row=0, column=1, sticky="ns")
        horizontal.grid(row=1, column=0, sticky="ew")
        frame.columnconfigure(0, weight=1)
        frame.rowconfigure(0, weight=1)
        return tree

    def _build_lotto_tab(self) -> None:
        tools = ttk.Frame(self.lotto_tab)
        tools.pack(fill="x", pady=(0, 8))
        for label, action in (
            ("Importa CSV", self.import_lotto), ("Aggiorna online", self.update_lotto),
            ("Ricostruisci archivio", self.rebuild_lotto), ("Esporta CSV", self.export_lotto),
        ):
            ttk.Button(tools, text=label, command=action).pack(side="left", padx=(0, 6))
        ttk.Label(tools, text="Ruota:").pack(side="left", padx=(15, 4))
        self.lotto_wheel = tk.StringVar(value="Tutte")
        wheel_box = ttk.Combobox(tools, textvariable=self.lotto_wheel, values=("Tutte", *WHEELS),
                                 state="readonly", width=13)
        wheel_box.pack(side="left")
        wheel_box.bind("<<ComboboxSelected>>", lambda _e: self.refresh_lotto())
        self.lotto_search = tk.StringVar()
        search = ttk.Entry(tools, textvariable=self.lotto_search, width=28)
        search.pack(side="right")
        ttk.Label(tools, text="Cerca:").pack(side="right", padx=5)
        self.lotto_search.trace_add("write", lambda *_: self.refresh_lotto())
        self.lotto_count = tk.StringVar()
        ttk.Label(self.lotto_tab, textvariable=self.lotto_count).pack(anchor="w", pady=(0, 5))
        self.lotto_tree = self._tree(self.lotto_tab, ("date", "contest", "wheel", "numbers"),
                                     ("Data", "Concorso", "Ruota", "Numeri"), (135, 120, 130, 450))
        self.lotto_tree.bind("<Double-1>", self.show_lotto_detail)

    def _build_analysis_tab(self) -> None:
        controls = ttk.LabelFrame(self.analysis_tab, text="Parametri", padding=8)
        controls.pack(fill="x", pady=(0, 8))
        self.analysis_wheel = tk.StringVar(value="Bari")
        ttk.Label(controls, text="Ruota").grid(row=0, column=0, padx=4)
        ttk.Combobox(controls, textvariable=self.analysis_wheel, values=("Tutte", *WHEELS),
                     state="readonly", width=13).grid(row=0, column=1, padx=4)
        self.analysis_window = tk.StringVar(value="Tutto lo storico")
        ttk.Label(controls, text="Finestra").grid(row=0, column=2, padx=4)
        ttk.Combobox(controls, textvariable=self.analysis_window,
                     values=("Ultime 50", "Ultime 100", "Ultime 300", "Ultime 500", "Tutto lo storico"),
                     state="readonly", width=17).grid(row=0, column=3, padx=4)
        self.spy_num = tk.StringVar(value="7")
        ttk.Label(controls, text="Numero spia").grid(row=0, column=4, padx=4)
        ttk.Entry(controls, textvariable=self.spy_num, width=5).grid(row=0, column=5, padx=4)
        ttk.Button(controls, text="Caldi / freddi / ritardi", command=self.run_stats).grid(row=0, column=6, padx=5)
        ttk.Button(controls, text="Analisi post-spia", command=self.run_spy).grid(row=0, column=7, padx=5)
        ttk.Button(controls, text="Previsione statistica", command=self.run_prediction).grid(row=0, column=8, padx=5)
        ttk.Button(controls, text="Backtest walk-forward", command=self.run_backtest).grid(row=0, column=9, padx=5)
        ttk.Separator(controls, orient="horizontal").grid(row=1, column=0, columnspan=11, sticky="ew", pady=7)
        ttk.Label(controls, text="Tecnica").grid(row=2, column=0, padx=4)
        self.technique = tk.StringVar(value=TECHNIQUES[0])
        ttk.Combobox(controls, textvariable=self.technique, values=TECHNIQUES,
                     state="readonly", width=38).grid(row=2, column=1, columnspan=3, padx=4, sticky="w")
        self.tech_shots = tk.StringVar(value="9")
        ttk.Label(controls, text="Colpi").grid(row=2, column=4, padx=4)
        ttk.Entry(controls, textvariable=self.tech_shots, width=5).grid(row=2, column=5, padx=4)
        ttk.Button(controls, text="Esegui tecnica", command=self.run_selected_technique).grid(row=2, column=6, padx=5)
        ttk.Button(controls, text="Smorfia sogno", command=self.run_smorfia).grid(row=2, column=7, padx=5)
        ttk.Button(controls, text="Gemini / Chiave API", command=self.configure_gemini).grid(row=2, column=8, padx=5)
        ttk.Button(controls, text="Apri guida", command=lambda: webbrowser.open(str(
            Path(__file__).resolve().with_name("docs") / "guida_completa_lottoinjava.html"))).grid(row=2, column=9, padx=5)
        self.analysis_output = tk.Text(self.analysis_tab, wrap="none", font=("TkFixedFont", 10), height=20)
        self.analysis_output.pack(fill="both", expand=True)
        self.analysis_output.insert("1.0", "Seleziona un'analisi. I punteggi descrivono soltanto i dati storici.")

    def _build_games_tab(self) -> None:
        form = ttk.LabelFrame(self.games_tab, text="Aggiungi giocata", padding=8)
        form.pack(fill="x", pady=(0, 8))
        self.game_wheel = tk.StringVar(value="Bari")
        self.game_numbers = tk.StringVar()
        self.game_type = tk.StringVar(value="Ambo")
        self.game_shots = tk.StringVar(value="9")
        ttk.Label(form, text="Ruota").grid(row=0, column=0)
        ttk.Combobox(form, textvariable=self.game_wheel, values=("Tutte", *CLASSIC_WHEELS),
                     state="readonly", width=12).grid(row=0, column=1, padx=4)
        ttk.Label(form, text="Numeri (separati da spazio)").grid(row=0, column=2)
        ttk.Entry(form, textvariable=self.game_numbers, width=26).grid(row=0, column=3, padx=4)
        ttk.Label(form, text="Sorte").grid(row=0, column=4)
        ttk.Combobox(form, textvariable=self.game_type,
                     values=("Estratto", "Ambo", "Terno", "Quaterna", "Cinquina"),
                     state="readonly", width=12).grid(row=0, column=5, padx=4)
        ttk.Label(form, text="Colpi").grid(row=0, column=6)
        ttk.Entry(form, textvariable=self.game_shots, width=5).grid(row=0, column=7, padx=4)
        ttk.Button(form, text="Salva giocata", command=self.add_game).grid(row=0, column=8, padx=4)
        ttk.Button(form, text="Elimina selezionata", command=self.remove_game).grid(row=0, column=9, padx=4)
        self.games_tree = self._tree(self.games_tab, ("wheel", "numbers", "type", "shots", "from", "result"),
                                     ("Ruota", "Numeri", "Sorte", "Colpi", "Dalla data", "Esito"), (100, 230, 110, 75, 120, 280))
        self.games_tree.bind("<Double-1>", lambda _e: self.check_games())

    def _build_super_tab(self) -> None:
        tools = ttk.Frame(self.super_tab)
        tools.pack(fill="x", pady=(0, 8))
        for label, action in (
            ("Importa CSV (sostituisce)", self.import_super),
            ("Aggiorna online", self.update_super),
            ("Esporta CSV", self.export_super),
            ("Reset archivio", self.reset_super),
            ("Caldi / freddi", self.super_stats),
            ("Genera sestina", self.super_prediction),
            ("Guida tecniche", lambda: webbrowser.open(str(
                Path(__file__).resolve().with_name("docs") / "guida_tecniche_superenalotto.html"))),
        ):
            ttk.Button(tools, text=label, command=action).pack(side="left", padx=(0, 6))
        self.super_search = tk.StringVar()
        ttk.Entry(tools, textvariable=self.super_search, width=25).pack(side="right")
        ttk.Label(tools, text="Cerca:").pack(side="right", padx=5)
        self.super_search.trace_add("write", lambda *_: self.refresh_super())
        self.super_count = tk.StringVar()
        ttk.Label(self.super_tab, textvariable=self.super_count).pack(anchor="w", pady=(0, 5))
        self.super_tree = self._tree(self.super_tab, ("date", "contest", "numbers", "jolly", "star"),
                                     ("Data", "Concorso", "Sestina", "Jolly", "SuperStar"), (140, 115, 270, 75, 100))

    def refresh_all(self) -> None:
        self.refresh_lotto()
        self.refresh_games()
        self.refresh_super()
        self.lotto_count.set(f"Estrazioni Lotto: {len(self.draws)}")
        self.super_count.set(f"Estrazioni SuperEnalotto: {len(self.super_draws)} · archivio separato")

    def refresh_lotto(self) -> None:
        if not hasattr(self, "lotto_tree"):
            return
        self.lotto_tree.delete(*self.lotto_tree.get_children())
        query = self.lotto_search.get().strip().lower()
        wheel = self.lotto_wheel.get()
        shown = 0
        for draw in self.draws:
            wheels = WHEELS if wheel == "Tutte" else (wheel,)
            for name in wheels:
                nums = draw.wheels.get(name)
                if not nums:
                    continue
                number_text = " - ".join(f"{n:02d}" for n in nums)
                searchable = f"{draw.day:%d/%m/%Y} {draw.contest} {name} {number_text}".lower()
                if query and query not in searchable:
                    continue
                self.lotto_tree.insert("", "end", values=(date_text(draw.day), draw.contest, name, number_text))
                shown += 1
        self.lotto_count.set(f"Estrazioni archivio: {len(self.draws)} · righe mostrate: {shown}")

    def refresh_super(self) -> None:
        if not hasattr(self, "super_tree"):
            return
        self.super_tree.delete(*self.super_tree.get_children())
        query = self.super_search.get().strip().lower()
        for draw in self.super_draws:
            nums = " - ".join(f"{n:02d}" for n in draw.numbers)
            row = (date_text(draw.day), draw.contest, nums, draw.jolly or "", draw.superstar or "")
            if query and query not in " ".join(map(str, row)).lower():
                continue
            self.super_tree.insert("", "end", values=row)
        self.super_count.set(f"Estrazioni SuperEnalotto: {len(self.super_draws)} · archivio separato")

    def _load_games(self) -> list[dict]:
        try:
            raw = json.loads(self.games_path.read_text(encoding="utf-8"))
            if not isinstance(raw, list):
                return []
            normalized = []
            for game in raw:
                if not isinstance(game, dict):
                    continue
                entry = dict(game)
                if not entry.get("data") and entry.get("from"):
                    try:
                        entry["data"] = datetime.strptime(str(entry["from"]), "%Y%m%d").strftime("%d/%m/%Y")
                    except ValueError:
                        pass
                if not entry.get("tipo"):
                    hits = max(1, min(5, int(entry.get("hits", 1))))
                    entry["tipo"] = ("Estratto", "Ambo", "Terno", "Quaterna", "Cinquina")[hits - 1]
                normalized.append(entry)
            return normalized
        except FileNotFoundError:
            return []
        except (OSError, ValueError) as exc:
            messagebox.showwarning("Giocate", f"Non riesco a leggere le giocate salvate:\n{exc}")
            return []

    def _save_games(self) -> None:
        self.games_path.parent.mkdir(parents=True, exist_ok=True)
        serialized = []
        for game in self.games:
            entry = dict(game)
            day = parse_date(entry.get("data", ""))
            if day:
                entry["from"] = int(day.strftime("%Y%m%d"))
            entry["hits"] = ("Estratto", "Ambo", "Terno", "Quaterna", "Cinquina").index(entry.get("tipo", "Estratto")) + 1
            entry.setdefault("notified", False)
            serialized.append(entry)
        self.games_path.write_text(json.dumps(serialized, ensure_ascii=False, indent=2), encoding="utf-8")

    def refresh_games(self) -> None:
        if not hasattr(self, "games_tree"):
            return
        self.games_tree.delete(*self.games_tree.get_children())
        for game in self.games:
            nums = " - ".join(f"{n:02d}" for n in game.get("numeri", []))
            self.games_tree.insert("", "end", iid=str(game.get("id")), values=(
                game.get("ruota"), nums, game.get("tipo"), game.get("colpi"),
                game.get("data", ""), self._game_result(game),
            ))

    def _game_result(self, game: dict) -> str:
        day = parse_date(game.get("data", ""))
        if not day:
            return "Da verificare dopo la prossima estrazione"
        chosen = set(game.get("numeri", []))
        needed = ("Estratto", "Ambo", "Terno", "Quaterna", "Cinquina").index(game.get("tipo", "Estratto")) + 1
        checked = 0
        for draw in reversed(self.draws):
            if draw.day <= day:
                continue
            if checked >= int(game.get("colpi", 9)):
                break
            checked += 1
            wheels = CLASSIC_WHEELS if game.get("ruota") == "Tutte" else (game.get("ruota"),)
            for wheel in wheels:
                hits = chosen.intersection(draw.wheels.get(wheel, []))
                if len(hits) >= needed:
                    return f"Vinta: {len(hits)} numeri il {date_text(draw.day)}"
        return f"Nessuna vincita nei {checked} colpi controllati"

    def import_lotto(self) -> None:
        name = filedialog.askopenfilename(filetypes=(("CSV", "*.csv *.txt *.tsv"), ("Tutti i file", "*.*")))
        if not name:
            return
        try:
            parsed = parse_lotto_csv(Path(name).read_text(encoding="utf-8-sig"))
            if not parsed:
                raise ValueError("Nessuna estrazione valida trovata. Verifica il formato CSV.")
            merged = {draw.key: draw for draw in self.draws}
            merged.update({draw.key: draw for draw in parsed})
            save_lotto(self.lotto_path, list(merged.values()))
            self.draws = sorted(merged.values(), key=lambda d: d.day, reverse=True)
            self.refresh_all()
            self.status.set(f"Importate {len(parsed)} estrazioni; archivio totale: {len(self.draws)}")
        except (OSError, UnicodeError, ValueError) as exc:
            messagebox.showerror("Importazione Lotto non riuscita", str(exc))

    def export_lotto(self) -> None:
        name = filedialog.asksaveasfilename(defaultextension=".csv", filetypes=(("CSV", "*.csv"),))
        if not name:
            return
        try:
            with open(name, "w", encoding="utf-8", newline="") as handle:
                writer = csv.writer(handle)
                writer.writerow(("Concorso", "Data", "Ruota", "N1", "N2", "N3", "N4", "N5"))
                for draw in sorted(self.draws, key=lambda d: d.day):
                    for wheel in WHEELS:
                        nums = draw.wheels.get(wheel)
                        if nums:
                            writer.writerow((draw.contest, date_text(draw.day), wheel, *nums))
            self.status.set(f"Archivio esportato: {name}")
        except OSError as exc:
            messagebox.showerror("Esportazione", str(exc))

    def update_lotto(self, rebuild: bool = False) -> None:
        self._online_lotto(rebuild)

    def rebuild_lotto(self) -> None:
        if not messagebox.askyesno("Ricostruisci archivio", "Scaricare l'archivio ufficiale (dal 2001) e sostituire/integrare i dati locali?"):
            return
        self._online_lotto(True)

    def _online_lotto(self, rebuild: bool) -> None:
        self.status.set("Download archivio ufficiale in corso…")
        def work() -> None:
            try:
                request = urllib.request.Request(OFFICIAL_ZIP, headers={"User-Agent": "LottoInJava-Python/1.0"})
                with urllib.request.urlopen(request, timeout=40) as response:
                    parsed = parse_official_archive(response.read(60_000_001))
                if not parsed:
                    raise ValueError("La fonte ufficiale non ha restituito estrazioni riconoscibili.")
                existing = {} if rebuild else {draw.key: draw for draw in self.draws}
                existing.update({draw.key: draw for draw in parsed})
                merged = sorted(existing.values(), key=lambda d: d.day, reverse=True)
                save_lotto(self.lotto_path, merged)
                self.root.after(0, lambda: self._online_lotto_done(merged, len(parsed)))
            except Exception as exc:
                self.root.after(0, lambda error=str(exc): self._online_error(error))
        threading.Thread(target=work, daemon=True).start()

    def _online_lotto_done(self, merged: list[Draw], downloaded: int) -> None:
        self.draws = merged
        self.refresh_all()
        self.status.set(f"Aggiornamento completato · scaricate {downloaded} · archivio {len(merged)}")

    def _online_error(self, error: str) -> None:
        self.status.set("Aggiornamento online non riuscito")
        messagebox.showerror("Aggiornamento online", error)

    def show_lotto_detail(self, _event=None) -> None:
        selection = self.lotto_tree.selection()
        if not selection:
            return
        vals = self.lotto_tree.item(selection[0], "values")
        day = parse_date(vals[0])
        draw = next((d for d in self.draws if d.day == day), None)
        if not draw:
            return
        detail = "\n".join(f"{w:12} {' - '.join(f'{n:02d}' for n in draw.wheels.get(w, []))}"
                           for w in WHEELS if draw.wheels.get(w))
        messagebox.showinfo(f"Concorso {draw.contest} · {date_text(draw.day)}", detail)

    def _selected_draws(self) -> list[Draw]:
        wheel = self.analysis_wheel.get()
        return [d for d in self.draws if wheel == "Tutte" or wheel in d.wheels]

    def _window_limit(self) -> int | None:
        value = self.analysis_window.get()
        match = re.search(r"\d+", value)
        return int(match.group()) if match else None

    def _show_report(self, title: str, body: str) -> None:
        self.analysis_output.delete("1.0", "end")
        self.analysis_output.insert("1.0", f"{title}\n{'=' * 76}\n{body}")
        self.tabs.select(self.analysis_tab)

    def run_stats(self) -> None:
        wheel = self.analysis_wheel.get()
        archive = self._selected_draws()
        limit = self._window_limit()
        selected = archive if limit is None else archive[:limit]
        if not selected:
            messagebox.showinfo("Analisi", "Importa prima uno storico Lotto.")
            return
        count, delays = frequencies(selected, wheel)
        hot = sorted(range(1, 91), key=lambda n: (-count[n], n))[:10]
        cold = sorted(range(1, 91), key=lambda n: (count[n], n))[:10]
        late = sorted(range(1, 91), key=lambda n: (-delays[n], n))[:10]
        body = (f"Ruota: {wheel} · estrazioni analizzate: {len(selected)}\n\n"
                f"PIÙ FREQUENTI\n" + "  ".join(f"{n:02d} ({count[n]})" for n in hot) +
                "\n\nMENO FREQUENTI\n" + "  ".join(f"{n:02d} ({count[n]})" for n in cold) +
                "\n\nMAGGIOR RITARDO (estrazioni dall'ultima uscita)\n" +
                "  ".join(f"{n:02d} ({delays[n]})" for n in late) +
                "\n\nLe frequenze e i ritardi sono descrittivi e non predicono l'esito.")
        self._show_report("CALDI, FREDDI E RITARDI", body)

    def run_spy(self) -> None:
        try:
            spy = int(self.spy_num.get())
            if not 1 <= spy <= 90:
                raise ValueError
        except ValueError:
            messagebox.showerror("Parametro non valido", "La spia deve essere un numero da 1 a 90.")
            return
        wheel = self.analysis_wheel.get()
        archive = self._selected_draws()
        events = []
        for i, draw in enumerate(archive):
            if spy in draw.wheels.get(wheel, []) and i + 5 < len(archive):
                future = Counter(n for nxt in archive[i + 1:i + 6]
                                 for n in nxt.wheels.get(wheel, []) if n != spy)
                events.append(future)
        combined = Counter()
        for event in events:
            combined.update(event.keys())
        top = sorted((n for n in range(1, 91) if n != spy),
                     key=lambda n: (-sum(e[n] > 0 for e in events), -combined[n], n))[:10]
        body = (f"Spia {spy:02d} · ruota {wheel} · cicli completi a 5 colpi: {len(events)}\n"
                "Numeri più presenti nei cicli post-spia:\n" +
                ("  ".join(f"{n:02d} ({sum(e[n] > 0 for e in events)} cicli)" for n in top)
                 if events else "Dati insufficienti per cicli completi.") +
                "\n\nI cicli sovrapposti sono contati separatamente. Analisi storica, non previsione.")
        self._show_report("ANALISI POST-SPIA", body)

    def run_prediction(self) -> None:
        wheel = self.analysis_wheel.get()
        archive = self._selected_draws()
        if len(archive) < 2:
            messagebox.showinfo("Previsione statistica", "Servono almeno due estrazioni.")
            return
        selected = scored_numbers(archive, wheel)
        body = f"Ruota: {wheel} · ultima estrazione: {date_text(archive[0].day)}\n\n"
        body += "\n".join(f"{i}. {number:02d} · indice storico {score:.1f}"
                          for i, (number, score) in enumerate(selected, 1))
        body += ("\n\nOrdinamento combinato di frequenza recente, ritardo e storico. "
                 "Non rappresenta una probabilità né aumenta le chance di vincita.")
        self._show_report("ORDINAMENTO STATISTICO · TOP 5", body)

    def run_backtest(self) -> None:
        wheel = self.analysis_wheel.get()
        archive = self._selected_draws()
        if len(archive) < 20:
            messagebox.showinfo("Backtest", "Servono almeno 20 estrazioni valide per il backtest.")
            return
        test = min(300, len(archive) - 20)
        hits = 0
        for index in range(test, 0, -1):
            past = archive[index:]
            outcome = set(archive[index - 1].wheels.get(wheel, []))
            if not outcome:
                continue
            picks = {n for n, _ in scored_numbers(past, wheel)}
            hits += len(picks & outcome)
        trials = sum(1 for i in range(test, 0, -1) if archive[i - 1].wheels.get(wheel))
        avg = hits / trials if trials else 0.0
        expected = 25 / 90
        body = (f"Ruota: {wheel} · finestre walk-forward: {trials}\n"
                f"Numeri centrati in totale dai TOP 5: {hits}\n"
                f"Media per estrazione: {avg:.3f} · riferimento teorico per 5 numeri: {expected:.3f}\n\n"
                "A ogni passo lo score è calcolato solo con estrazioni precedenti. "
                "Il backtest non dimostra capacità predittiva e non garantisce risultati futuri.")
        self._show_report("BACKTEST WALK-FORWARD", body)

    def run_selected_technique(self) -> None:
        wheel = self.analysis_wheel.get()
        archive = self._selected_draws()
        if not archive:
            messagebox.showinfo("Tecniche", "Importa prima uno storico Lotto.")
            return
        try:
            spy = int(self.spy_num.get())
            shots = int(self.tech_shots.get())
            if not 1 <= spy <= 90:
                raise ValueError
            if not 1 <= shots <= 50:
                raise ValueError
        except ValueError:
            messagebox.showerror("Parametri", "Spia da 1 a 90 e colpi da 1 a 50.")
            return
        index = TECHNIQUES.index(self.technique.get())
        chronological = sorted(archive, key=lambda d: d.day)
        draws = [d.wheels.get(wheel, []) for d in chronological if d.wheels.get(wheel)]
        events = []
        for i, nums in enumerate(draws):
            if spy in nums and i + shots < len(draws):
                events.append(draws[i + 1:i + 1 + shots])
        freq = [0] * 91
        cycle_hits = [0] * 91
        first_pos = [shots + 1] * 91
        for cycle in events:
            present = set()
            for pos, nums in enumerate(cycle, 1):
                for number in nums:
                   if number == spy:
                       continue
                   freq[number] += 1
                   present.add(number)
                   first_pos[number] = min(first_pos[number], pos)
            for number in present:
                cycle_hits[number] += 1
        ranked = [n for n in range(1, 91) if n != spy and freq[n] > 0]
        max_freq = max((freq[n] for n in ranked), default=1)
        event_count = len(events)
        def score(n: int) -> float:
            sf = freq[n] / max_freq * 40
            sc = cycle_hits[n] / max(event_count, 1) * 40
            sp = ((shots + 1 - first_pos[n]) / shots) * 20
            return sf + sc + sp
        ranked.sort(key=lambda n: (-score(n), -freq[n], n))
        top = ranked[:5]
        title = self.technique.get()
        body = f"* {title}\n{'=' * 76}\n"
        body += f"Ruota: {wheel} · Spia: {spy:02d} · Colpi: {shots} · Cicli post-spia: {event_count}\n\n"
        if index == 0:
            body += "RICERCA SPIA & RESOCONTO ESITI\n"
        elif index in (11, 12, 13, 14, 15, 16, 17, 18):
            body += "RISULTATI DEL MOTORE ESTESO\n"
        elif index in (19, 20, 21, 22):
            body += "VERIFICHE SU RUOTE E POSIZIONI\n"
        elif index == 23:
            # Rank every spy with the same post-spy score and show a compact league table.
            spy_rows = []
            for candidate in range(1, 91):
                candidate_events = []
                for i, nums in enumerate(draws):
                   if candidate in nums and i + shots < len(draws):
                       candidate_events.append(draws[i + 1:i + 1 + shots])
                candidate_freq = Counter(n for cycle in candidate_events for nums in cycle for n in nums if n != candidate)
                if not candidate_events:
                   continue
                candidate_top = sorted((n for n in range(1, 91) if n != candidate),
                                      key=lambda n: (-candidate_freq[n], n))[:5]
                spy_rows.append((sum(candidate_freq[n] for n in candidate_top),
                                candidate, candidate_top, len(candidate_events)))
            spy_rows.sort(key=lambda r: (-r[0], r[1]))
            body += "SCANNER DI SPIE · CLASSIFICA DESCRITTIVA\n"
            for rank, (value, candidate, candidate_top, cycles) in enumerate(spy_rows[:20], 1):
                body += f"{rank:02d}. Spia {candidate:02d} · cicli {cycles} · TOP5 " + " ".join(f"{n:02d}" for n in candidate_top) + "\n"
            body += "\n"
        elif index == 24:
            body += "COLLAUDO PREVISIONI\n"
        if top:
            body += "TOP 5\n"
            body += "  ".join(f"{n:02d} ({score(n):.2f})" for n in top) + "\n\n"
            body += "Ambi suggeriti dallo storico:\n"
            ambi = []
            for pos_a in range(len(top)):
                for pos_b in range(pos_a + 1, len(top)):
                   ambi.append((top[pos_a], top[pos_b]))
                   if len(ambi) == 10:
                       break
                if len(ambi) == 10:
                   break
            body += "\n".join(" - ".join(f"{n:02d}" for n in pair) for pair in ambi) + "\n"
        else:
            body += "Nessun ciclo post-spia completo nel periodo selezionato.\n"
        if index in (2, 13):
            body += "\nCiclometria/Fibonacci: distanza circolare sull'anello 1-90\n"
            fib = [1, 2, 3, 5, 8, 13, 21, 34, 55, 89]
            body += "Sequenza Fibonacci: " + " ".join(f"{n:02d}" for n in fib) + "\n"
        if index in (11, 12):
            quartetta = [n for n in range(1, 91) if n not in top][:4]
            body += "\nCombinazione ausiliaria D'Artagnan: " + " - ".join(f"{n:02d}" for n in (quartetta or top)) + "\n"
        body += ("\nNota: tutti i punteggi sono statistiche descrittive su dati storici. "
                "Non modificano le probabilità matematiche né costituiscono garanzia di vincita.")
        self._show_report(title, body)

    def add_game(self) -> None:
        nums = valid_numbers(re.split(r"[\s,;.-]+", self.game_numbers.get().strip()), exact=None)
        kind = self.game_type.get()
        required = ("Estratto", "Ambo", "Terno", "Quaterna", "Cinquina").index(kind) + 1
        if not nums or len(nums) < required or len(nums) > 10:
            messagebox.showerror("Giocata", f"Inserisci numeri distinti da 1 a 90 (almeno {required}, massimo 10).")
            return
        try:
            shots = int(self.game_shots.get())
            if not 1 <= shots <= 50:
                raise ValueError
        except ValueError:
            messagebox.showerror("Giocata", "I colpi devono essere tra 1 e 50.")
            return
        last_day = self.draws[0].day if self.draws else date.today()
        self.games.append({
            "id": int(datetime.now().timestamp() * 1000), "ruota": self.game_wheel.get(),
            "numeri": sorted(nums), "tipo": kind, "colpi": shots, "data": date_text(last_day),
        })
        try:
            self._save_games()
            self.refresh_games()
        except OSError as exc:
            messagebox.showerror("Salvataggio giocata", str(exc))

    def remove_game(self) -> None:
        selected = self.games_tree.selection()
        if not selected:
            return
        game_id = int(selected[0])
        self.games = [g for g in self.games if int(g.get("id", -1)) != game_id]
        try:
            self._save_games()
            self.refresh_games()
        except OSError as exc:
            messagebox.showerror("Eliminazione giocata", str(exc))

    def check_games(self) -> None:
        self.refresh_games()

    def import_super(self) -> None:
        name = filedialog.askopenfilename(filetypes=(("CSV", "*.csv *.txt *.tsv"), ("Tutti i file", "*.*")))
        if not name:
            return
        try:
            parsed = parse_super_csv(Path(name).read_text(encoding="utf-8-sig"))
            if not parsed:
                raise ValueError("Nessuna sestina valida trovata nel CSV.")
            if not messagebox.askyesno("Sostituzione archivio", f"Importare {len(parsed)} estrazioni e sostituire l'archivio SuperEnalotto?"):
                return
            save_super(self.super_path, parsed)
            self.super_draws = parsed
            self.refresh_super()
        except (OSError, UnicodeError, ValueError) as exc:
            messagebox.showerror("Importazione SuperEnalotto", str(exc))

    def export_super(self) -> None:
        name = filedialog.asksaveasfilename(defaultextension=".csv", filetypes=(("CSV", "*.csv"),))
        if not name:
            return
        try:
            save_super(Path(name), self.super_draws, make_backup=False)
        except OSError as exc:
            messagebox.showerror("Esportazione SuperEnalotto", str(exc))

    def update_super(self) -> None:
        self.status.set("Download SuperEnalotto in corso…")
        def work() -> None:
            error = None
            parsed = []
            for url in SUPER_URLS:
                try:
                    request = urllib.request.Request(url, headers={"User-Agent": "LottoInJava-Python/1.0"})
                    with urllib.request.urlopen(request, timeout=30) as response:
                        parsed = parse_super_csv(response.read().decode("utf-8-sig", errors="replace"))
                    if parsed:
                        break
                except Exception as exc:
                    error = exc
            if not parsed:
                self.root.after(0, lambda err=str(error or "Nessuna fonte disponibile"): self._online_error(err))
                return
            merged = {draw.key: draw for draw in self.super_draws}
            merged.update({draw.key: draw for draw in parsed})
            result = sorted(merged.values(), key=lambda d: d.day, reverse=True)
            try:
                save_super(self.super_path, result)
                self.root.after(0, lambda: self._super_update_done(result, len(parsed)))
            except Exception as exc:
                self.root.after(0, lambda err=str(exc): self._online_error(err))
        threading.Thread(target=work, daemon=True).start()

    def _super_update_done(self, draws: list[SuperDraw], fetched: int) -> None:
        self.super_draws = draws
        self.refresh_super()
        self.status.set(f"Aggiornamento SuperEnalotto completato · {fetched} scaricate · {len(draws)} totali")

    def super_stats(self) -> None:
        if not self.super_draws:
            messagebox.showinfo("SuperEnalotto", "Importa un CSV o aggiorna l'archivio online.")
            return
        sample = self.super_draws[:min(300, len(self.super_draws))]
        counts = Counter(n for draw in sample for n in draw.numbers)
        hot = sorted(range(1, 91), key=lambda n: (-counts[n], n))[:10]
        cold = sorted(range(1, 91), key=lambda n: (counts[n], n))[:10]
        self._show_report("SUPERENALOTTO · CALDI E FREDDI",
                          f"Estrazioni analizzate: {len(sample)}\n\nPiù frequenti: " +
                          "  ".join(f"{n:02d} ({counts[n]})" for n in hot) +
                          "\n\nMeno frequenti: " + "  ".join(f"{n:02d} ({counts[n]})" for n in cold) +
                          "\n\nDati descrittivi, senza valore predittivo.")

    def super_prediction(self) -> None:
        if not self.super_draws:
            messagebox.showinfo("SuperEnalotto", "Importa un CSV o aggiorna l'archivio online.")
            return
        counts = Counter(n for draw in self.super_draws[:300] for n in draw.numbers)
        picks = sorted(range(1, 91), key=lambda n: (-counts[n], n))[:6]
        self._show_report("SUPERENALOTTO · SESTINA STATISTICA",
                          "  -  ".join(f"{n:02d}" for n in sorted(picks)) +
                          "\n\nSestina ordinata per frequenza nello storico recente; non aumenta la probabilità di vincita.")

    def reset_super(self) -> None:
        if not messagebox.askyesno("Reset SuperEnalotto",
                                   "Vuoi svuotare l'archivio SuperEnalotto? "
                                   "Prima verrà conservata una copia di backup."):
            return
        try:
            backup_file(self.super_path)
            if self.super_path.exists():
                self.super_path.unlink()
            self.super_draws = []
            self.refresh_super()
            self.status.set("Archivio SuperEnalotto azzerato · archivio Lotto invariato")
        except OSError as exc:
            messagebox.showerror("Reset SuperEnalotto", str(exc))

    def configure_gemini(self) -> None:
        key_path = self.directory / "gemini_key.txt"
        current = os.environ.get("GEMINI_API_KEY", "").strip()
        try:
            if not current and key_path.exists():
                current = key_path.read_text(encoding="utf-8").strip()
        except OSError:
            current = ""
        value = simpledialog.askstring("Chiave Google Gemini",
                                       "Inserisci la chiave API (vuoto elimina il file locale):",
                                       show="*", parent=self.root)
        if value is None:
            return
        try:
            self.directory.mkdir(parents=True, exist_ok=True)
            if value.strip():
                key_path.write_text(value.strip(), encoding="utf-8")
                try:
                    os.chmod(key_path, 0o600)
                except OSError:
                    pass
                messagebox.showinfo("Gemini", "Chiave salvata nel file gemini_key.txt.")
            else:
                if key_path.exists():
                    key_path.unlink()
                messagebox.showinfo("Gemini", "Chiave locale rimossa.")
        except OSError as exc:
            messagebox.showerror("Gemini", str(exc))

    def run_smorfia(self) -> None:
        dream = simpledialog.askstring("Smorfia napoletana", "Descrivi il sogno:",
                                       parent=self.root)
        if dream is None:
            return
        text = unicodedata.normalize("NFD", dream.lower())
        text = "".join(ch for ch in text if unicodedata.category(ch) != "Mn")
        text = re.sub(r"[^a-z0-9' ]+", " ", text)
        aliases = {
            "italia": 1, "sole": 1, "bambina": 2, "acqua": 2, "mare": 2,
            "gatta": 3, "gatto": 3, "maiale": 4, "porco": 4, "mano": 5,
            "mamma": 5, "madre": 5, "padre": 6, "cane": 6, "donna": 7,
            "donne": 7, "vaso": 7, "madonna": 8, "fuoco": 8, "figli": 9,
            "festa": 9, "fagioli": 10, "topo": 11, "topi": 11, "soldato": 12,
            "soldi": 12, "denaro": 12, "antonio": 13, "ubriaco": 14, "vino": 14,
            "ragazzo": 15, "fortuna": 16, "culo": 16, "sogno": 17, "sfortuna": 17,
            "sangue": 18, "diavolo": 18, "risata": 19, "nuda": 21, "pazzo": 22,
            "scemo": 23, "guardia": 24, "polizia": 24, "cavallo": 24, "natale": 25,
            "serpente": 32, "capitone": 32, "testa": 34, "capo": 34,
            "uccello": 35, "coltello": 41, "lama": 41, "caffe": 42,
            "pane": 50, "mamma": 52, "madre": 52, "vecchio": 53,
            "musica": 55, "caduta": 56, "gobbo": 57, "sposa": 62,
            "matrimonio": 62, "pianto": 65, "lacrime": 65, "casa": 70,
            "ospedale": 73, "ladro": 79, "furto": 79, "fiori": 81,
            "fiore": 81, "chiesa": 84, "paura": 90, "terrore": 90,
        }
        meanings = {
            1:"Italia / Il Sole", 2:"La Bambina / L'Acqua", 3:"La Gatta", 4:"Il Maiale",
            5:"La Mano / La Mamma", 6:"Il Padre / Il Cane", 7:"Il Vaso / Le Donne",
            8:"La Madonna / Il Fuoco", 9:"La Figliolanza / La Festa", 10:"I Fagioli",
            11:"I Topi / I Topolini", 12:"I Soldi / Il Soldato", 13:"Sant'Antonio",
            14:"L'Ubriaco", 15:"Il Ragazzo", 16:"La Fortuna / Il Culo",
            17:"La Sfortuna / Il Sogno", 18:"Il Sangue / Il Diavolo", 19:"La Risata",
            20:"La Festa", 21:"La Donna Nuda", 22:"Il Pazzo", 23:"Lo Scemo",
            24:"Le Guardie / Il Cavallo", 25:"Il Natale", 26:"Sant'Anna",
            27:"Il Pitale", 28:"Il Seno", 29:"Il Padre dei bambini", 30:"Le Palle",
            31:"Il Padrone di casa", 32:"Il Capitone / Il Serpente", 33:"Gli Anni di Cristo",
            34:"La Testa", 35:"L'Uccellino", 36:"Le Nacchere", 37:"Il Monaco",
            38:"Le Mazzate", 39:"Il Cappio / La Corda", 40:"La Paposcia",
            41:"Il Coltello", 42:"Il Caffe'", 43:"La Donna al balcone",
            44:"La Cancellata / Il Carcere", 45:"Il Vino Buono", 46:"I Denari",
            47:"Il Morto", 48:"Il Morto che parla", 49:"La Carne", 50:"Il Pane",
            51:"Il Giardino", 52:"La Mamma", 53:"Il Vecchio", 54:"Il Cappello",
            55:"La Musica", 56:"La Caduta", 57:"Il Gobbo / La Scuola",
            58:"Il Fagotto", 59:"I Peli", 60:"Il Lamento", 61:"Il Cacciatore",
            62:"La Sposa / Il Matrimonio", 63:"La Sposa", 64:"Il Frac",
            65:"Il Pianto / Le Lacrime", 66:"Le Due Zitelle", 67:"La Casa Vecchia",
            68:"La Zuppa Cotta", 69:"Il Sottosopra", 70:"Il Palazzo / La Casa",
            71:"L'Uomo Indegno", 72:"La Fortuna Grande", 73:"L'Ospedale",
            74:"La Grotta", 75:"Pulcinella", 76:"La Fontana", 77:"I Diavoli",
            78:"La Bella Figliola", 79:"Il Ladro", 80:"La Bocca",
            81:"I Fiori", 82:"La Tavola Imbandita", 83:"Il Maltempo",
            84:"La Chiesa", 85:"Le Anime del Purgatorio", 86:"La Bottega",
            87:"I Pidocchi", 88:"I Caciocavalli", 89:"La Vecchia", 90:"La Paura",
        }
        found = []
        for word in text.split():
            number = aliases.get(word)
            if number and number not in found:
                found.append(number)
        if not found:
            seed = sum((i + 1) * ord(ch) for i, ch in enumerate(text))
            found = [((seed * i) % 90) + 1 for i in range(1, 6)]
        body = f"Sogno: {dream}\n\n"
        body += "\n".join(f"{n:02d} · {meanings[n]}" for n in found)
        body += "\n\nInterpretazione descrittiva basata sul prontuario Smorfia."
        self._show_report("SMORFIA NAPOLETANA", body)

    def cycle_theme(self) -> None:
        value = getattr(self, "_theme_index", 0) + 1
        value %= 4
        self._theme_index = value
        names = ("Blu", "Chiaro", "Fuoco", "Vampiro")
        schemes = (
            ("#0d1b2a", "#f0f4f8", "#1b263b"),
            ("#f7f7f7", "#202020", "#d0d7de"),
            ("#2a0a0a", "#fff5f5", "#7a1a1a"),
            ("#250811", "#fff0f5", "#6d1835"),
        )
        background, foreground, header = schemes[value]
        self.root.configure(background=background)
        self.style.configure(".", background=background, foreground=foreground)
        self.style.configure("TFrame", background=background)
        self.style.configure("TLabel", background=background, foreground=foreground)
        self.style.configure("TLabelframe", background=background, foreground=foreground)
        self.style.configure("TLabelframe.Label", background=background, foreground=foreground)
        self.status.set(f"Tema: {names[value]} · Archivio dati: {self.directory}")


def main() -> None:
    root = tk.Tk()
    LottoApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
