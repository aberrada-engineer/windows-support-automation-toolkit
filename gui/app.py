#!/usr/bin/env python3
"""Application de bureau ESN Toolkit v4.0 (CustomTkinter, thème sombre).

Interface unifiée pour les 41 scripts PowerShell d'audit, diagnostic et MCO.
"""

from __future__ import annotations

import os
import queue
import sys
import time
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox
from typing import Any

# Permet l'exécution directe (python gui/app.py) et le packaging PyInstaller.
if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import customtkinter as ctk

from gui.catalog import ACTIONS, CATEGORIES, filter_actions, get_action
from gui.runner import (
    ScriptRunner,
    ensure_output_dirs,
    get_default_output_root,
    get_toolkit_dir,
    is_admin,
    list_reports,
    load_config,
    needs_strong_confirm,
    open_path,
    request_elevation,
    safe_output_root,
    save_config,
)

APP_TITLE = "ESN Toolkit"
APP_VERSION = "4.0.0"

PALETTE = {
    "bg": "#0D1117",
    "panel": "#161B22",
    "card": "#21262D",
    "hover": "#2D333B",
    "accent": "#00D4FF",
    "blue": "#1F6FEB",
    "green": "#3FB950",
    "yellow": "#D29922",
    "red": "#F85149",
    "purple": "#A371F7",
    "text": "#E6EDF3",
    "muted": "#8B949E",
    "border": "#30363D",
}

RISK_BADGE = {
    "low": (PALETTE["green"], "Faible"),
    "medium": (PALETTE["yellow"], "Moyen"),
    "high": (PALETTE["red"], "Élevé"),
}

MODE_BADGE = {
    "readonly": (PALETTE["green"], "👁 Lecture seule"),
    "modify": (PALETTE["yellow"], "✏ Modification"),
}

MODE_FILTER_MAP = {
    "Tous": None,
    "Lecture seule": "readonly",
    "Modification": "modify",
}

FAVORITE_IDS = (
    "incident_analysis",
    "p1_emergency_triage",
    "fleet_discovery",
    "security_hardening",
)

MONO_FONT = "Consolas" if os.name == "nt" else "Menlo"


def _fmt_size(size_bytes: int) -> str:
    if size_bytes < 1024:
        return f"{size_bytes} o"
    if size_bytes < 1024 * 1024:
        return f"{size_bytes / 1024:.1f} Ko"
    return f"{size_bytes / (1024 * 1024):.1f} Mo"


class ActionDialog(ctk.CTkToplevel):
    """Dialogue typé pour saisir les paramètres et confirmer les actions risquées."""

    def __init__(self, parent: ctk.CTk, action: dict[str, Any]) -> None:
        super().__init__(parent)
        self.action = action
        self.result: dict[str, Any] | None = None
        self._widgets: dict[str, tuple[str, Any]] = {}

        self.title(f"Exécuter — {action['label']}")
        self.configure(fg_color=PALETTE["panel"])
        self.resizable(False, False)
        self.transient(parent)
        self.grab_set()

        params = action.get("params") or []
        height = min(700, 210 + max(1, len(params)) * 58 + (70 if action.get("confirm") else 0))
        self.geometry(f"540x{height}")

        ctk.CTkLabel(
            self,
            text=action["label"],
            font=(MONO_FONT, 14, "bold"),
            text_color=PALETTE["accent"],
            wraplength=490,
            anchor="w",
        ).pack(fill="x", padx=22, pady=(18, 4))

        ctk.CTkLabel(
            self,
            text=f"{action['script']} — {action['desc']}",
            font=(MONO_FONT, 10),
            text_color=PALETTE["muted"],
            wraplength=490,
            justify="left",
            anchor="w",
        ).pack(fill="x", padx=22, pady=(0, 10))

        if action.get("confirm"):
            risk_color, risk_label = RISK_BADGE.get(action["risk"], (PALETTE["yellow"], "Moyen"))
            warn = ctk.CTkFrame(self, fg_color=PALETTE["card"], border_color=risk_color, border_width=1)
            warn.pack(fill="x", padx=22, pady=(0, 10))
            ctk.CTkLabel(
                warn,
                text=f"⚠ Action à risque {risk_label.lower()} — vérifiez les options avant de lancer.",
                font=(MONO_FONT, 10, "bold"),
                text_color=risk_color,
                wraplength=470,
                anchor="w",
            ).pack(fill="x", padx=12, pady=8)

        form = ctk.CTkScrollableFrame(self, fg_color=PALETTE["card"], corner_radius=8)
        form.pack(fill="both", expand=True, padx=22, pady=(0, 12))

        if not params:
            ctk.CTkLabel(
                form,
                text="Aucun paramètre requis. Cliquez sur Lancer pour exécuter.",
                font=(MONO_FONT, 10),
                text_color=PALETTE["muted"],
            ).pack(padx=12, pady=16)

        for spec in params:
            if spec.get("hidden"):
                continue
            name = spec["name"]
            kind = spec.get("kind", "str")
            default = spec.get("default", False if kind == "switch" else "")
            if kind == "switch":
                var = tk.BooleanVar(value=bool(default))
                cb = ctk.CTkCheckBox(
                    form,
                    text=f"{spec['label']} ({spec['flag']})",
                    variable=var,
                    font=(MONO_FONT, 11),
                    text_color=PALETTE["text"],
                    fg_color=PALETTE["blue"],
                )
                cb.pack(fill="x", padx=12, pady=7)
                self._widgets[name] = ("switch", var)
            else:
                req = " *" if spec.get("required") else ""
                ctk.CTkLabel(
                    form,
                    text=f"{spec['label']}{req} ({spec['flag']})",
                    font=(MONO_FONT, 10),
                    text_color=PALETTE["text"],
                    anchor="w",
                ).pack(fill="x", padx=12, pady=(8, 2))
                entry = ctk.CTkEntry(
                    form,
                    fg_color=PALETTE["bg"],
                    border_color=PALETTE["border"],
                    text_color=PALETTE["text"],
                    font=(MONO_FONT, 11),
                )
                if str(default):
                    entry.insert(0, str(default))
                entry.pack(fill="x", padx=12, pady=(0, 4))
                self._widgets[name] = (kind, entry)

        btns = ctk.CTkFrame(self, fg_color="transparent")
        btns.pack(fill="x", padx=22, pady=(0, 16))
        ctk.CTkButton(
            btns,
            text="Annuler",
            width=110,
            fg_color=PALETTE["card"],
            hover_color=PALETTE["hover"],
            text_color=PALETTE["text"],
            command=self.destroy,
        ).pack(side="right", padx=(8, 0))
        ctk.CTkButton(
            btns,
            text="▶ Lancer",
            width=130,
            fg_color=PALETTE["blue"],
            hover_color="#388BFD",
            command=self._submit,
        ).pack(side="right")

        self.bind("<Escape>", lambda _e: self.destroy())
        self.wait_visibility()
        self.focus_set()

    def _submit(self) -> None:
        collected: dict[str, Any] = {}
        for spec in self.action.get("params") or []:
            if spec.get("hidden"):
                continue
            name = spec["name"]
            kind, widget = self._widgets[name]
            if kind == "switch":
                collected[name] = bool(widget.get())
            else:
                val = widget.get().strip()
                if spec.get("required") and not val:
                    messagebox.showerror(
                        "Champ obligatoire",
                        f"Veuillez renseigner : {spec['label']}",
                        parent=self,
                    )
                    return
                if kind == "int" and val:
                    try:
                        int(val)
                    except ValueError:
                        messagebox.showerror(
                            "Valeur invalide",
                            f"{spec['label']} doit être un nombre entier.",
                            parent=self,
                        )
                        return
                collected[name] = val
        self.result = collected
        self.destroy()


class LogConsole(ctk.CTkFrame):
    """Console de logs temps réel colorée."""

    TAG_COLORS = {
        "output": PALETTE["text"],
        "success": PALETTE["green"],
        "warning": PALETTE["yellow"],
        "error": PALETTE["red"],
        "header": PALETTE["accent"],
        "info": PALETTE["muted"],
        "separator": PALETTE["border"],
    }

    def __init__(self, parent: Any, stop_cb: Any) -> None:
        super().__init__(parent, fg_color=PALETTE["bg"], corner_radius=0, height=220)
        self.pack_propagate(False)
        self._stop_cb = stop_cb

        bar = ctk.CTkFrame(self, fg_color=PALETTE["panel"], height=34, corner_radius=0)
        bar.pack(fill="x")
        bar.pack_propagate(False)

        self.status_lbl = ctk.CTkLabel(
            bar,
            text="Prêt",
            font=(MONO_FONT, 10, "bold"),
            text_color=PALETTE["muted"],
        )
        self.status_lbl.pack(side="left", padx=12)

        for text, cmd, fg in (
            ("💾 Exporter", self.export_logs, PALETTE["text"]),
            ("⎘ Copier", self.copy_logs, PALETTE["text"]),
            ("🗑 Effacer", self.clear, PALETTE["text"]),
        ):
            ctk.CTkButton(
                bar,
                text=text,
                width=82,
                height=24,
                fg_color=PALETTE["card"],
                hover_color=PALETTE["hover"],
                text_color=fg,
                font=(MONO_FONT, 9),
                command=cmd,
            ).pack(side="right", padx=4, pady=5)

        self.stop_btn = ctk.CTkButton(
            bar,
            text="⛔ Annuler",
            width=88,
            height=24,
            fg_color=PALETTE["red"],
            hover_color="#DA3633",
            text_color="#FFFFFF",
            font=(MONO_FONT, 9, "bold"),
            state="disabled",
            command=self._stop_cb,
        )
        self.stop_btn.pack(side="right", padx=(4, 10), pady=5)

        sb = ctk.CTkScrollbar(self)
        sb.pack(side="right", fill="y")

        self._txt = tk.Text(
            self,
            bg=PALETTE["bg"],
            fg=PALETTE["text"],
            font=(MONO_FONT, 10),
            wrap="word",
            relief="flat",
            padx=12,
            pady=6,
            insertbackground=PALETTE["accent"],
            selectbackground="#264F78",
            state="disabled",
            border=0,
            yscrollcommand=sb.set,
        )
        self._txt.pack(fill="both", expand=True)
        sb.configure(command=self._txt.yview)

        for tag, color in self.TAG_COLORS.items():
            weight = "bold" if tag in ("header", "error", "success") else "normal"
            self._txt.tag_configure(tag, foreground=color, font=(MONO_FONT, 10, weight))

    def append(self, msg: str, level: str = "output") -> None:
        self._txt.configure(state="normal")
        self._txt.insert("end", msg + "\n", level if level in self.TAG_COLORS else "output")
        self._txt.see("end")
        self._txt.configure(state="disabled")

    def clear(self) -> None:
        self._txt.configure(state="normal")
        self._txt.delete("1.0", "end")
        self._txt.configure(state="disabled")

    def copy_logs(self) -> None:
        content = self._txt.get("1.0", "end-1c")
        self.clipboard_clear()
        self.clipboard_append(content)
        self.append("Logs copiés dans le presse-papiers.", "info")

    def export_logs(self) -> None:
        content = self._txt.get("1.0", "end-1c")
        dest = filedialog.asksaveasfilename(
            title="Exporter la console",
            defaultextension=".log",
            filetypes=[("Fichier log", "*.log"), ("Texte", "*.txt")],
            initialfile=f"esn_toolkit_{datetime.now():%Y%m%d_%H%M%S}.log",
        )
        if not dest:
            return
        try:
            Path(dest).write_text(content, encoding="utf-8")
            self.append(f"Logs exportés : {dest}", "success")
        except OSError as exc:
            messagebox.showerror("Erreur d'export", str(exc), parent=self)


class ESNToolkitApp(ctk.CTk):
    """Fenêtre principale ESN Toolkit."""

    def __init__(self) -> None:
        super().__init__()
        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("blue")

        self.config_data = load_config()
        self.toolkit_dir = get_toolkit_dir(self.config_data["toolkit_override"] or None)
        out_raw = self.config_data["output_root"].strip()
        preferred = Path(out_raw).expanduser() if out_raw else get_default_output_root()
        self.output_root, startup_warning = safe_output_root(preferred)

        self.log_queue: queue.Queue[dict[str, Any]] = queue.Queue()
        self.runner = ScriptRunner(self.log_queue)
        self._current_view = "dashboard"
        self._run_started_at: float | None = None
        self._run_label = ""
        self._known_report_count = len(list_reports(self.output_root, self.toolkit_dir))
        self._nav_buttons: dict[str, ctk.CTkButton] = {}
        self.admin_btn: ctk.CTkButton | None = None

        self.title(f"{APP_TITLE} v{APP_VERSION} — Diagnostics & Automatisation")
        self.geometry("1360x840")
        self.minsize(1040, 660)
        self.configure(fg_color=PALETTE["bg"])

        base_dir = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
        icon_path = base_dir / "gui" / "assets" / "icon.ico"
        if os.name == "nt" and icon_path.is_file():
            try:
                self.iconbitmap(str(icon_path))
            except Exception:
                pass

        self._build_layout()
        self._show_view("dashboard")
        self.console.append(
            f"{APP_TITLE} v{APP_VERSION} prêt — {len(ACTIONS)} scripts chargés depuis {self.toolkit_dir}",
            "info",
        )
        self.console.append(f"Dossier rapports (ESN_TOOLKIT_ROOT) : {self.output_root}", "info")
        if startup_warning:
            self.console.append(startup_warning, "warning")
            self.after(300, lambda: messagebox.showwarning("Dossier de rapports", startup_warning, parent=self))

        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.after(50, self._poll_queue)

    def _build_layout(self) -> None:
        # ── Barre supérieure ──
        header = ctk.CTkFrame(self, fg_color=PALETTE["panel"], height=56, corner_radius=0)
        header.pack(fill="x")
        header.pack_propagate(False)

        ctk.CTkLabel(
            header,
            text=f"⚡ {APP_TITLE} v{APP_VERSION}",
            font=(MONO_FONT, 15, "bold"),
            text_color=PALETTE["accent"],
        ).pack(side="left", padx=18)

        self.search_var = tk.StringVar()
        self.search_var.trace_add("write", lambda *_: self._refresh_active_list())
        search_entry = ctk.CTkEntry(
            header,
            textvariable=self.search_var,
            placeholder_text="Rechercher un script (ex. AD, réseau, Veeam, P1…)",
            width=300,
            height=34,
            fg_color=PALETTE["bg"],
            border_color=PALETTE["border"],
            text_color=PALETTE["text"],
        )
        search_entry.pack(side="left", padx=(10, 8))

        self.mode_var = tk.StringVar(value="Tous")
        ctk.CTkSegmentedButton(
            header,
            values=list(MODE_FILTER_MAP.keys()),
            variable=self.mode_var,
            selected_color=PALETTE["blue"],
            selected_hover_color="#388BFD",
            unselected_color=PALETTE["card"],
            unselected_hover_color=PALETTE["hover"],
            font=(MONO_FONT, 10),
            height=32,
            command=lambda _v: self._refresh_active_list(),
        ).pack(side="left", padx=6)

        ctk.CTkButton(
            header,
            text="📂 Rapports",
            width=106,
            height=32,
            fg_color=PALETTE["card"],
            hover_color=PALETTE["hover"],
            text_color=PALETTE["text"],
            command=lambda: self._open_path_feedback(self.output_root / "Reports"),
        ).pack(side="right", padx=(6, 14))

        if is_admin():
            ctk.CTkLabel(
                header,
                text="Administrateur ✓",
                font=(MONO_FONT, 10, "bold"),
                text_color=PALETTE["green"],
                fg_color=PALETTE["card"],
                corner_radius=6,
                padx=10,
                pady=4,
            ).pack(side="right", padx=6)
        else:
            ctk.CTkLabel(
                header,
                text="Standard",
                font=(MONO_FONT, 10),
                text_color=PALETTE["yellow"],
                fg_color=PALETTE["card"],
                corner_radius=6,
                padx=8,
                pady=4,
            ).pack(side="right", padx=4)
            if os.name == "nt":
                self.admin_btn = ctk.CTkButton(
                    header,
                    text="🛡 Relancer en Administrateur",
                    width=198,
                    height=32,
                    fg_color=PALETTE["blue"],
                    hover_color="#388BFD",
                    command=self._relaunch_admin,
                )
                self.admin_btn.pack(side="right", padx=6)

        # ── Zone centrale : Sidebar + Contenu ──
        body = ctk.CTkFrame(self, fg_color=PALETTE["bg"], corner_radius=0)
        body.pack(fill="both", expand=True)

        sidebar = ctk.CTkScrollableFrame(body, fg_color=PALETTE["panel"], width=250, corner_radius=0)
        sidebar.pack(side="left", fill="y")

        self._add_nav_btn(sidebar, "dashboard", "🏠  Tableau de bord")
        ctk.CTkLabel(
            sidebar,
            text="CATÉGORIES",
            font=(MONO_FONT, 9, "bold"),
            text_color=PALETTE["muted"],
            anchor="w",
        ).pack(fill="x", padx=14, pady=(12, 4))

        for cat in CATEGORIES:
            count = sum(1 for a in ACTIONS if a["category"] == cat["id"])
            self._add_nav_btn(sidebar, cat["id"], f"{cat['icon']}  {cat['label']} ({count})")

        ctk.CTkLabel(
            sidebar,
            text="OUTILS",
            font=(MONO_FONT, 9, "bold"),
            text_color=PALETTE["muted"],
            anchor="w",
        ).pack(fill="x", padx=14, pady=(14, 4))
        self.reports_nav_btn = self._add_nav_btn(
            sidebar, "reports", f"📄  Rapports ({self._known_report_count})"
        )
        self._add_nav_btn(sidebar, "settings", "⚙️  Paramètres")

        self.content = ctk.CTkScrollableFrame(body, fg_color=PALETTE["bg"], corner_radius=0)
        self.content.pack(side="left", fill="both", expand=True, padx=16, pady=12)

        # ── Console basse ──
        self.console = LogConsole(self, stop_cb=self.runner.stop)
        self.console.pack(fill="x")

    def _add_nav_btn(self, parent: Any, view_id: str, text: str) -> ctk.CTkButton:
        btn = ctk.CTkButton(
            parent,
            text=text,
            anchor="w",
            height=36,
            corner_radius=6,
            fg_color="transparent",
            hover_color=PALETTE["hover"],
            text_color=PALETTE["text"],
            font=(MONO_FONT, 11),
            command=lambda vid=view_id: self._show_view(vid),
        )
        btn.pack(fill="x", padx=8, pady=2)
        self._nav_buttons[view_id] = btn
        return btn

    def _clear_content(self) -> None:
        for child in self.content.winfo_children():
            child.destroy()

    def _selected_mode(self) -> str | None:
        return MODE_FILTER_MAP.get(self.mode_var.get()) if hasattr(self, "mode_var") else None

    def _refresh_active_list(self) -> None:
        query = self.search_var.get().strip()
        mode = self._selected_mode()
        if query:
            self._highlight_nav(None)
            self._render_actions(f"Résultats pour « {query} »", filter_actions(query, mode=mode))
        elif self._current_view not in ("dashboard", "reports", "settings"):
            cat = next((c for c in CATEGORIES if c["id"] == self._current_view), None)
            title = f"{cat['icon']} {cat['label']}" if cat else self._current_view
            self._render_actions(title, filter_actions(category_id=self._current_view, mode=mode))
        elif mode is not None:
            label = "Lecture seule" if mode == "readonly" else "Modification"
            self._render_actions(f"Filtre : {label}", filter_actions(mode=mode))
        else:
            self._show_view(self._current_view)

    def _highlight_nav(self, active_id: str | None) -> None:
        for vid, btn in self._nav_buttons.items():
            btn.configure(fg_color=PALETTE["card"] if vid == active_id else "transparent")

    def _show_view(self, view_id: str) -> None:
        self._current_view = view_id
        self._highlight_nav(view_id)
        if view_id == "dashboard":
            self._render_dashboard()
        elif view_id == "reports":
            self._render_reports()
        elif view_id == "settings":
            self._render_settings()
        else:
            cat = next((c for c in CATEGORIES if c["id"] == view_id), None)
            title = f"{cat['icon']} {cat['label']}" if cat else view_id
            self._render_actions(
                title, filter_actions(category_id=view_id, mode=self._selected_mode())
            )

    def _render_dashboard(self) -> None:
        self._clear_content()
        ctk.CTkLabel(
            self.content,
            text="Tableau de bord",
            font=(MONO_FONT, 18, "bold"),
            text_color=PALETTE["text"],
            anchor="w",
        ).pack(fill="x", pady=(4, 12))

        reports = list_reports(self.output_root, self.toolkit_dir)
        self._known_report_count = len(reports)
        self._update_reports_badge()
        admin_count = sum(1 for a in ACTIONS if a["admin"])

        stats = ctk.CTkFrame(self.content, fg_color="transparent")
        stats.pack(fill="x", pady=(0, 16))
        for idx, (label, val, color) in enumerate(
            (
                ("Scripts intégrés", str(len(ACTIONS)), PALETTE["accent"]),
                ("Scripts Admin (UAC)", str(admin_count), PALETTE["yellow"]),
                ("Rapports disponibles", str(len(reports)), PALETTE["green"]),
                ("Catégories", str(len(CATEGORIES)), PALETTE["purple"]),
            )
        ):
            card = ctk.CTkFrame(stats, fg_color=PALETTE["card"], border_color=PALETTE["border"], border_width=1)
            card.grid(row=0, column=idx, sticky="ew", padx=(0 if idx == 0 else 8, 0))
            stats.grid_columnconfigure(idx, weight=1)
            ctk.CTkLabel(card, text=val, font=(MONO_FONT, 24, "bold"), text_color=color).pack(pady=(14, 2))
            ctk.CTkLabel(card, text=label, font=(MONO_FONT, 10), text_color=PALETTE["muted"]).pack(pady=(0, 12))

        ctk.CTkLabel(
            self.content,
            text="Accès rapide — Diagnostics fréquents",
            font=(MONO_FONT, 13, "bold"),
            text_color=PALETTE["text"],
            anchor="w",
        ).pack(fill="x", pady=(4, 8))

        for aid in FAVORITE_IDS:
            action = get_action(aid)
            if action:
                self._render_action_card(action)

    def _render_actions(self, title: str, actions: list[dict[str, Any]]) -> None:
        self._clear_content()
        ctk.CTkLabel(
            self.content,
            text=f"{title}  ({len(actions)})",
            font=(MONO_FONT, 17, "bold"),
            text_color=PALETTE["text"],
            anchor="w",
        ).pack(fill="x", pady=(4, 12))

        if os.name == "nt" and not is_admin():
            banner = ctk.CTkFrame(
                self.content,
                fg_color=PALETTE["card"],
                border_color=PALETTE["yellow"],
                border_width=1,
            )
            banner.pack(fill="x", pady=(0, 10))
            ctk.CTkLabel(
                banner,
                text="Mode Standard actif : les scripts marqués Admin UAC sont verrouillés. "
                "Cliquez sur « Relancer en Administrateur » pour les débloquer.",
                font=(MONO_FONT, 10),
                text_color=PALETTE["yellow"],
                anchor="w",
                wraplength=820,
                justify="left",
            ).pack(fill="x", padx=12, pady=8)

        if not actions:
            ctk.CTkLabel(
                self.content,
                text="Aucun script ne correspond à cette recherche.",
                font=(MONO_FONT, 12),
                text_color=PALETTE["muted"],
            ).pack(pady=30)
            return

        for action in actions:
            self._render_action_card(action)

    def _render_action_card(self, action: dict[str, Any]) -> None:
        card = ctk.CTkFrame(
            self.content,
            fg_color=PALETTE["card"],
            border_color=PALETTE["border"],
            border_width=1,
            corner_radius=8,
        )
        card.pack(fill="x", pady=5)

        left = ctk.CTkFrame(card, fg_color="transparent")
        left.pack(side="left", fill="both", expand=True, padx=14, pady=11)

        title_row = ctk.CTkFrame(left, fg_color="transparent")
        title_row.pack(fill="x")
        ctk.CTkLabel(
            title_row,
            text=action["label"],
            font=(MONO_FONT, 13, "bold"),
            text_color=PALETTE["text"],
        ).pack(side="left")

        mode_color, mode_label = MODE_BADGE.get(
            action.get("mode", "modify"), (PALETTE["yellow"], "✏ Modification")
        )
        ctk.CTkLabel(
            title_row,
            text=mode_label,
            font=(MONO_FONT, 9, "bold"),
            text_color=mode_color,
            fg_color=PALETTE["bg"],
            corner_radius=4,
            padx=6,
            pady=2,
        ).pack(side="left", padx=(10, 4))

        risk_color, risk_label = RISK_BADGE.get(action["risk"], (PALETTE["yellow"], "Moyen"))
        ctk.CTkLabel(
            title_row,
            text=f"Risque : {risk_label}",
            font=(MONO_FONT, 9, "bold"),
            text_color=risk_color,
            fg_color=PALETTE["bg"],
            corner_radius=4,
            padx=6,
            pady=2,
        ).pack(side="left", padx=4)

        if action.get("admin"):
            ctk.CTkLabel(
                title_row,
                text="Admin UAC",
                font=(MONO_FONT, 9, "bold"),
                text_color=PALETTE["yellow"],
                fg_color=PALETTE["bg"],
                corner_radius=4,
                padx=6,
                pady=2,
            ).pack(side="left", padx=4)

        if action.get("interactive"):
            ctk.CTkLabel(
                title_row,
                text="Interactif",
                font=(MONO_FONT, 9, "bold"),
                text_color=PALETTE["purple"],
                fg_color=PALETTE["bg"],
                corner_radius=4,
                padx=6,
                pady=2,
            ).pack(side="left", padx=4)

        ctk.CTkLabel(
            left,
            text=action["desc"],
            font=(MONO_FONT, 10),
            text_color=PALETTE["muted"],
            anchor="w",
            wraplength=760,
            justify="left",
        ).pack(fill="x", pady=(4, 2))
        ctk.CTkLabel(
            left,
            text=action["script"],
            font=(MONO_FONT, 9),
            text_color=PALETTE["accent"],
            anchor="w",
        ).pack(fill="x")

        admin_locked = bool(action.get("admin")) and os.name == "nt" and not is_admin()
        ctk.CTkButton(
            card,
            text="🔒 Admin requis" if admin_locked else "Exécuter",
            width=126 if admin_locked else 108,
            height=34,
            state="disabled" if admin_locked else "normal",
            fg_color=PALETTE["hover"] if admin_locked else PALETTE["blue"],
            hover_color="#388BFD",
            text_color=PALETTE["muted"] if admin_locked else "#FFFFFF",
            font=(MONO_FONT, 11, "bold"),
            command=lambda act=action: self._launch_action(act),
        ).pack(side="right", padx=14)

    def _render_reports(self) -> None:
        self._clear_content()
        top = ctk.CTkFrame(self.content, fg_color="transparent")
        top.pack(fill="x", pady=(4, 12))
        ctk.CTkLabel(
            top,
            text="📄 Rapports & Journaux générés",
            font=(MONO_FONT, 17, "bold"),
            text_color=PALETTE["text"],
        ).pack(side="left")
        ctk.CTkButton(
            top,
            text="Ouvrir le dossier",
            width=140,
            fg_color=PALETTE["card"],
            hover_color=PALETTE["hover"],
            command=lambda: self._open_path_feedback(self.output_root / "Reports"),
        ).pack(side="right", padx=(6, 0))
        ctk.CTkButton(
            top,
            text="↻ Actualiser",
            width=105,
            fg_color=PALETTE["blue"],
            hover_color="#388BFD",
            command=self._render_reports,
        ).pack(side="right")

        reports = list_reports(self.output_root, self.toolkit_dir)
        self._known_report_count = len(reports)
        self._update_reports_badge()

        if not reports:
            ctk.CTkLabel(
                self.content,
                text="Aucun rapport trouvé pour le moment.\nExécutez un diagnostic pour générer un fichier HTML, CSV, JSON ou ZIP.",
                font=(MONO_FONT, 11),
                text_color=PALETTE["muted"],
            ).pack(pady=36)
            return

        for item in reports:
            row = ctk.CTkFrame(
                self.content,
                fg_color=PALETTE["card"],
                border_color=PALETTE["border"],
                border_width=1,
            )
            row.pack(fill="x", pady=3)
            dt = datetime.fromtimestamp(item["mtime"]).strftime("%d/%m/%Y %H:%M")
            info = ctk.CTkFrame(row, fg_color="transparent")
            info.pack(side="left", fill="x", expand=True, padx=12, pady=8)
            ctk.CTkLabel(
                info,
                text=item["name"],
                font=(MONO_FONT, 11, "bold"),
                text_color=PALETTE["text"],
                anchor="w",
            ).pack(fill="x")
            ctk.CTkLabel(
                info,
                text=f"{item['ext'].lstrip('.').upper()}  •  {_fmt_size(item['size_bytes'])}  •  {dt}  •  {item['path'].parent}",
                font=(MONO_FONT, 9),
                text_color=PALETTE["muted"],
                anchor="w",
            ).pack(fill="x")
            ctk.CTkButton(
                row,
                text="Ouvrir",
                width=84,
                height=30,
                fg_color=PALETTE["blue"],
                hover_color="#388BFD",
                command=lambda p=item["path"]: self._open_path_feedback(p),
            ).pack(side="right", padx=12)

    def _render_settings(self) -> None:
        self._clear_content()
        ctk.CTkLabel(
            self.content,
            text="⚙️ Paramètres",
            font=(MONO_FONT, 17, "bold"),
            text_color=PALETTE["text"],
            anchor="w",
        ).pack(fill="x", pady=(4, 14))

        card = ctk.CTkFrame(self.content, fg_color=PALETTE["card"], border_color=PALETTE["border"], border_width=1)
        card.pack(fill="x", pady=4)

        ctk.CTkLabel(
            card,
            text="Dossier de sortie des rapports (ESN_TOOLKIT_ROOT)",
            font=(MONO_FONT, 11, "bold"),
            text_color=PALETTE["text"],
            anchor="w",
        ).pack(fill="x", padx=16, pady=(14, 4))
        out_row = ctk.CTkFrame(card, fg_color="transparent")
        out_row.pack(fill="x", padx=16, pady=(0, 12))
        out_entry = ctk.CTkEntry(out_row, fg_color=PALETTE["bg"], border_color=PALETTE["border"])
        out_entry.insert(0, str(self.output_root))
        out_entry.pack(side="left", fill="x", expand=True, padx=(0, 8))
        ctk.CTkButton(
            out_row,
            text="Parcourir",
            width=100,
            command=lambda: self._pick_dir(out_entry),
        ).pack(side="right")

        ctk.CTkLabel(
            card,
            text="Dossier des scripts PowerShell (optionnel, vide = intégré au .exe / dépôt)",
            font=(MONO_FONT, 11, "bold"),
            text_color=PALETTE["text"],
            anchor="w",
        ).pack(fill="x", padx=16, pady=(4, 4))
        tk_row = ctk.CTkFrame(card, fg_color="transparent")
        tk_row.pack(fill="x", padx=16, pady=(0, 12))
        frozen = bool(getattr(sys, "frozen", False))
        tk_entry = ctk.CTkEntry(tk_row, fg_color=PALETTE["bg"], border_color=PALETTE["border"])
        if self.config_data["toolkit_override"]:
            tk_entry.insert(0, self.config_data["toolkit_override"])
        if frozen:
            tk_entry.configure(state="disabled")
        tk_entry.pack(side="left", fill="x", expand=True, padx=(0, 8))
        ctk.CTkButton(
            tk_row,
            text="Parcourir",
            width=100,
            state="disabled" if frozen else "normal",
            command=lambda: self._pick_dir(tk_entry),
        ).pack(side="right")
        ctk.CTkLabel(
            card,
            text=f"Source active : {self.toolkit_dir}" + (" (scripts embarqués)" if frozen else ""),
            font=(MONO_FONT, 9),
            text_color=PALETTE["muted"],
            anchor="w",
        ).pack(fill="x", padx=16, pady=(0, 12))

        ctk.CTkLabel(
            card,
            text="Moteur PowerShell",
            font=(MONO_FONT, 11, "bold"),
            text_color=PALETTE["text"],
            anchor="w",
        ).pack(fill="x", padx=16, pady=(4, 4))
        shell_var = tk.StringVar(value=self.config_data["ps_shell"])
        ctk.CTkOptionMenu(
            card,
            variable=shell_var,
            values=["auto", "powershell", "pwsh"],
            fg_color=PALETTE["bg"],
            button_color=PALETTE["blue"],
            width=200,
        ).pack(anchor="w", padx=16, pady=(0, 16))

        def save() -> None:
            new_out = out_entry.get().strip()
            new_tk = "" if frozen else tk_entry.get().strip()
            if new_tk and not Path(new_tk).expanduser().is_dir():
                messagebox.showerror("Dossier invalide", f"Introuvable : {new_tk}", parent=self)
                return
            self.output_root = Path(new_out).expanduser() if new_out else get_default_output_root()
            try:
                ensure_output_dirs(self.output_root)
                self.config_data = {
                    "output_root": str(self.output_root),
                    "toolkit_override": new_tk,
                    "ps_shell": shell_var.get(),
                }
                save_config(self.config_data)
            except OSError as exc:
                messagebox.showerror(
                    "Enregistrement impossible",
                    f"Dossier ou configuration inaccessible :\n{exc}",
                    parent=self,
                )
                return
            self.toolkit_dir = get_toolkit_dir(new_tk or None)
            self.console.append(f"Paramètres sauvegardés (sortie : {self.output_root}).", "success")

        ctk.CTkButton(
            self.content,
            text="💾 Enregistrer",
            width=150,
            fg_color=PALETTE["blue"],
            hover_color="#388BFD",
            command=save,
        ).pack(anchor="w", pady=12)

    def _pick_dir(self, entry: ctk.CTkEntry) -> None:
        chosen = filedialog.askdirectory(title="Choisir un dossier")
        if chosen:
            entry.delete(0, "end")
            entry.insert(0, chosen)

    def _launch_action(self, action: dict[str, Any]) -> None:
        if self.runner.is_running:
            self.console.append("Une action est déjà en cours. Patientez ou cliquez sur Annuler.", "warning")
            return

        admin_locked = bool(action.get("admin")) and os.name == "nt" and not is_admin()
        if admin_locked:
            self.console.append(
                "Script réservé au mode Administrateur — utilisez « Relancer en Administrateur ».",
                "warning",
            )
            return

        params: dict[str, Any] = {}
        if action.get("params") or action.get("confirm"):
            dlg = ActionDialog(self, action)
            self.wait_window(dlg)
            if dlg.result is None:
                return
            params = dlg.result

        if needs_strong_confirm(action, params):
            if not messagebox.askyesno(
                "⚠ Confirmation — Modification réelle du poste",
                "AutoFix / Fix est actif HORS simulation.\n\n"
                "Les remédiations vont s'appliquer réellement : fermeture possible d'Outlook, "
                "Teams et OneDrive, purge du spooler et des caches, reset Winsock / Windows Update.\n\n"
                "Confirmez-vous l'application sur ce poste ?",
                icon="warning",
                default="no",
                parent=self,
            ):
                self.console.append("Remédiation annulée par l'utilisateur.", "warning")
                return
            params["Force"] = True  # confirmation GUI accordée : évite le Read-Host bloquant

        ok, err = self.runner.start(
            action,
            toolkit_dir=self.toolkit_dir,
            output_root=self.output_root,
            params=params,
            ps_shell=self.config_data["ps_shell"],
        )
        if not ok and err:
            messagebox.showerror("Lancement impossible", err, parent=self)

    def _relaunch_admin(self) -> None:
        if self.runner.is_running:
            self.console.append("Relance impossible pendant l'exécution d'un script.", "warning")
            return
        ok, err = request_elevation()
        if ok:
            self.destroy()
        else:
            messagebox.showerror("Élévation UAC", err, parent=self)

    def _open_path_feedback(self, path: Path) -> None:
        ok, err = open_path(path)
        if not ok:
            messagebox.showerror("Ouverture impossible", err, parent=self)

    def _update_reports_badge(self) -> None:
        if hasattr(self, "reports_nav_btn"):
            self.reports_nav_btn.configure(text=f"📄  Rapports ({self._known_report_count})")

    def _poll_queue(self) -> None:
        try:
            while True:
                evt = self.log_queue.get_nowait()
                etype = evt.get("type")
                if etype == "started":
                    self._run_started_at = time.monotonic()
                    self._run_label = evt.get("label", "")
                    self.console.stop_btn.configure(state="normal")
                    if self.admin_btn is not None:
                        self.admin_btn.configure(state="disabled")
                    self.console.status_lbl.configure(
                        text=f"En cours : {self._run_label}",
                        text_color=PALETTE["accent"],
                    )
                elif etype == "log":
                    self.console.append(evt.get("msg", ""), evt.get("level", "output"))
                elif etype == "done":
                    self._run_started_at = None
                    self.console.stop_btn.configure(state="disabled")
                    if self.admin_btn is not None:
                        self.admin_btn.configure(state="normal")
                    rc = evt.get("returncode")
                    if evt.get("cancelled"):
                        self.console.status_lbl.configure(text="Annulé", text_color=PALETTE["yellow"])
                    elif rc == 0:
                        self.console.status_lbl.configure(text="Prêt — dernière exécution OK", text_color=PALETTE["green"])
                    else:
                        self.console.status_lbl.configure(text=f"Terminé (code {rc})", text_color=PALETTE["yellow"])

                    new_count = len(list_reports(self.output_root, self.toolkit_dir))
                    if new_count > self._known_report_count:
                        diff = new_count - self._known_report_count
                        self.console.append(
                            f"📄 {diff} nouveau(x) rapport(s) détecté(s) — onglet Rapports.",
                            "info",
                        )
                    self._known_report_count = new_count
                    self._update_reports_badge()
                    if self._current_view == "reports":
                        self._render_reports()
        except queue.Empty:
            pass

        if self._run_started_at is not None:
            elapsed = time.monotonic() - self._run_started_at
            self.console.status_lbl.configure(
                text=f"En cours : {self._run_label} ({elapsed:.0f}s)"
            )
        self.after(50, self._poll_queue)

    def _on_close(self) -> None:
        if self.runner.is_running:
            if not messagebox.askyesno(
                "Exécution en cours",
                "Un script est toujours en cours d'exécution.\nArrêter le processus et quitter ?",
                parent=self,
            ):
                return
            self.runner.stop()
        self.destroy()


def main() -> None:
    app = ESNToolkitApp()
    app.mainloop()


if __name__ == "__main__":
    main()
