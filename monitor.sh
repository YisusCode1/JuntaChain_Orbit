#!/bin/bash
while true
do
  echo "[( $(date +%H:%M:%S) )] Revisando morosos..."
  python3 manage.py procesar_penalizaciones
  sleep 60  # Revisa cada minuto
done