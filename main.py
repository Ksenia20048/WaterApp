import os
import sqlite3
from datetime import datetime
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
from kivy.properties import StringProperty, NumericProperty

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
class WaterLog:
    id: int | None
    user_id: int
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
        CREATE TABLE IF NOT EXISTS water_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            volume_ml INTEGER NOT NULL,
            logged_at TEXT NOT NULL,
            FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
        );
        """)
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

    def insert_log(self, log: WaterLog):
        self.conn.execute(
            "INSERT INTO water_logs (user_id, volume_ml, logged_at) VALUES (?, ?, ?)",
            (log.user_id, log.volume_ml, log.logged_at))
        self.conn.commit()

    def get_total_today(self, user_id: int) -> int:
        today = datetime.now().strftime("%Y-%m-%d")
        r = self.conn.execute(
            "SELECT SUM(volume_ml) FROM water_logs WHERE user_id = ? AND logged_at LIKE ?",
            (user_id, today + "%")).fetchone()
        return r[0] if r[0] else 0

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
            self.app.show_error("Заполните все поля")
            return
        try:
            weight = float(weight_text)
        except ValueError:
            self.app.show_error("Неверный вес")
            return
        
        goal = User.calculate_goal(weight, "medium")
        user = User(None, name, weight, "medium", goal, datetime.now().isoformat())
        self.app.db.insert_user(user)
        self.app.user = self.app.db.get_user()
        self.app.go_home()

class HomeScreen(MDScreen):
    total_text = StringProperty("0 мл")
    progress = NumericProperty(0)

    def __init__(self, app, **kwargs):
        super().__init__(**kwargs)
        self.app = app
        layout = MDBoxLayout(orientation='vertical', padding=20, spacing=10)
        
        self.title_label = MDLabel(text="Привет!", font_style="H5")
        layout.add_widget(self.title_label)
        
        self.total_label = MDLabel(text="0 мл", font_style="H3", halign="center")
        layout.add_widget(self.total_label)
        
        btn = MDRaisedButton(text="Выпить 250 мл", pos_hint={"center_x": 0.5}, on_release=self.add_water)
        layout.add_widget(btn)
        self.add_widget(layout)

    def refresh(self):
        if not self.app.user: return
        self.title_label.text = f"Привет, {self.app.user.name}"
        total = self.app.db.get_total_today(self.app.user.id)
        self.total_label.text = f"{total} / {self.app.user.daily_goal_ml} мл"

    def add_water(self, instance):
        if not self.app.user: return
        log = WaterLog(None, self.app.user.id, 250, datetime.now().isoformat())
        self.app.db.insert_log(log)
        self.refresh()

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
        return self.sm

    def go_home(self):
        self.home.refresh()
        self.sm.current = "home"

    def show_error(self, text):
        dialog = MDDialog(title="Ошибка", text=text, buttons=[MDFlatButton(text="OK", on_release=lambda x: dialog.dismiss())])
        dialog.open()

if __name__ == "__main__":
    WaterApp().run()
