from django.core.management.base import BaseCommand
from app_dinero.models import Junta
from django.utils import timezone

class Command(BaseCommand):
    help = "Avanza el mes de la junta o la finaliza si se completaron las rondas"

    def add_arguments(self, parser):
        parser.add_argument('junta_codigo', type=str, help='Código de la junta')

    def handle(self, *args, **options):
        codigo = options['junta_codigo'].upper()
        try:
            junta = Junta.objects.get(codigo=codigo)
            
            # 1. Verificar si ya se llegó al límite de meses
            if junta.mes_actual >= junta.numero_participantes:
                junta.estado = "FINALIZADA"
                junta.fecha_finalizacion = timezone.now()
                junta.save()
                self.stdout.write(self.style.WARNING(
                    f"🏁 La junta {codigo} ha completado todos sus meses. Estado: FINALIZADA."
                ))
                return

            # 2. Avanzar el mes
            junta.mes_actual += 1
            junta.estado = "ACTIVA"
            # Actualizar la fecha de inicio de la nueva ronda para el cronómetro JS
            junta.fecha_inicio_activa = timezone.now()
            junta.save()

            # 3. Reiniciar banderas usando update() (más eficiente que un for)
            junta.participantes.all().update(
                pago_aporte_mes_actual=False,
                fue_compensado_este_mes=False
            )

            self.stdout.write(self.style.SUCCESS(
                f"🚀 Mes avanzado: {codigo} ahora está en el MES {junta.mes_actual}."
            ))

        except Junta.DoesNotExist:
            self.stdout.write(self.style.ERROR(f"❌ La Junta {codigo} no existe."))