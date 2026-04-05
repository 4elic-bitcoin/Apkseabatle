"""
Морской Бой - Мобильная версия v5.6
Игра на 2 Android телефона по Wi-Fi
"""

from kivy.app import App
from kivy.uix.screenmanager import ScreenManager, Screen
from kivy.uix.gridlayout import GridLayout
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.textinput import TextInput
from kivy.uix.popup import Popup
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.graphics import Color, Rectangle, Line
from kivy.utils import get_color_from_hex

import socket
import threading
import json
import random
from queue import Queue, Empty
from enum import Enum
from dataclasses import dataclass
from typing import List, Tuple, Optional

# ================== КОНСТАНТЫ ==================

GRID_SIZE = 10
DEFAULT_PORT = 5555
SHIPS = [4, 3, 3, 2, 2, 2, 1, 1, 1, 1]

# Цвета
COLOR_WATER = get_color_from_hex('#1E90FF')
COLOR_SHIP = get_color_from_hex('#808080')
COLOR_HIT = get_color_from_hex('#FF4500')
COLOR_MISS = get_color_from_hex('#B0B0B0')
COLOR_SUNK = get_color_from_hex('#8B0000')
COLOR_BG = get_color_from_hex('#1C1C2E')
COLOR_BTN = get_color_from_hex('#4A5568')
COLOR_BTN_HOVER = get_color_from_hex('#718096')

# ================== ENUM & DATACLASSES ==================

class MessageType(Enum):
    CONNECT = "connect"
    DISCONNECT = "disconnect"
    PLAYER_ID = "player_id"
    WAITING = "waiting"
    OPPONENT_JOINED = "opponent_joined"
    OPPONENT_LEFT = "opponent_left"
    SHIPS_DATA = "ships_data"
    SHIPS_READY = "ships_ready"
    OPPONENT_READY = "opponent_ready"
    BOTH_READY = "both_ready"
    YOUR_TURN = "your_turn"
    OPPONENT_TURN = "opponent_turn"
    SHOT = "shot"
    SHOT_RESULT = "shot_result"
    OPPONENT_SHOT = "opponent_shot"
    GAME_OVER = "game_over"
    ERROR = "error"

class CellState(Enum):
    EMPTY = 0
    SHIP = 1
    HIT = 2
    MISS = 3
    SUNK = 4

class GameMode(Enum):
    SERVER = "server"
    CLIENT = "client"

@dataclass
class Ship:
    x: int
    y: int
    size: int
    horizontal: bool
    hits: int = 0

    def get_cells(self) -> List[Tuple[int, int]]:
        return [(self.x + i, self.y) if self.horizontal else (self.x, self.y + i) 
                for i in range(self.size)]

    def is_sunk(self) -> bool:
        return self.hits >= self.size

# ================== КЛАССЫ ИГРОВОЙ ЛОГИКИ ==================

class Board:
    def __init__(self):
        self.grid = [[CellState.EMPTY for _ in range(GRID_SIZE)] for _ in range(GRID_SIZE)]
        self.ships: List[Ship] = []
        self.shots_received = set()

    def can_place_ship(self, x, y, size, horizontal):
        for i in range(size):
            nx, ny = (x + i, y) if horizontal else (x, y + i)
            if not (0 <= nx < GRID_SIZE and 0 <= ny < GRID_SIZE):
                return False
            # Проверка соседних клеток
            for dx in range(-1, 2):
                for dy in range(-1, 2):
                    cx, cy = nx + dx, ny + dy
                    if 0 <= cx < GRID_SIZE and 0 <= cy < GRID_SIZE:
                        if self.grid[cy][cx] == CellState.SHIP:
                            return False
        return True

    def place_ship(self, x, y, size, horizontal):
        if not self.can_place_ship(x, y, size, horizontal):
            return False
        ship = Ship(x, y, size, horizontal)
        self.ships.append(ship)
        for cell_x, cell_y in ship.get_cells():
            self.grid[cell_y][cell_x] = CellState.SHIP
        return True

    def auto_place_ships(self):
        """Автоматическая расстановка кораблей"""
        self.grid = [[CellState.EMPTY for _ in range(GRID_SIZE)] for _ in range(GRID_SIZE)]
        self.ships = []
        
        for ship_size in SHIPS:
            placed = False
            for _ in range(1000):  # Максимум попыток
                x = random.randint(0, GRID_SIZE - 1)
                y = random.randint(0, GRID_SIZE - 1)
                horizontal = random.choice([True, False])
                if self.place_ship(x, y, ship_size, horizontal):
                    placed = True
                    break
            if not placed:
                # Если не удалось разместить - начинаем заново
                return self.auto_place_ships()

    def receive_shot(self, x: int, y: int) -> Tuple[bool, bool, Optional[Ship]]:
        """Обработка выстрела"""
        if (x, y) in self.shots_received:
            return False, False, None
        
        self.shots_received.add((x, y))
        
        if self.grid[y][x] == CellState.SHIP:
            self.grid[y][x] = CellState.HIT
            for ship in self.ships:
                if (x, y) in ship.get_cells():
                    ship.hits += 1
                    if ship.is_sunk():
                        self.mark_sunk(ship)
                        return True, True, ship
                    return True, False, ship
        else:
            self.grid[y][x] = CellState.MISS
        
        return False, False, None

    def mark_sunk(self, ship: Ship):
        """Отметить потопленный корабль"""
        for cell_x, cell_y in ship.get_cells():
            self.grid[cell_y][cell_x] = CellState.SUNK
            # Отметить соседние клетки как промахи
            for dx in range(-1, 2):
                for dy in range(-1, 2):
                    nx, ny = cell_x + dx, cell_y + dy
                    if 0 <= nx < GRID_SIZE and 0 <= ny < GRID_SIZE:
                        if self.grid[ny][nx] == CellState.EMPTY:
                            self.grid[ny][nx] = CellState.MISS

    def mark_enemy_shot(self, x, y, hit, sunk=False, ship_cells=None):
        """Отметить результат нашего выстрела"""
        self.shots_received.add((x, y))
        if hit:
            self.grid[y][x] = CellState.HIT
            if sunk and ship_cells:
                for cx, cy in ship_cells:
                    self.grid[cy][cx] = CellState.SUNK
                    for dx in range(-1, 2):
                        for dy in range(-1, 2):
                            nx, ny = cx + dx, cy + dy
                            if 0 <= nx < GRID_SIZE and 0 <= ny < GRID_SIZE:
                                if self.grid[ny][nx] == CellState.EMPTY:
                                    self.grid[ny][nx] = CellState.MISS
        else:
            self.grid[y][x] = CellState.MISS

    def get_ships_data(self):
        return [{"x": s.x, "y": s.y, "size": s.size, "horizontal": s.horizontal} 
                for s in self.ships]

    def all_ships_sunk(self) -> bool:
        return all(ship.is_sunk() for ship in self.ships)

# ================== СЕТЕВОЙ МОДУЛЬ ==================

class NetworkManager:
    def __init__(self):
        self.socket = None
        self.server_socket = None
        self.connected = False
        self.is_server = False
        self.message_queue = Queue()
        self.running = False
        self.client_conn = None

    def start_server(self, port=DEFAULT_PORT):
        """Запустить сервер (ожидание подключения)"""
        try:
            self.server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self.server_socket.bind(('0.0.0.0', port))
            self.server_socket.listen(1)
            self.is_server = True
            self.running = True
            
            # Ожидание подключения в отдельном потоке
            threading.Thread(target=self._accept_connection, daemon=True).start()
            return True
        except Exception as e:
            print(f"[SERVER] Ошибка: {e}")
            return False

    def _accept_connection(self):
        """Принять подключение клиента"""
        try:
            self.client_conn, addr = self.server_socket.accept()
            self.socket = self.client_conn
            self.connected = True
            print(f"[SERVER] Подключился клиент: {addr}")
            
            # Отправляем приветствие
            self.send(MessageType.OPPONENT_JOINED)
            
            # Кладём сообщение в СВОЮ очередь, чтобы переключить экран Сервера на PlacementScreen
            self.message_queue.put({"type": MessageType.OPPONENT_JOINED.value, "data": {}})
            
            # Запускаем прием сообщений
            threading.Thread(target=self._receive_loop, daemon=True).start()
        except Exception as e:
            print(f"[SERVER] Ошибка подключения: {e}")

    def connect_to_server(self, host, port=DEFAULT_PORT):
        """Подключиться к серверу"""
        try:
            self.socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.socket.settimeout(10)
            self.socket.connect((host, port))
            self.socket.settimeout(None)
            self.connected = True
            self.running = True
            self.is_server = False
            
            print(f"[CLIENT] Подключено к {host}:{port}")
            
            # Запускаем прием сообщений
            threading.Thread(target=self._receive_loop, daemon=True).start()
            return True
        except Exception as e:
            print(f"[CLIENT] Ошибка: {e}")
            return False

    def send(self, msg_type: MessageType, data: dict = None):
        """Отправить сообщение"""
        if not self.connected or not self.socket:
            return False
        try:
            message = {"type": msg_type.value, "data": data or {}}
            json_msg = json.dumps(message) + "\n"
            self.socket.sendall(json_msg.encode('utf-8'))
            return True
        except Exception as e:
            print(f"[NET] Ошибка отправки: {e}")
            self.connected = False
            return False

    def _receive_loop(self):
        """Прием сообщений"""
        buffer = ""
        while self.running and self.connected:
            try:
                data = self.socket.recv(4096).decode('utf-8')
                if not data:
                    break
                
                buffer += data
                while "\n" in buffer:
                    line, buffer = buffer.split("\n", 1)
                    if line.strip():
                        try:
                            msg = json.loads(line)
                            self.message_queue.put(msg)
                        except json.JSONDecodeError:
                            pass
            except Exception as e:
                print(f"[NET] Ошибка приема: {e}")
                break
        
        self.connected = False
        self.message_queue.put({"type": "disconnect"})

    def get_message(self):
        """Получить сообщение из очереди"""
        try:
            return self.message_queue.get_nowait()
        except Empty:
            return None

    def disconnect(self):
        """Разорвать соединение"""
        self.running = False
        self.connected = False
        if self.socket:
            try:
                self.socket.close()
            except:
                pass
        if self.server_socket:
            try:
                self.server_socket.close()
            except:
                pass

    def get_local_ip(self):
        """Получить локальный IP"""
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.connect(("8.8.8.8", 80))
            ip = s.getsockname()[0]
            s.close()
            return ip
        except:
            return "Не определен"

# ================== ЭКРАНЫ ПРИЛОЖЕНИЯ ==================

class MenuScreen(Screen):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        
        layout = BoxLayout(orientation='vertical', padding=20, spacing=15)
        
        # Заголовок
        title = Label(
            text='[b]МОРСКОЙ БОЙ[/b]',
            markup=True,
            font_size='40sp',
            size_hint=(1, 0.2)
        )
        layout.add_widget(title)
        
        # Кнопки
        btn_server = Button(
            text='Создать игру (Сервер)',
            size_hint=(1, 0.15),
            background_color=COLOR_BTN
        )
        btn_server.bind(on_press=self.start_server)
        layout.add_widget(btn_server)
        
        btn_client = Button(
            text='Подключиться к игре',
            size_hint=(1, 0.15),
            background_color=COLOR_BTN
        )
        btn_client.bind(on_press=self.connect_to_server)
        layout.add_widget(btn_client)
        
        btn_exit = Button(
            text='Выход',
            size_hint=(1, 0.15),
            background_color=(0.8, 0.2, 0.2, 1)
        )
        btn_exit.bind(on_press=lambda x: App.get_running_app().stop())
        layout.add_widget(btn_exit)
        
        self.add_widget(layout)
    
    def start_server(self, instance):
        app = App.get_running_app()
        app.mode = GameMode.SERVER
        self.manager.current = 'server_wait'
    
    def connect_to_server(self, instance):
        app = App.get_running_app()
        app.mode = GameMode.CLIENT
        self.manager.current = 'client_connect'


class ServerWaitScreen(Screen):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        
        layout = BoxLayout(orientation='vertical', padding=20, spacing=15)
        
        layout.add_widget(Label(
            text='Ожидание подключения...',
            font_size='24sp',
            size_hint=(1, 0.2)
        ))
        
        self.ip_label = Label(
            text='',
            font_size='20sp',
            size_hint=(1, 0.2)
        )
        layout.add_widget(self.ip_label)
        
        self.status_label = Label(
            text='Сообщите партнеру этот IP',
            size_hint=(1, 0.2)
        )
        layout.add_widget(self.status_label)
        
        btn_cancel = Button(
            text='Отмена',
            size_hint=(1, 0.15),
            background_color=(0.8, 0.2, 0.2, 1)
        )
        btn_cancel.bind(on_press=self.cancel)
        layout.add_widget(btn_cancel)
        
        self.add_widget(layout)
    
    def on_enter(self):
        app = App.get_running_app()
        
        # Запуск сервера
        if app.network.start_server():
            ip = app.network.get_local_ip()
            self.ip_label.text = f'Ваш IP: [b]{ip}[/b]\nПорт: {DEFAULT_PORT}'
            self.ip_label.markup = True
        else:
            self.status_label.text = 'Ошибка запуска сервера!'
    
    def cancel(self, instance):
        app = App.get_running_app()
        app.network.disconnect()
        self.manager.current = 'menu'


class ClientConnectScreen(Screen):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        
        layout = BoxLayout(orientation='vertical', padding=20, spacing=15)
        
        layout.add_widget(Label(
            text='Подключение к серверу',
            font_size='24sp',
            size_hint=(1, 0.15)
        ))
        
        layout.add_widget(Label(text='IP адрес сервера:', size_hint=(1, 0.1)))
        
        self.ip_input = TextInput(
            text='192.168.1.100',
            multiline=False,
            size_hint=(1, 0.1),
            font_size='18sp'
        )
        layout.add_widget(self.ip_input)
        
        layout.add_widget(Label(text='Порт:', size_hint=(1, 0.1)))
        
        self.port_input = TextInput(
            text=str(DEFAULT_PORT),
            multiline=False,
            size_hint=(1, 0.1),
            font_size='18sp'
        )
        layout.add_widget(self.port_input)
        
        self.status_label = Label(text='', size_hint=(1, 0.1))
        layout.add_widget(self.status_label)
        
        btn_connect = Button(
            text='Подключиться',
            size_hint=(1, 0.15),
            background_color=COLOR_BTN
        )
        btn_connect.bind(on_press=self.connect)
        layout.add_widget(btn_connect)
        
        btn_back = Button(
            text='Назад',
            size_hint=(1, 0.15),
            background_color=(0.8, 0.2, 0.2, 1)
        )
        btn_back.bind(on_press=lambda x: setattr(self.manager, 'current', 'menu'))
        layout.add_widget(btn_back)
        
        self.add_widget(layout)
    
    def connect(self, instance):
        app = App.get_running_app()
        host = self.ip_input.text
        
        try:
            port = int(self.port_input.text)
        except:
            port = DEFAULT_PORT
        
        self.status_label.text = 'Подключение...'
        
        def do_connect():
            if app.network.connect_to_server(host, port):
                Clock.schedule_once(lambda dt: setattr(self.manager, 'current', 'placement'))
            else:
                Clock.schedule_once(lambda dt: setattr(self.status_label, 'text', 'Ошибка подключения!'))
        
        threading.Thread(target=do_connect, daemon=True).start()


class PlacementScreen(Screen):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        
        main_layout = BoxLayout(orientation='vertical', padding=5, spacing=5)
        
        # Заголовок
        main_layout.add_widget(Label(
            text='Расставьте корабли',
            font_size='24sp',
            size_hint=(1, 0.1)
        ))
        
        # Игровое поле
        grid_layout = GridLayout(cols=10, spacing=2, size_hint=(1, 0.7))
        
        self.cells = []
        for y in range(GRID_SIZE):
            row = []
            for x in range(GRID_SIZE):
                btn = Button(background_color=COLOR_WATER)
                btn.cell_x = x
                btn.cell_y = y
                grid_layout.add_widget(btn)
                row.append(btn)
            self.cells.append(row)
        
        main_layout.add_widget(grid_layout)
        
        # Панель управления
        controls = BoxLayout(orientation='horizontal', size_hint=(1, 0.2), spacing=10)
        
        btn_auto = Button(text='Автоматически', background_color=COLOR_BTN)
        btn_auto.bind(on_press=self.auto_place)
        controls.add_widget(btn_auto)
        
        btn_ready = Button(text='Готово!', background_color=(0.2, 0.8, 0.2, 1))
        btn_ready.bind(on_press=self.ready)
        controls.add_widget(btn_ready)
        
        main_layout.add_widget(controls)
        
        self.add_widget(main_layout)
    
    def on_enter(self):
        self.update_grid()
    
    def auto_place(self, instance):
        app = App.get_running_app()
        app.my_board.auto_place_ships()
        self.update_grid() 
    
    def ready(self, instance):
        app = App.get_running_app()
        
        if len(app.my_board.ships) != len(SHIPS):
            self.show_popup('Ошибка', 'Разместите все корабли!')
            return
        
        # Отправляем данные о кораблях
        app.network.send(MessageType.SHIPS_DATA, {"ships": app.my_board.get_ships_data()})
        app.network.send(MessageType.SHIPS_READY)
        
        # Сначала переходим на экран ожидания
        self.manager.current = 'waiting'
        
        # # ================== ИСПРАВЛЕНИЕ БАГА ==================
        # # Если соперник уже успел прислать SHIPS_READY раньше, пока мы были
        # # на экране расстановки, то app.opponent_ready уже True.
        # # В исходном коде игра стартует только в process_network и только если
        # # в момент прихода сообщения экран уже был 'waiting'.
        # #
        # # Поэтому здесь, сразу после перехода на 'waiting', проверяем:
        # # не готов ли соперник уже сейчас.
        # # Если готов - запускаем ту же самую логику старта игры, что и в process_network.
        # if app.opponent_ready:
        #     # Сервер ходит первым
        #     if app.mode == GameMode.SERVER:
        #         app.my_turn = True
        #         app.network.send(MessageType.YOUR_TURN)
        #         app.network.send(MessageType.OPPONENT_TURN)
        #     else:
        #         app.my_turn = False
            
        #     # Переходим в игру
        #     self.manager.current = 'game'
         
    def update_grid(self):
        app = App.get_running_app()
        for y in range(GRID_SIZE):
            for x in range(GRID_SIZE):
                state = app.my_board.grid[y][x]
                if state == CellState.SHIP:
                    self.cells[y][x].background_color = COLOR_SHIP
                else:
                    self.cells[y][x].background_color = COLOR_WATER
    
    def show_popup(self, title, message):
        popup = Popup(
            title=title,
            content=Label(text=message),
            size_hint=(0.8, 0.4)
        )
        popup.open()


class WaitingScreen(Screen):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        
        layout = BoxLayout(orientation='vertical', padding=20, spacing=15)
        
        self.label = Label(
            text='Ожидание соперника...',
            font_size='24sp'
        )
        layout.add_widget(self.label)
        
        self.add_widget(layout)
    

class GameScreen(Screen):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        
        main_layout = BoxLayout(orientation='vertical', padding=5, spacing=5)
        
        # Статус игры
        self.status_label = Label(
            text='',
            font_size='20sp',
            size_hint=(1, 0.08)
        )
        main_layout.add_widget(self.status_label)
        
        # Два поля рядом
        grids = BoxLayout(orientation='horizontal', spacing=5, size_hint=(1, 0.85))
        
        # Моё поле
        my_grid_layout = GridLayout(cols=10, spacing=1, size_hint=(0.5, 1))
        self.my_cells = []
        for y in range(GRID_SIZE):
            row = []
            for x in range(GRID_SIZE):
                btn = Button(background_color=COLOR_WATER)
                my_grid_layout.add_widget(btn)
                row.append(btn)
            self.my_cells.append(row)
        grids.add_widget(my_grid_layout)
        
        # Поле врага
        enemy_grid_layout = GridLayout(cols=10, spacing=1, size_hint=(0.5, 1))
        self.enemy_cells = []
        for y in range(GRID_SIZE):
            row = []
            for x in range(GRID_SIZE):
                btn = Button(background_color=COLOR_WATER)
                btn.cell_x = x
                btn.cell_y = y
                btn.bind(on_press=self.shoot)
                enemy_grid_layout.add_widget(btn)
                row.append(btn)
            self.enemy_cells.append(row)
        grids.add_widget(enemy_grid_layout)
        
        main_layout.add_widget(grids)
        
        # Кнопка выхода
        btn_exit = Button(
            text='Выйти в меню',
            size_hint=(1, 0.07),
            background_color=(0.8, 0.2, 0.2, 1)
        )
        btn_exit.bind(on_press=self.exit_game)
        main_layout.add_widget(btn_exit)
        
        self.add_widget(main_layout)
        
        # Обновление каждые 0.1 сек
        Clock.schedule_interval(self.update, 0.1)
    
    def shoot(self, instance):
        app = App.get_running_app()
        
        if not app.my_turn:
            return
        
        x, y = instance.cell_x, instance.cell_y
        
        # Проверка - уже стреляли
        if (x, y) in app.enemy_board.shots_received:
            return
        
        # Отправляем выстрел
        app.network.send(MessageType.SHOT, {"x": x, "y": y})
    
    def update(self, dt):
        app = App.get_running_app()
        
        # Обновление статуса
        if app.my_turn:
            self.status_label.text = '[color=00ff00]ВАШ ХОД![/color]'
        else:
            self.status_label.text = '[color=ff9900]Ход соперника...[/color]'
        self.status_label.markup = True
        
        # Обновление моего поля
        for y in range(GRID_SIZE):
            for x in range(GRID_SIZE):
                state = app.my_board.grid[y][x]
                if state == CellState.HIT:
                    self.my_cells[y][x].background_color = COLOR_HIT
                elif state == CellState.MISS:
                    self.my_cells[y][x].background_color = COLOR_MISS
                elif state == CellState.SUNK:
                    self.my_cells[y][x].background_color = COLOR_SUNK
                elif state == CellState.SHIP:
                    self.my_cells[y][x].background_color = COLOR_SHIP
        
        # Обновление поля врага
        for y in range(GRID_SIZE):
            for x in range(GRID_SIZE):
                state = app.enemy_board.grid[y][x]
                if state == CellState.HIT:
                    self.enemy_cells[y][x].background_color = COLOR_HIT
                elif state == CellState.MISS:
                    self.enemy_cells[y][x].background_color = COLOR_MISS
                elif state == CellState.SUNK:
                    self.enemy_cells[y][x].background_color = COLOR_SUNK
    
    def exit_game(self, instance):
        app = App.get_running_app()
        app.network.disconnect()
        app.reset_game()
        self.manager.current = 'menu'


class GameOverScreen(Screen):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        
        layout = BoxLayout(orientation='vertical', padding=20, spacing=15)
        
        self.result_label = Label(
            text='',
            font_size='32sp',
            size_hint=(1, 0.3)
        )
        layout.add_widget(self.result_label)
        
        btn_menu = Button(
            text='В меню',
            size_hint=(1, 0.2),
            background_color=COLOR_BTN
        )
        btn_menu.bind(on_press=self.to_menu)
        layout.add_widget(btn_menu)
        
        self.add_widget(layout)
    
    def set_result(self, won):
        if won:
            self.result_label.text = '[color=ffd700]ПОБЕДА![/color]'
        else:
            self.result_label.text = '[color=ff4500]Поражение[/color]'
        self.result_label.markup = True
    
    def to_menu(self, instance):
        app = App.get_running_app()
        app.network.disconnect()
        app.reset_game()
        self.manager.current = 'menu'

# ================== ГЛАВНОЕ ПРИЛОЖЕНИЕ ==================

class BattleshipApp(App):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.network = NetworkManager()
        self.my_board = Board()
        self.enemy_board = Board()
        self.my_turn = False
        self.mode = None
        self.opponent_ready = False
    
    def build(self):
        Window.clearcolor = COLOR_BG
        
        sm = ScreenManager()
        sm.add_widget(MenuScreen(name='menu'))
        sm.add_widget(ServerWaitScreen(name='server_wait'))
        sm.add_widget(ClientConnectScreen(name='client_connect'))
        sm.add_widget(PlacementScreen(name='placement'))
        sm.add_widget(WaitingScreen(name='waiting'))
        sm.add_widget(GameScreen(name='game'))
        sm.add_widget(GameOverScreen(name='game_over'))
        
        # Обработка сетевых сообщений
        Clock.schedule_interval(self.process_network, 0.1)
        
        return sm
    
    def process_network(self, dt):
        """Обработка входящих сообщений"""
        while True:
            msg = self.network.get_message()
            if msg is None:
                break
            
            msg_type = msg.get("type")
            data = msg.get("data", {})
            
            if msg_type == MessageType.OPPONENT_JOINED.value:
                # Соперник подключился
                Clock.schedule_once(lambda dt: setattr(self.root, 'current', 'placement'))
            
            elif msg_type == MessageType.SHIPS_DATA.value:
                # Получены корабли соперника (не используем)
                pass
            
            elif msg_type == MessageType.SHIPS_READY.value:
                self.opponent_ready = True
                
                # Если оба готовы - начинаем игру
                if self.root.current == 'waiting':
                    # Сервер ходит первым
                    if self.mode == GameMode.SERVER:
                        self.my_turn = True
                        self.network.send(MessageType.YOUR_TURN)
                        self.network.send(MessageType.OPPONENT_TURN)
                    else:
                        self.my_turn = False
                    
                    Clock.schedule_once(lambda dt: setattr(self.root, 'current', 'game'))
            
            elif msg_type == MessageType.YOUR_TURN.value:
                self.my_turn = True
            
            elif msg_type == MessageType.OPPONENT_TURN.value:
                self.my_turn = False
            
            elif msg_type == MessageType.SHOT.value:
                # Соперник сделал выстрел
                x, y = data.get("x"), data.get("y")
                hit, sunk, ship = self.my_board.receive_shot(x, y)
                
                # Отправляем результат
                result = {
                    "x": x,
                    "y": y,
                    "hit": hit,
                    "sunk": sunk,
                    "ship_cells": ship.get_cells() if sunk and ship else None
                }
                self.network.send(MessageType.SHOT_RESULT, result)
                
                # Проверка поражения
                if self.my_board.all_ships_sunk():
                    self.network.send(MessageType.GAME_OVER, {"winner": "opponent"})
                    Clock.schedule_once(lambda dt: self.show_game_over(False))
                
                # Передача хода
                if hit:
                    # Попал - продолжает стрелять
                    self.my_turn = False
                    self.network.send(MessageType.YOUR_TURN)
                else:
                    # Промах - ход переходит
                    self.my_turn = True
                    self.network.send(MessageType.OPPONENT_TURN)
            
            elif msg_type == MessageType.SHOT_RESULT.value:
                # Результат нашего выстрела
                x, y = data.get("x"), data.get("y")
                hit = data.get("hit")
                sunk = data.get("sunk")
                ship_cells = data.get("ship_cells")
                
                self.enemy_board.mark_enemy_shot(x, y, hit, sunk, ship_cells)
                
                # Передача хода
                if not hit:
                    self.my_turn = False
            
            elif msg_type == MessageType.GAME_OVER.value:
                winner = data.get("winner")
                won = (winner != "opponent")
                Clock.schedule_once(lambda dt: self.show_game_over(won))
            
            elif msg_type == "disconnect":
                # Соединение разорвано
                if self.root.current in ['game', 'waiting', 'placement']:
                    Clock.schedule_once(lambda dt: self.show_popup('Ошибка', 'Соединение потеряно!'))
                    Clock.schedule_once(lambda dt: setattr(self.root, 'current', 'menu'), 1)
    
    def show_game_over(self, won):
        screen = self.root.get_screen('game_over')
        screen.set_result(won)
        self.root.current = 'game_over'
    
    def show_popup(self, title, message):
        popup = Popup(
            title=title,
            content=Label(text=message),
            size_hint=(0.8, 0.4)
        )
        popup.open()
    
    def reset_game(self):
        self.my_board = Board()
        self.enemy_board = Board()
        self.my_turn = False
        self.opponent_ready = False
        self.mode = None
    
    def on_stop(self):
        self.network.disconnect()

# ================== ЗАПУСК ==================

if __name__ == '__main__':
    BattleshipApp().run()
