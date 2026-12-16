from django.core.management.base import BaseCommand
from django.utils import timezone
from datetime import timedelta
from django.db import transaction
from app_dinero.models import Junta, Participante
from app_dinero.utils import (
    procesar_pago_blockchain, 
    liquidar_todos_los_colaterales, 
    cobrar_ganancias_admin,
    calcular_monto_ganador_con_descuento
)

class Command(BaseCommand):
    help = 'Lógica centralizada: Compensa morosos, paga al ganador y cierra juntas'

    def handle(self, *args, **options):
        self.stdout.write(self.style.WARNING("🔍 Buscando juntas para liquidar..."))
        juntas = Junta.objects.filter(estado="ACTIVA")
        ahora = timezone.now()

        for junta in juntas:
            self.stdout.write(f"\n--- Junta: {junta.codigo} (Mes {junta.mes_actual}) ---")
            
            # 1. Bloqueo de base de datos para obtener al ganador
            with transaction.atomic():
                j_lock = Junta.objects.select_for_update().get(id=junta.id)
                ganador = j_lock.participantes.filter(mes_elegido=j_lock.mes_actual).first()
                
                if not ganador or ganador.pool_cobrado:
                    self.stdout.write(self.style.WARNING("Saltando: Sin ganador o ya cobrado."))
                    continue

            # 2. Ejecución Blockchain
            monto_estimado = calcular_monto_ganador_con_descuento(j_lock)
            self.stdout.write(f"💰 Ejecutando Payout: {monto_estimado} USDC...")
            
            exito, resultado = procesar_pago_blockchain(j_lock, ganador)

            if exito:
                with transaction.atomic():
                    # Refrescamos instancia
                    ganador.refresh_from_db()
                    ganador.pool_cobrado = True
                    ganador.save()

                    # LÓGICA DE TRANSICIÓN DE ESTADOS
                    if j_lock.mes_actual < j_lock.numero_participantes:
                        j_lock.estado = "DESCANSO"
                        j_lock.fecha_inicio_activa = ahora + timedelta(minutes=5)
                        j_lock.mes_actual += 1
                        
                        # Resetear para el siguiente mes
                        j_lock.participantes.update(
                            pago_aporte_mes_actual=False,
                            fue_compensado_este_mes=False
                        )

                        # ✅ Fix: marcar morosos como no elegibles al avanzar mes
                        j_lock.participantes.filter(conteo_morosidad__gt=0).update(
                            elegible_interes=False
                        )

                        j_lock.save()
                        self.stdout.write(self.style.SUCCESS(f"✅ Ronda cerrada. Iniciando mes {j_lock.mes_actual}."))

                    else:
                        # FIN DE LA JUNTA
                        # ✅ Fix: marcar morosos antes de liquidar colaterales
                        j_lock.participantes.filter(conteo_morosidad__gt=0).update(
                            elegible_interes=False
                        )

                        j_lock.estado = "FINALIZADA"
                        j_lock.save()
                        
                        self.stdout.write(self.style.WARNING("🏁 Fin de junta. Liquidando colaterales..."))
                        
                        # ✅ Fix: pequeña pausa para que Django guarde los flags antes de liquidar
                        import time
                        time.sleep(2)
                        
                        liquidar_todos_los_colaterales(j_lock)
                        cobrar_ganancias_admin()

                        self.stdout.write(self.style.SUCCESS(f"✅ Junta {j_lock.codigo} cerrada exitosamente."))
            else:
                self.stdout.write(self.style.ERROR(f"❌ Error en Blockchain: {resultado}"))

        self.stdout.write(self.style.SUCCESS("\n🤖 Proceso terminado."))