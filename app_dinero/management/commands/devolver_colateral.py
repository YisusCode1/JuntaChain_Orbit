from django.core.management.base import BaseCommand
from app_dinero.models import Junta
from app_dinero.utils import liquidar_todos_los_colaterales # Usamos la función de lote
import time

class Command(BaseCommand):
    help = 'Devuelve colateral + reserva + interés TREA usando ráfaga de transacciones V2.5'

    def add_arguments(self, parser):
        parser.add_argument('junta_codigo', type=str, help='Código de la junta')

    def handle(self, *args, **options):
        codigo = options['junta_codigo'].upper()
        try:
            # 1. Validación de estado
            junta = Junta.objects.get(codigo=codigo, estado="FINALIZADA")
            
            self.stdout.write(self.style.SUCCESS(f'🚀 Iniciando Liquidación USDC para: {codigo}'))

            # 2. Llamamos a la función maestra de utils.py
            # Esta ya maneja el Nonce 'pending', los 6 decimales y el incremento manual
            resumen = liquidar_todos_los_colaterales(junta)

            if not resumen:
                self.stdout.write(self.style.WARNING("No se procesaron liquidaciones (verificar participantes)."))
                return

            # 3. Reporte de resultados
            exitos = 0
            for r in resumen:
                if r['exito']:
                    self.stdout.write(self.style.SUCCESS(f"✅ {r['wallet']}: {r['tx']}"))
                    exitos += 1
                else:
                    self.stdout.write(self.style.ERROR(f"❌ {r['wallet']}: {r['error']}"))

            # 4. Cierre formal si todos (o la mayoría) fueron procesados
            # Podrías agregar una validación: si quedan pendientes, no pasar a TERMINADA
            pendientes = junta.participantes.filter(pago_colateral=True, colateral_devuelto=False).count()
            
            if pendientes == 0:
                junta.estado = "TERMINADA"
                junta.save()
                self.stdout.write(self.style.SUCCESS(f'\n🏁 Junta {codigo} cerrada al 100%.'))
            else:
                self.stdout.write(self.style.WARNING(f'\n⚠️ Proceso incompleto: quedan {pendientes} socios por liquidar.'))

        except Junta.DoesNotExist:
            self.stdout.write(self.style.ERROR(f'❌ Junta {codigo} no disponible para liquidar.'))
        except Exception as e:
            self.stdout.write(self.style.ERROR(f'💥 Error crítico: {str(e)}'))