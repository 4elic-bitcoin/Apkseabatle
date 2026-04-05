from kivy.app import App
from kivy.uix.screenmanager import ScreenManager, Screen
from kivy.uix.gridlayout import GridLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.textinput import TextInput
from kivy.uix.popup import Popup
from kivy.core.window import Window
from kivy.clock import Clock
from kivy.graphics import Color, Rectangle, Line
import socket
import threading
import json
import random

Window.clearcolor = (0.1, 0.1, 0.15, 1)


class Ship:
    """Класс корабля"""
    def __init__(self, size, positions):
        self.size = size
        self.positions = positions
        self.hits = set()
    
    def is_sunk(self):
        return len(self.hits) == self.size
    
    def hit(self, pos):
        if pos in self.positions:
            self.hits.add(pos)
            return True
        return False


class GameField:
    """Игровое поле"""
    def __init__(self):
        self.size = 10
        self.ships = []
        self.shots = set()
        self.hits = set()
        self.misses = set()
    
    def can_place_ship(self, positions):
        """Проверка возможности размещения корабля"""
        for pos in positions:
            row, col = pos
            if row < 0 or row >= self.size or col < 0 or col >= self.size:
                return False
            
            # Проверка на пересе��ение с другими кораблями
            for dr in [-1, 0, 1]:
                for dc in [-1, 0, 1]:
                    check_pos = (row + dr, col + dc)
                    for ship in self.ships:
                        if check_pos in ship.positions:
                            return False
        return True
    
    def place_ship(self, size, positions):
        """Размещение корабля"""
        if self.can_place_ship(positions):
            ship = Ship(size, positions)
            self.ships.append(ship)
            return True
        return False
    
    def receive_shot(self, pos):
        """Обработка выстрела"""
        if pos in self.shots:
            return None
        
        self.shots.add(pos)
        
        for ship in self.ships:
            if ship.hit(pos):
                self.hits.add(pos)
                return 'sunk' if ship.is_sunk() else 'hit'
        
        self.misses.add(pos)
        return 'miss'
    
    def all_ships_sunk(self):
        """Проверка потопления всех кораблей"""
        return all(ship.is_sunk() for ship in self.ships)


class NetworkManager:
    """Менеджер сетевого подключения"""
    def __init__(self):
        self.socket = None
        self.is_host = False
        self.connected = False
        self.receive_callback = None
    
    def create_host(self, port=5555):
        """Создание хоста"""
        try:
            self.socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self.socket.bind(('0.0.0.0', port))
            self.socket.listen(1)
            self.is_host = True
            
            def accept_connection():
                self.conn, addr = self.socket.accept()
                self.connected = True
                self.start_receiving()
            
            threading.Thread(target=accept_connection, daemon=True).start()
            return True
        except Exception as e:
            print(f"Error creating host: {e}")
            return False
    
    def connect_to_host(self, ip, port=5555):
        """Подключение к хосту"""
        try:
            self.socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.socket.connect((ip, port))
            self.conn = self.socket
            self.connected = True
            self.is_host = False
            self.start_receiving()
            return True
        except Exception as e:
            print(f"Error connecting: {e}")
            return False
    
    def send_data(self, data):
        """Отправка данных"""
        try:
            message = json.dumps(data) + '\n'
            self.conn.sendall(message.encode())
            return True
        except Exception as e:
            print(f"Error sending data: {e}")
            return False
    
    def start_receiving(self):
        """Запуск приема данных"""
        def receive_loop():
            buffer = ""
            while self.connected:
                try:
                    data = self.conn.recv(1024).decode()
                    if not data:
                        break
                    
                    buffer += data
                    while '\n' in buffer:
                        line, buffer = buffer.split('\n', 1)
                        if line and self.receive_callback:
                            message = json.loads(line)
                            Clock.schedule_once(lambda dt: self.receive_callback(message))
                except Exception as e:
                    print(f"Receive error: {e}")
                    break
            self.connected = False
        
        threading.Thread(target=receive_loop, daemon=True).start()
    
    def close(self):
        """Закрытие соединения"""
        self.connected = False
        if self.socket:
            try:
                self.socket.close()
            except:
                pass


class CellButton(Button):
    """Кнопка ячейки поля"""
    def __init__(self, row, col, **kwargs):
        super().__init__(**kwargs)
        self.row = row
        self.col = col
        self.background_normal = ''
        self.background_color = (0.2, 0.3, 0.5, 1)
        self.color = (1, 1, 1, 1)
        
    def set_ship(self):
        self.background_color = (0.3, 0.3, 0.3, 1)
        
    def set_hit(self):
        self.background_color = (0.8, 0.2, 0.2, 1)
        self.text = 'X'
        
    def set_miss(self):
        self.background_color = (0.4, 0.4, 0.6, 1)
        self.text = '•'
        
    def set_sunk(self):
        self.background_color = (0.5, 0.1, 0.1, 1)
        self.text = '☠'


class MenuScreen(Screen):
    """Главное меню"""
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        layout = BoxLayout(orientation='vertical', padding=20, spacing=15)
        
        title = Label(
            text='МОРСКОЙ БОЙ',
            font_size='32sp',
            size_hint=(1, 0.3),
            bold=True
        )
        
        host_btn = Button(
            text='Создать игру (Хост)',
            size_hint=(1, 0.15),
            background_color=(0.2, 0.6, 0.8, 1)
        )
        host_btn.bind(on_press=self.create_game)
        
        join_btn = Button(
            text='Присоединиться',
            size_hint=(1, 0.15),
            background_color=(0.2, 0.8, 0.6, 1)
        )
        join_btn.bind(on_press=self.show_join_dialog)
        
        layout.add_widget(title)
        layout.add_widget(host_btn)
        layout.add_widget(join_btn)
        
        self.add_widget(layout)
    
    def create_game(self, instance):
        app = App.get_running_app()
        if app.network.create_host():
            # Получаем IP адрес
            hostname = socket.gethostname()
            ip = socket.gethostbyname(hostname)
            
            popup = Popup(
                title='Ожидание подключения',
                content=Label(text=f'Ваш IP: {ip}\nПорт: 5555\n\nОжидание противника...'),
                size_hint=(0.8, 0.4)
            )
            popup.open()
            
            def check_connection(dt):
                if app.network.connected:
                    popup.dismiss()
                    app.my_turn = True
                    self.manager.current = 'placement'
            
            Clock.schedule_interval(check_connection, 0.5)
        else:
            self.show_error("Не удалось создать игру")
    
    def show_join_dialog(self, instance):
        content = BoxLayout(orientation='vertical', padding=10, spacing=10)
        
        ip_input = TextInput(
            hint_text='IP адрес хоста',
            multiline=False,
            size_hint=(1, 0.3)
        )
        
        btn_layout = BoxLayout(size_hint=(1, 0.3), spacing=10)
        
        connect_btn = Button(text='Подключиться')
        cancel_btn = Button(text='Отмена')
        
        btn_layout.add_widget(connect_btn)
        btn_layout.add_widget(cancel_btn)
        
        content.add_widget(ip_input)
        content.add_widget(btn_layout)
        
        popup = Popup(
            title='Подключение к игре',
            content=content,
            size_hint=(0.9, 0.4)
        )
        
        def connect(instance):
            ip = ip_input.text.strip()
            if ip:
                app = App.get_running_app()
                if app.network.connect_to_host(ip):
                    popup.dismiss()
                    app.my_turn = False
                    self.manager.current = 'placement'
                else:
                    self.show_error("Не удалось подключиться")
        
        connect_btn.bind(on_press=connect)
        cancel_btn.bind(on_press=popup.dismiss)
        
        popup.open()
    
    def show_error(self, message):
        popup = Popup(
            title='Ошибка',
            content=Label(text=message),
            size_hint=(0.7, 0.3)
        )
        popup.open()


class PlacementScreen(Screen):
    """Экран расстановки кораблей"""
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        
        main_layout = BoxLayout(orientation='vertical', padding=10, spacing=10)
        
        # Информация
        self.info_label = Label(
            text='Расставьте корабли: 1x4, 2x3, 3x2, 4x1',
            size_hint=(1, 0.1),
            font_size='16sp'
        )
        
        # Поле
        self.grid = GridLayout(cols=10, spacing=2, size_hint=(1, 0.7))
        self.cells = {}
        
        for row in range(10):
            for col in range(10):
                cell = CellButton(row, col)
                cell.bind(on_press=self.cell_clicked)
                self.cells[(row, col)] = cell
                self.grid.add_widget(cell)
        
        # Кнопки управления
        control_layout = BoxLayout(size_hint=(1, 0.2), spacing=10)
        
        self.rotate_btn = Button(text='Повернуть')
        self.rotate_btn.bind(on_press=self.toggle_orientation)
        
        self.auto_btn = Button(text='Авто')
        self.auto_btn.bind(on_press=self.auto_place)
        
        self.ready_btn = Button(text='Готов', disabled=True)
        self.ready_btn.bind(on_press=self.ready)
        
        control_layout.add_widget(self.rotate_btn)
        control_layout.add_widget(self.auto_btn)
        control_layout.add_widget(self.ready_btn)
        
        main_layout.add_widget(self.info_label)
        main_layout.add_widget(self.grid)
        main_layout.add_widget(control_layout)
        
        self.add_widget(main_layout)
        
        self.horizontal = True
        self.ships_to_place = [4, 3, 3, 2, 2, 2, 1, 1, 1, 1]
        self.current_ship_index = 0
    
    def on_enter(self):
        app = App.get_running_app()
        app.my_field = GameField()
        self.reset_placement()
    
    def reset_placement(self):
        self.current_ship_index = 0
        for cell in self.cells.values():
            cell.background_color = (0.2, 0.3, 0.5, 1)
        self.update_info()
    
    def toggle_orientation(self, instance):
        self.horizontal = not self.horizontal
        self.update_info()
    
    def update_info(self):
        if self.current_ship_index < len(self.ships_to_place):
            size = self.ships_to_place[self.current_ship_index]
            orient = "горизонтально" if self.horizontal else "вертикально"
            self.info_label.text = f'Размещение корабля {size} клеток ({orient})'
        else:
            self.info_label.text = 'Все корабли размещены!'
            self.ready_btn.disabled = False
    
    def cell_clicked(self, cell):
        if self.current_ship_index >= len(self.ships_to_place):
            return
        
        size = self.ships_to_place[self.current_ship_index]
        positions = self.get_ship_positions(cell.row, cell.col, size)
        
        app = App.get_running_app()
        if app.my_field.place_ship(size, positions):
            for pos in positions:
                self.cells[pos].set_ship()
            
            self.current_ship_index += 1
            self.update_info()
    
    def get_ship_positions(self, row, col, size):
        positions = []
        if self.horizontal:
            for i in range(size):
                positions.append((row, col + i))
        else:
            for i in range(size):
                positions.append((row + i, col))
        return positions
    
    def auto_place(self, instance):
        app = App.get_running_app()
        app.my_field = GameField()
        
        for cell in self.cells.values():
            cell.background_color = (0.2, 0.3, 0.5, 1)
        
        ships = [4, 3, 3, 2, 2, 2, 1, 1, 1, 1]
        
        for size in ships:
            placed = False
            attempts = 0
            while not placed and attempts < 100:
                row = random.randint(0, 9)
                col = random.randint(0, 9)
                horizontal = random.choice([True, False])
                
                positions = []
                if horizontal:
                    positions = [(row, col + i) for i in range(size)]
                else:
                    positions = [(row + i, col) for i in range(size)]
                
                if app.my_field.place_ship(size, positions):
                    for pos in positions:
                        self.cells[pos].set_ship()
                    placed = True
                
                attempts += 1
        
        self.current_ship_index = len(ships)
        self.update_info()
    
    def ready(self, instance):
        app = App.get_running_app()
        app.network.send_data({'type': 'ready'})
        
        self.info_label.text = 'Ожидание противника...'
        self.ready_btn.disabled = True
        
        def check_start(dt):
            if hasattr(app, 'opponent_ready') and app.opponent_ready:
                self.manager.current = 'game'
        
        Clock.schedule_interval(check_start, 0.5)


class GameScreen(Screen):
    """Экран игры"""
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        
        main_layout = BoxLayout(orientation='vertical', padding=5, spacing=5)
        
        # Статус игры
        self.status_label = Label(
            text='Ваш ход',
            size_hint=(1, 0.08),
            font_size='18sp',
            bold=True
        )
        
        # Поле противника
        enemy_label = Label(
            text='Поле противника',
            size_hint=(1, 0.06),
            font_size='14sp'
        )
        
        self.enemy_grid = GridLayout(cols=10, spacing=2, size_hint=(1, 0.4))
        self.enemy_cells = {}
        
        for row in range(10):
            for col in range(10):
                cell = CellButton(row, col)
                cell.bind(on_press=self.enemy_cell_clicked)
                self.enemy_cells[(row, col)] = cell
                self.enemy_grid.add_widget(cell)
        
        # Моё поле
        my_label = Label(
            text='Ваше поле',
            size_hint=(1, 0.06),
            font_size='14sp'
        )
        
        self.my_grid = GridLayout(cols=10, spacing=2, size_hint=(1, 0.4))
        self.my_cells = {}
        
        for row in range(10):
            for col in range(10):
                cell = CellButton(row, col)
                self.my_cells[(row, col)] = cell
                self.my_grid.add_widget(cell)
        
        main_layout.add_widget(self.status_label)
        main_layout.add_widget(enemy_label)
        main_layout.add_widget(self.enemy_grid)
        main_layout.add_widget(my_label)
        main_layout.add_widget(self.my_grid)
        
        self.add_widget(main_layout)
    
    def on_enter(self):
        app = App.get_running_app()
        
        # Отображаем свои корабли
        for ship in app.my_field.ships:
            for pos in ship.positions:
                self.my_cells[pos].set_ship()
        
        self.update_status()
    
    def update_status(self):
        app = App.get_running_app()
        if app.my_turn:
            self.status_label.text = 'Ваш ход - стреляйте!'
            self.status_label.color = (0.2, 1, 0.2, 1)
        else:
            self.status_label.text = 'Ход противника...'
            self.status_label.color = (1, 0.5, 0.2, 1)
    
    def enemy_cell_clicked(self, cell):
        app = App.get_running_app()
        
        if not app.my_turn:
            return
        
        pos = (cell.row, cell.col)
        if pos in app.enemy_shots:
            return
        
        app.enemy_shots.add(pos)
        app.network.send_data({
            'type': 'shot',
            'row': cell.row,
            'col': cell.col
        })
        
        # Ожидаем ответа
        self.status_label.text = 'Ожидание ответа...'
    
    def handle_shot_result(self, row, col, result):
        """Обработка результата выстрела"""
        cell = self.enemy_cells[(row, col)]
        
        if result == 'hit':
            cell.set_hit()
        elif result == 'sunk':
            cell.set_sunk()
        else:
            cell.set_miss()
        
        app = App.get_running_app()
        
        # Если промах, передаем ход
        if result == 'miss':
            app.my_turn = False
        
        self.update_status()
    
    def handle_incoming_shot(self, row, col):
        """Обработка входящего выстрела"""
        app = App.get_running_app()
        pos = (row, col)
        
        result = app.my_field.receive_shot(pos)
        
        # Обновляем визуализацию
        cell = self.my_cells[pos]
        if result == 'hit':
            cell.set_hit()
        elif result == 'sunk':
            cell.set_sunk()
        else:
            cell.set_miss()
        
        # Отправляем результат
        app.network.send_data({
            'type': 'shot_result',
            'row': row,
            'col': col,
            'result': result
        })
        
        # Проверяем поражение
        if app.my_field.all_ships_sunk():
            self.game_over(False)
            return
        
        # Если промах, передаем ход
        if result == 'miss':
            app.my_turn = True
        
        self.update_status()
    
    def game_over(self, victory):
        """Окончание игры"""
        message = 'Победа!' if victory else 'Поражение!'
        color = (0.2, 1, 0.2, 1) if victory else (1, 0.2, 0.2, 1)
        
        popup_content = BoxLayout(orientation='vertical', padding=10, spacing=10)
        
        result_label = Label(
            text=message,
            font_size='24sp',
            bold=True,
            color=color
        )
        
        menu_btn = Button(text='В меню', size_hint=(1, 0.3))
        
        popup_content.add_widget(result_label)
        popup_content.add_widget(menu_btn)
        
        popup = Popup(
            title='Игра окончена',
            content=popup_content,
            size_hint=(0.7, 0.4),
            auto_dismiss=False
        )
        
        def to_menu(instance):
            popup.dismiss()
            app = App.get_running_app()
            app.network.close()
            app.reset_game()
            self.manager.current = 'menu'
        
        menu_btn.bind(on_press=to_menu)
        popup.open()


class BattleshipApp(App):
    """Главное приложение"""
    def build(self):
        self.network = NetworkManager()
        self.my_field = None
        self.my_turn = False
        self.opponent_ready = False
        self.enemy_shots = set()
        
        self.network.receive_callback = self.handle_network_message
        
        sm = ScreenManager()
        sm.add_widget(MenuScreen(name='menu'))
        sm.add_widget(PlacementScreen(name='placement'))
        sm.add_widget(GameScreen(name='game'))
        
        return sm
    
    def handle_network_message(self, message):
        """Обработка сетевых сообщений"""
        msg_type = message.get('type')
        
        if msg_type == 'ready':
            self.opponent_ready = True
        
        elif msg_type == 'shot':
            game_screen = self.root.get_screen('game')
            game_screen.handle_incoming_shot(message['row'], message['col'])
        
        elif msg_type == 'shot_result':
            game_screen = self.root.get_screen('game')
            game_screen.handle_shot_result(
                message['row'],
                message['col'],
                message['result']
            )
            
            # Проверяем победу
            if message['result'] in ['hit', 'sunk']:
                # Подсчитываем потопленные корабли
                sunk_count = sum(1 for pos in self.enemy_shots 
                               if self.root.get_screen('game').enemy_cells[pos].text == '☠')
                
                if sunk_count >= 20:  # Все корабли потоплены
                    game_screen.game_over(True)
    
    def reset_game(self):
        """Сброс игры"""
        self.my_field = None
        self.my_turn = False
        self.opponent_ready = False
        self.enemy_shots = set()
        self.network = NetworkManager()
        self.network.receive_callback = self.handle_network_message
    
    def on_stop(self):
        """При закрытии приложения"""
        self.network.close()


if __name__ == '__main__':
    BattleshipApp().run()
