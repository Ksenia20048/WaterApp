[app]
title = Water Tracker
package.name = watertracker
package.domain = org.water

source.dir = .
source.include_exts = py,kv

version = 1.0.0
requirements = python3,kivy,kivymd,hostpython3==3.10.12

orientation = portrait
fullscreen = 0
android.accept_sdk_license = True
android.api = 33
android.minapi = 24
android.ndk = 25b
p4a.branch = master

[buildozer]
log_level = 2
warn_on_root = 1
