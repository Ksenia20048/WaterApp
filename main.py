import os
import sqlite3
from datetime import datetime, timedelta
from dataclasses import dataclass
from kivymd.app import MDApp
from kivymd.uix.screenmanager import MDScreenManager
from kivymd.uix.screen import MDScreen
from kivymd.uix.boxlayout import MDBoxLayout
from kivymd.uix.label import MDLabel
from kivymd.uix.button import MDRaisedButton, MDFlatButton
from kivymd.uix.textfield import MDTextField
from kivymd.uix.dialog import MDDialog
from kivymd.uix.list import OneLineListItem
from kivymd.uix.menu import MDDropdownMenu
from kivy.properties import StringProperty
from kivy.clock import Clock

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "water_tracker.db")

@dataclass
class User:
    id: int | None
    name: str
    weight_kg: float
    activity_level: str
    daily_goal_ml: int
    created_at: str

    @staticmethod
    def calculate_goal(weight_kg: float, activity: str) -> int:
        coeff = {"low": 1.0, "medium": 1.1, "high": 1.2}.get(activity, 1.0)
        return int(round(weight_kg * 30 * coeff))

@dataclass
class Drink:
    id: int
    name: str
    volume_ml: int
    hydration_coeff: float

@dataclass
class WaterLog:
    id: int | None
    user_id: int
    drink_id: int
    volume_ml: int
    logged_at: str

class Database:
    def __init__(self, path: str = DB_PATH):
        self.conn = sqlite3.connect(path)
        self.conn.row_factory = sqlite3.Row
        self._create()

    def _create(self):
        self.conn.executescript("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            weight_kg REAL NOT NULL,
            activity_level TEXT NOT NULL,
            daily_goal_ml INTEGER NOT NULL,
            created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS drinks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            volume_ml INTEGER NOT NULL,
            hydration_coeff REAL NOT NULL
        );
        CREATE TABLE IF NOT EXISTS water_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            drink_id INTEGER NOT NULL,
            volume_ml INTEGER NOT NULL,
            logged_at TEXT NOT NULL,
            FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
            FOREIGN KEY (drink_id) REFERENCES drinks(id) ON DELETE CASCADE
        );
        """)
        self.conn.commit()
        self._seed_drinks()

    def _seed_drinks(self):
        if self.conn.execute("SELECT COUNT(*) FROM drinks").fetchone()[0] == 0:
            drinks = [
                ("Вода", 250, 1.0),
                ("Чай", 200, 0.9),
                ("Кофе", 150, 0.8),
                ("Сок", 250, 0.85),
                ("Смузи", 300, 0.8)
            ]
            self.conn.executemany("INSERT INTO drinks (name, volume_ml, hydration_coeff) VALUES (?, ?, ?)", drinks)
            self.conn.commit()

    def insert_user(self, u: User) -> int:
        cur = self.conn.execute(
            "INSERT INTO users (name, weight_kg, activity_level, daily_goal_ml, created_at) VALUES (?, ?, ?, ?, ?)",
            (u.name, u.weight_kg, u.activity_level, u.daily_goal_ml, u.created_at))
        self.conn.commit()
        return cur.lastrowid

    def get_user(self) -> User | None:
        r = self.conn.execute("SELECT * FROM users LIMIT 1").fetchone()
        if not r: return None
        return User(r["id"], r["name"], r["weight_kg"], r["activity_level"], r["daily_goal_ml"], r["created_at"])

    def get_drinks(self) -> list[Drink]:
        return [Drink(r["id"], r["name"], r["volume_ml"], r["hydration_coeff"]) 
                for r in self.conn.execute("SELECT * FROM drinks")]

    def insert_log(self, log: WaterLog):
        self.conn.execute(
            "INSERT INTO water_logs (user_id, drink_id, volume_ml, logged_at) VALUES (?, ?, ?, ?)",
            (log.user_id, log.drink_id, log.volume_ml, log.logged_at))
        self.conn.commit()

    def get_today_logs(self, user_id: int) -> list[dict]:
        today = datetime.now().strftime("%Y-%m-%d")
        query = """
            SELECT w.volume_ml, w.logged_at, d.name, d.hydration_coeff 
            FROM water_logs w
            JOIN drinks d ON w.drink_id = d.id
            WHERE w.user_id = ? AND w.logged_at LIKE ?
            ORDER BY w.logged_at DESC
        """
        rows = self.conn.execute(query, (user_id, today + "%")).fetchall()
        return [dict(r) for r in rows]

    def get_total_today(self, user_id: int) -> int:
        logs = self.get_today_logs(user_id)
        return int(sum(log["volume_ml"] * log["hydration_coeff"] for log in logs))

    def get_last_log_time(self, user_id: int) -> datetime | None:
        r = self.conn.execute(
            "SELECT logged_at FROM water_logs WHERE user_id = ? ORDER BY logged_at DESC LIMIT 1",
            (user_id,)).fetchone()
        if r: return datetime.fromisoformat(r["logged_at"])
        return None

class OnboardingScreen(MDScreen):
    def __init__(self, app, **kwargs):
        super().__init__(**kwargs)
        self.app = app
        layout = MDBoxLayout(orientation='vertical', padding=20, spacing=10)
        layout.add_widget(MDLabel(text="Настройка профиля", halign="center", font_style="H5"))
        
        self.name_field = MDTextField(hint_text="Имя", mode="rectangle")
        self.weight_field = MDTextField(hint_text="Вес (кг)", input_filter="float", text="70", mode="rectangle")
        
        layout.add_widget(self.name_field)
        layout.add_widget(self.weight_field)
        
        btn = MDRaisedButton(text="Начать", pos_hint={"center_x": 0.5}, on_release=self.save)
        layout.add_widget(btn)
        self.add_widget(layout)

    def save(self, instance):
        name = self.name_field.text.strip()
        weight_text = self.weight_field.text.replace(",", ".").strip()
        if not name or not weight_text:
            self.app.show_dialog("Ошибка", "Заполните все поля")
            return
        try:
            weight = float(weight_text)
        except ValueError:
            self.app.show_dialog("Ошибка", "Неверный вес")
            return
        
        goal = User.calculate_goal(weight, "medium")
        user = User(None, name, weight, "medium", goal, datetime.now().isoformat())
        self.app.db.insert_user(user)
        self.app.user = self.app.db.get_user()
        self.app.go_home()

class HomeScreen(MDScreen):
    total_text = StringProperty("0 мл")
    progress_text = StringProperty("0%")

    def __init__(self, app, **kwargs):
        super().__init__(**kwargs)
        self.app = app
        self.layout = MDBoxLayout(orientation='vertical', padding=20, spacing=10)
        
        self.title_label = MDLabel(text="Привет!", font_style="H5")
        self.layout.add_widget(self.title_label)
        
        self.progress_label = MDLabel(text="0%", font_style="H2", halign="center", theme_text_color="Custom", text_color=(0.2, 0.5, 0.9, 1))
        self.layout.add_widget(self.progress_label)
        
        self.total_label = MDLabel(text="0 / 2000 мл", halign="center")
        self.layout.add_widget(self.total_label)
        
        self.add_btn = MDRaisedButton(text="Добавить напиток", pos_hint={"center_x": 0.5}, on_release=self.open_menu)
        self.layout.add_widget(self.add_btn)
        
        self.history_label = MDLabel(text="История за сегодня", font_style="H6", padding=(0, 20))
        self.layout.add_widget(self.history_label)
        
        self.history_layout = MDBoxLayout(orientation='vertical', spacing=5, size_hint_y=None)
        self.history_layout.bind(minimum_height=self.history_layout.setter('height'))
        self.layout.add_widget(self.history_layout)
        
        self.add_widget(self.layout)
        self.menu = None

    def refresh(self):
        if not self.app.user: return
        self.title_label.text = f"Привет, {self.app.user.name}"
        total = self.app.db.get_total_today(self.app.user.id)
        goal = self.app.user.daily_goal_ml
        percent = min(int((total / goal) * 100), 100) if goal else 0
        
        self.progress_label.text = f"{percent}%"
        self.total_label.text = f"{total} / {goal} мл"
        
        self.history_layout.clear_widgets()
        logs = self.app.db.get_today_logs(self.app.user.id)
        if not logs:
            self.history_layout.add_widget(MDLabel(text="Пока пусто", halign="center"))
        for log in logs:
            time_str = datetime.fromisoformat(log["logged_at"]).strftime("%H:%M")
            text = f"{log['name']} ({log['volume_ml']} мл) - {time_str}"
            item = OneLineListItem(text=text)
            self.history_layout.add_widget(item)

    def open_menu(self):
        drinks = self.app.db.get_drinks()
        menu_items = [{
            "viewclass": "OneLineListItem",
            "text": f"{d.name} ({d.volume_ml} мл)",
            "on_release": lambda x=d: self.add_drink(x),
        } for d in drinks]
        
        self.menu = MDDropdownMenu(
            caller=self.add_btn,
            items=menu_items,
            width_mult=4,
        )
        self.menu.open()

    def add_drink(self, drink: Drink):
        if self.menu: self.menu.dismiss()
        log = WaterLog(None, self.app.user.id, drink.id, drink.volume_ml, datetime.now().isoformat())
        self.app.db.insert_log(log)
        self.refresh()
        self.app.show_dialog("Успех", f"Добавлено: {drink.name} ({drink.volume_ml} мл)")

class WaterApp(MDApp):
    def build(self):
        self.theme_cls.primary_palette = "Blue"
        self.db = Database()
        self.user = self.db.get_user()
        
        self.sm = MDScreenManager()
        self.onboarding = OnboardingScreen(self, name="onboarding")
        self.home = HomeScreen(self, name="home")
        self.sm.add_widget(self.onboarding)
        self.sm.add_widget(self.home)
        
        if self.user:
            self.go_home()
        else:
            self.sm.current = "onboarding"
            
        Clock.schedule_interval(self.check_water_trigger, 30)
        
        return self.sm

    def go_home(self):
        self.home.refresh()
        self.sm.current = "home"

    def check_water_trigger(self, dt):
        if not self.user: return
        last_time = self.db.get_last_log_time(self.user.id)
        now = datetime.now()
        
        if last_time is None:
            self.show_dialog("Напоминание", "Вы еще не пили воду сегодня! Самое время начать.")
        elif (now - last_time) > timedelta(hours=2):
            self.show_dialog("Триггер воды", "Вы давно не пили! Пожалуйста, выпейте стакан воды.")

    def show_dialog(self, title, text):
        if hasattr(self, '_current_dialog') and self._current_dialog:
            return
            
        self._current_dialog = MDDialog(
            title=title, 
            text=text, 
            buttons=[MDFlatButton(text="OK", on_release=self.close_dialog)]
        )
        self._current_dialog.open()

    def close_dialog(self, *args):
        if hasattr(self, '_current_dialog') and self._current_dialog:
            self._current_dialog.dismiss()
            self._current_dialog = None

if __name__ == "__main__":
    WaterApp().run()
