#!/bin/bash
echo "==> Ejecutando Migraciones"
python manage.py migrate --noinput

echo "==> Recolectando archivos estáticos"
python manage.py collectstatic --noinput

echo "==> Creando/Actualizando superusuario"
python manage.py shell -c "
from django.contrib.auth.models import User
import os
username = os.environ.get('DJANGO_SUPERUSER_USERNAME', 'admin')
password = os.environ.get('DJANGO_SUPERUSER_PASSWORD', 'admin')
email = os.environ.get('DJANGO_SUPERUSER_EMAIL', 'admin@admin.com')
if User.objects.filter(username=username).exists():
    u = User.objects.get(username=username)
    u.set_password(password)
    u.save()
    print('Contraseña actualizada')
else:
    User.objects.create_superuser(username=username, email=email, password=password)
    print('Superusuario creado')
"

echo "==> Proceso de lanzamiento completado"