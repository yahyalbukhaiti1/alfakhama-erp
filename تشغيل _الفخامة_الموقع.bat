@echo off
cd /d D:\alfakhama_mobile_v2

echo جاري تشغيل الفخامة موبايل...
start "" cmd /k "python manage.py runserver"

timeout /t 3 /nobreak >nul

start "" http://127.0.0.1:8000/

exit