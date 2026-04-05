[app]

# Название приложения
title = Морской Бой

# Имя пакета
package.name = battleship

# Домен
package.domain = org.battleship

# Исходный код
source.dir = .
source.include_exts = py,png,jpg,kv,atlas

# Версия приложения
version = 1.0

# Зависимости Python
requirements = python3,kivy==2.2.1

# Ориентация экрана
orientation = landscape

# Полноэкранный режим
fullscreen = 0

# Разрешения Android
android.permissions = INTERNET,ACCESS_NETWORK_STATE,ACCESS_WIFI_STATE

# API уровни
android.api = 31
android.minapi = 21
android.ndk = 25b

# Автоматическое принятие лицензий
android.accept_sdk_license = True

# Архитектуры
android.archs = arm64-v8a,armeabi-v7a

[buildozer]

# Уровень логирования
log_level = 2

# Предупреждение при запуске от root
warn_on_root = 1