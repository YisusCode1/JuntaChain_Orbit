from django.db import models
from decimal import Decimal

class Junta(models.Model):
    ESTADOS = (
        ('ABIERTA', 'Esperando Participantes'),
        ('ACTIVA', 'En Curso / Ciclo de Aportes'),
        ('DESCANSO', 'Periodo de Descanso (Entre Rondas)'),
        ('FINALIZADA', 'Finalizada para Liquidación'),
        ('TERMINADA', 'Ciclo Total Cerrado'),
        ('CANCELADA', 'Cancelada'),
    )

    blockchain_id = models.BigIntegerField(null=True, blank=True)
    codigo = models.CharField(max_length=6, unique=True)
    numero_participantes = models.IntegerField()
    
    # Ajustado a 6 decimales para USDC (Estándar ERC20 Stablecoin)
    cantidad_aporte = models.DecimalField(max_digits=20, decimal_places=6)
    
    direccion_organizador = models.CharField(max_length=42)
    mes_ganador_organizador = models.PositiveIntegerField()
    
    estado = models.CharField(max_length=20, choices=ESTADOS, default="ABIERTA")
    mes_actual = models.IntegerField(default=1)
    
    fecha_inicio_activa = models.DateTimeField(null=True, blank=True) 
    fecha_creacion = models.DateTimeField(auto_now_add=True)
    fecha_finalizacion = models.DateTimeField(null=True, blank=True)
    
    contract_address = models.CharField(max_length=42, blank=True, null=True)

    class Meta:
        ordering = ["-fecha_creacion"]

    def __str__(self):
        return f"Junta {self.codigo} - Mes {self.mes_actual} ({self.estado})"

class Participante(models.Model):
    junta = models.ForeignKey(Junta, on_delete=models.CASCADE, related_name="participantes")
    direccion = models.CharField(max_length=42)
    mes_elegido = models.PositiveIntegerField()
    
    pago_colateral = models.BooleanField(default=False)
    tx_hash_colateral = models.CharField(max_length=66, blank=True, null=True)
    
    pago_aporte_mes_actual = models.BooleanField(default=False)
    fue_compensado_este_mes = models.BooleanField(default=False) 
    
    fecha_ultimo_aporte = models.DateTimeField(null=True, blank=True)
    cuotas_pagadas = models.PositiveIntegerField(default=0)
    
    conteo_morosidad = models.PositiveIntegerField(default=0)
    elegible_interes = models.BooleanField(default=True) 
    
    pool_cobrado = models.BooleanField(default=False) 
    colateral_devuelto = models.BooleanField(default=False)

    # Ajustado a 6 decimales para USDC
    monto_total_liquidado = models.DecimalField(max_digits=20, decimal_places=6, default=0)
    interes_ganado_final = models.DecimalField(max_digits=20, decimal_places=6, default=0)
    
    # Nuevo: Para trackear el beneficio de la instrucción [2026-02-11]
    ahorro_por_descuento = models.DecimalField(max_digits=20, decimal_places=6, default=0)
    
    tx_hash_liquidacion = models.CharField(max_length=66, blank=True, null=True)

    class Meta:
        unique_together = ("junta", "direccion")

    def __str__(self):
        return f"{self.direccion[:10]}... en {self.junta.codigo}"

    @property
    def es_cumplidor_total(self):
        """
        Lógica V2.5: Verifica cumplimiento perfecto para repartición de intereses.
        """
        total_rondas = self.junta.numero_participantes 
        return (
            self.conteo_morosidad == 0 and 
            self.cuotas_pagadas >= total_rondas and 
            self.elegible_interes
        )

    def calcular_descuento_actual(self):
        """
        Aplica la regla: Descuento disminuye cada mes hasta el mes 10.
        Si es el organizador y está en los primeros 10 meses.
        """
        if self.direccion.lower() == self.junta.direccion_organizador.lower():
            mes = self.junta.mes_actual
            if mes <= 10:
                # Ejemplo: 10% en mes 1, 9% en mes 2... 1% en mes 10
                porcentaje = Decimal(11 - mes) / Decimal(100)
                return self.junta.cantidad_aporte * porcentaje
        return Decimal(0)


