from django.contrib import admin, messages
from .models import Junta, Participante
from .utils import (
    procesar_pago_blockchain, 
    liquidar_todos_los_colaterales, 
    cobrar_ganancias_admin
)
from decimal import Decimal

@admin.register(Junta)
class JuntaAdmin(admin.ModelAdmin):
    fieldsets = (
        ('Información General', {
            'fields': ('codigo', 'direccion_organizador', 'estado', 'numero_participantes', 'blockchain_id')
        }),
        ('Finanzas y Tiempos', {
            'fields': ('cantidad_aporte', 'mes_actual', 'fecha_inicio_activa', 'contract_address')
        }),
        ('Reporte de Comisiones', {
            'fields': ('ver_reporte_comisiones',),
        }),
    )
    
    readonly_fields = ('ver_reporte_comisiones', 'fecha_creacion')
    list_display = ('codigo', 'estado', 'mes_actual', 'cantidad_aporte_display', 'comisiones_estimadas')
    list_filter = ('estado',)
    search_fields = ('codigo', 'direccion_organizador')

    actions = [
        'liquidar_mes_actual_accion', 
        'iniciar_siguiente_ronda_accion', 
        'liquidar_colaterales_finales_accion',
        'retirar_ganancias_contrato_accion'
    ]

    # --- DISPLAYS PERSONALIZADOS ---
    def cantidad_aporte_display(self, obj):
        return f"{obj.cantidad_aporte:.2f} USDC"
    cantidad_aporte_display.short_description = "Aporte Base"

    def comisiones_estimadas(self, obj):
        # 1% de comisión administrativa por cada aporte realizado
        monto = (obj.cantidad_aporte * obj.numero_participantes * (obj.mes_actual - 1)) * Decimal("0.01")
        return f"{monto:.2f} USDC"
    comisiones_estimadas.short_description = "Fees (1%)"

    def ver_reporte_comisiones(self, obj):
        return self.comisiones_estimadas(obj)

    # --- ACCIONES ---
    @admin.action(description="💰 1. Pagar Ganador del Mes")
    def liquidar_mes_actual_accion(self, request, queryset):
        for junta in queryset:
            if junta.estado != "ACTIVA":
                self.message_user(request, f"⚠️ {junta.codigo}: Debe estar ACTIVA.", messages.WARNING)
                continue
            ganador = junta.participantes.filter(mes_elegido=junta.mes_actual).first()
            if not ganador:
                self.message_user(request, f"❌ {junta.codigo}: Sin ganador para mes {junta.mes_actual}.", messages.ERROR)
                continue
            
            exito, mensaje = procesar_pago_blockchain(junta, ganador)
            if exito:
                self.message_user(request, f"✅ {junta.codigo}: Pago enviado al ganador.", messages.SUCCESS)
            else:
                self.message_user(request, f"❌ {junta.codigo}: {mensaje}", messages.ERROR)

    @admin.action(description="🚀 2. Avanzar Mes / Finalizar")
    def iniciar_siguiente_ronda_accion(self, request, queryset):
        for junta in queryset:
            if junta.mes_actual >= junta.numero_participantes:
                junta.estado = "FINALIZADA"
                junta.save()
                self.message_user(request, f"🏁 {junta.codigo}: FINALIZADA.", messages.INFO)
            else:
                junta.mes_actual += 1
                # Resetear estados de pago para el nuevo mes
                junta.participantes.update(
                    pago_aporte_mes_actual=False,
                    fue_compensado_este_mes=False
                )
                # ✅ Fix: marcar morosos como no elegibles
                junta.participantes.filter(conteo_morosidad__gt=0).update(
                    elegible_interes=False
                )
                junta.save()
                self.message_user(request, f"🚀 {junta.codigo}: Mes {junta.mes_actual} iniciado.", messages.SUCCESS)

    @admin.action(description="🏦 3. Liquidar Colaterales (Cierre)")
    def liquidar_colaterales_finales_accion(self, request, queryset):
        for junta in queryset:
            if junta.estado != "FINALIZADA":
                self.message_user(request, f"⚠️ {junta.codigo}: No está FINALIZADA.", messages.WARNING)
                continue
            resumen = liquidar_todos_los_colaterales(junta)
            self.message_user(request, f"🏦 {junta.codigo}: Liquidación enviada a Blockchain.", messages.SUCCESS)

    @admin.action(description="💸 Retirar Ganancias Admin")
    def retirar_ganancias_contrato_accion(self, request, queryset):
        exito, res = cobrar_ganancias_admin()
        if exito: self.message_user(request, "💰 Ganancias USDC retiradas!", messages.SUCCESS)
        else: self.message_user(request, f"❌ Error: {res}", messages.ERROR)

@admin.register(Participante)
class ParticipanteAdmin(admin.ModelAdmin):
    list_display = ('wallet_corta', 'junta', 'mes_elegido', 'cuotas_pagadas', 'pago_colateral', 'beneficio_acumulado')
    list_filter = ('junta', 'pago_colateral', 'colateral_devuelto', 'elegible_interes')
    
    # Añadimos 'interes_ganado_final' y 'ahorro_por_descuento' que SÍ están en tu modelo actualizado
    readonly_fields = (
        'monto_total_liquidado', 
        'interes_ganado_final', 
        'ahorro_por_descuento',
        'tx_hash_colateral', 
        'tx_hash_liquidacion', 
        'fue_compensado_este_mes'
    )
    
    def wallet_corta(self, obj):
        return f"{obj.direccion[:6]}...{obj.direccion[-4:]}"
    wallet_corta.short_description = "Wallet"

    def beneficio_acumulado(self, obj):
        return f"{obj.ahorro_por_descuento:.2f} USDC"
    beneficio_acumulado.short_description = "Ahorro Descuento"