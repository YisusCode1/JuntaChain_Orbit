from django.views.decorators.http import require_POST
import logging
import logging
import json
import os
import random
import string
import requests
from decimal import Decimal
from datetime import timedelta

from django.shortcuts import render, get_object_or_404, redirect
from django.http import JsonResponse, HttpResponseForbidden
from django.views.decorators.csrf import csrf_exempt
from django.core.management import call_command
from django.utils import timezone
from django.db import transaction
from django.conf import settings
from django.core.cache import cache

from .models import Junta, Participante

from .utils import (
    procesar_pago_blockchain,
    liquidar_todos_los_colaterales,
    procesar_devolucion_colateral,
    cobrar_ganancias_admin,
    calcular_monto_ganador_con_descuento,
    crear_junta_blockchain,
    get_stellar_client,
)

logger = logging.getLogger(__name__)

# --- VISTAS HTML ---
def index(request):
    return render(request, "dinero_app/index.html")

def unirse(request):
    if request.method == 'POST':
        codigo = request.POST.get('codigo', '').strip().upper()
        return redirect('ver_junta', codigo=codigo)
    return render(request, 'dinero_app/unirse.html')

def crear_junta_view(request):
    return render(request, "dinero_app/crear_junta.html")

def ver_junta(request, codigo):
    # 1. Obtener precio ETH (Corregido el flujo del cache)
    eth_price = cache.get('eth_price_usd')
    if eth_price is None:
        try:
            url = "https://min-api.cryptocompare.com/data/price?fsym=ETH&tsyms=USD"
            res = requests.get(url, timeout=3)
            eth_price = res.json().get('USD', 0)
            cache.set('eth_price_usd', eth_price, 300) # Cache por 5 min
        except Exception as e:
            logger.error(f"Error obteniendo precio ETH: {e}")
            eth_price = 0

    # 2. Obtener y Actualizar Junta con Transacción Atómica
    with transaction.atomic():
        # select_for_update evita que dos personas disparen la transición de estado a la vez
        junta = get_object_or_404(Junta.objects.select_for_update(), codigo=codigo.upper())
        
        if junta.estado == "DESCANSO" and junta.fecha_inicio_activa:
            if timezone.now() >= junta.fecha_inicio_activa:
                junta.estado = "ACTIVA"
                # Limpiamos estados del mes anterior
                junta.participantes.update(
                    pago_aporte_mes_actual=False,
                    fue_compensado_este_mes=False
                )
                junta.save()

    # 3. Cálculo del Payout (Aplica Regla 2026-02-11: Descuento regresivo hasta mes 10)
    monto_payout_actual = calcular_monto_ganador_con_descuento(junta)
    
    # Aseguramos que el aporte base se vea como 30.00 y no 30000000
    aporte_base_display = junta.cantidad_aporte / Decimal("1000000") if junta.cantidad_aporte > 1000 else junta.cantidad_aporte

    # 4. Preparar datos de participantes
    # Usamos prefetch o select_related si fuera necesario, pero aquí el queryset ya está caliente
    participantes = junta.participantes.all().order_by('mes_elegido')
    
    lista_participantes_detalle = []
    meses_ocupados = []
    participante_meses = {}

    for p in participantes:
        addr_upper = p.direccion.upper()
        lista_participantes_detalle.append({
            "direccion": addr_upper,
            "pago_colateral": p.pago_colateral,
            "pago_aporte_mes_actual": p.pago_aporte_mes_actual,
            "mes_elegido": p.mes_elegido,
            "elegible_interes": p.elegible_interes,
        })
        meses_ocupados.append(p.mes_elegido)
        participante_meses[addr_upper] = p.mes_elegido

    # 5. Estructura de datos para JS (Frontend)
    junta_data = {
        "id": junta.id,
        "blockchain_id": junta.blockchain_id,
        "codigo": junta.codigo,
        "estado": junta.estado,
        "cantidad_aporte": str(junta.cantidad_aporte),
        "numero_participantes": junta.numero_participantes,
        "contract_address": settings.STELLAR_CONTRACT_ID,
        "token_id": settings.STELLAR_TOKEN_ID,
        "mes_actual": junta.mes_actual,
        "mes_ganador_organizador": junta.mes_ganador_organizador,
        "fecha_inicio_activa": junta.fecha_inicio_activa.isoformat() if junta.fecha_inicio_activa else None,
        "direccion_organizador": junta.direccion_organizador.upper(),
        "participantes": lista_participantes_detalle,
        "meses_ocupados": meses_ocupados,
        "participante_meses": participante_meses,
        "eth_price_usd": eth_price,
        "monto_payout_esperado": str(monto_payout_actual),
        "simbolo_moneda": "USDC",
    }

    context = {
        "junta": junta,
        "aporte_base_display": aporte_base_display,
        "participantes": participantes,
        "junta_json": json.dumps(junta_data),
        "monto_payout_actual": monto_payout_actual, # Para mostrar directo en el template
    }
    return render(request, "dinero_app/ver_junta.html", context)

def obtener_ganador_del_mes(junta, mes):
    """
    Retorna el participante que tiene asignado el mes actual.
    """
    return junta.participantes.filter(mes_elegido=mes).first()


# --- VISTAS API (JSON) ---

@csrf_exempt
def api_crear_junta(request):
    if request.method != "POST":
        return JsonResponse({"status": "error", "message": "Método no permitido"}, status=405)
        
    try:
        data = json.loads(request.body)
        
        # --- 1. VALIDACIONES Y PARSEO ---
        try:
            num_participantes = int(data['numero_participantes'])
            mes_organizador = int(data['mes_ganador_organizador'])
            # USDC usa 6 decimales. Guardamos con esa precisión exacta.
            monto_aporte = Decimal(str(data['cantidad_aporte'])).quantize(Decimal("1.000000"))
        except (ValueError, TypeError, KeyError):
            return JsonResponse({"status": "error", "message": "Datos numéricos inválidos o incompletos"}, status=400)

        if monto_aporte < Decimal("3") or monto_aporte > Decimal("60"):
            return JsonResponse({"status": "error", "message": "El aporte debe estar entre 3 y 60 USDC."}, status=400)

        if mes_organizador > num_participantes or mes_organizador < 1:
            return JsonResponse({"status": "error", "message": "Mes de organizador fuera de rango"}, status=400)

        direccion_org = data['direccion_organizador'].upper().strip()

        # --- 2. GENERACIÓN DE CÓDIGO ÚNICO ---
        while True:
            codigo = ''.join(random.choices(string.ascii_uppercase + string.digits, k=6))
            if not Junta.objects.filter(codigo=codigo).exists():
                break        
        
        # --- 3. PERSISTENCIA ATÓMICA ---
        with transaction.atomic():
            nueva_junta = Junta.objects.create(
                codigo=codigo,
                direccion_organizador=direccion_org,
                numero_participantes=num_participantes,
                cantidad_aporte=monto_aporte,
                mes_ganador_organizador=mes_organizador,
                estado="ABIERTA",
                mes_actual=1,
                contract_address=settings.STELLAR_CONTRACT_ID,
            )

            # Crea la junta en Soroban y guarda su blockchain_id real
            ok_chain, res_chain = crear_junta_blockchain(nueva_junta)
            if not ok_chain:
                raise RuntimeError(f"Error creando junta en Soroban: {res_chain}")

            # Registramos al organizador (su colateral se confirma en el siguiente paso vía Stellar)
            Participante.objects.create(
                junta=nueva_junta,
                direccion=direccion_org,
                mes_elegido=mes_organizador,
                pago_colateral=False,
                elegible_interes=True,
                cuotas_pagadas=0,
            )

        logger.info(
            f"✅ Junta {codigo} creada por {direccion_org} | Soroban ID={nueva_junta.blockchain_id}"
        )

        return JsonResponse({
            "status": "ok",
            "codigo": codigo,
            "junta_id": nueva_junta.id,
            "blockchain_id": nueva_junta.blockchain_id,
            "monto_aporte": str(monto_aporte),
        })

    except json.JSONDecodeError:
        return JsonResponse({"status": "error", "message": "JSON malformado"}, status=400)
    except Exception as e:
        logger.error(f"❌ Error crítico en api_crear_junta: {str(e)}")
        return JsonResponse({"status": "error", "message": "Error interno del servidor"}, status=500)

def api_buscar_junta(request, codigo):
    # Limpiamos el código recibido
    codigo_clean = codigo.upper().strip()
    junta = Junta.objects.filter(codigo=codigo_clean).first()
    
    if junta:
        return JsonResponse({
            "status": "ok",
            "junta": {  # Usamos # para comentarios en Python
                "codigo": junta.codigo,
                "cantidad_aporte": str(junta.cantidad_aporte),
                "direccion_organizador": junta.direccion_organizador,
                "participantes_actuales": junta.participantes.count(),
                "numero_participantes": junta.numero_participantes,
                "estado": junta.estado
            }
        })
    
    return JsonResponse({"status": "error", "message": "Junta no encontrada"}, status=404)

@csrf_exempt
def confirmar_pago_colateral(request):
    if request.method != "POST":
        return JsonResponse({"status": "error", "message": "Método no permitido"}, status=405)

    try:
        data = json.loads(request.body)
        print("📦 Datos recibidos:", data)

        junta_id = data.get('junta_id')
        wallet_addr = data.get('wallet', '').upper().strip()
        mes_raw = data.get('mes_elegido')

        print(f"junta_id: {junta_id}, wallet: {wallet_addr}, mes: {mes_raw}")

        if not junta_id or not wallet_addr or mes_raw is None:
            print("❌ Datos incompletos — falta junta_id, wallet o mes_elegido")
            return JsonResponse({"status": "error", "message": "Datos incompletos."}, status=400)

        mes_deseado = int(mes_raw)

        with transaction.atomic():
            junta = Junta.objects.select_for_update().get(id=junta_id)
            print(f"✅ Junta encontrada: {junta.codigo} | Estado: {junta.estado} | blockchain_id: {junta.blockchain_id}")
        
            # ✅ VALIDACIÓN 1 — Verificar colateral en Soroban
            try:
                if junta.blockchain_id:
                    client = get_stellar_client()
                    estado_p = client.get_participant(
                        int(junta.blockchain_id), wallet_addr
                    )
                    colateral_onchain = (
                        int(estado_p.get("collateral_balance", 0)) if estado_p else 0
                    )
                    print(f"🔗 Colateral on-chain (stroops): {colateral_onchain}")
                else:
                    colateral_onchain = 0
                    print("⚠️ blockchain_id es None — saltando verificación on-chain")
            except Exception as e:
                logger.error(f"Error verificando colateral on-chain: {str(e)}")
                colateral_onchain = 0

            if colateral_onchain > 0:
                print("⚠️ Ya pagó colateral en blockchain — sincronizando Django")
                Participante.objects.update_or_create(
                    junta=junta,
                    direccion=wallet_addr,
                    defaults={
                        'mes_elegido': mes_deseado,
                        'pago_colateral': True,
                        'elegible_interes': True,
                        'fue_compensado_este_mes': False
                    }
                )

                # ✅ Verificar si la junta debe activarse
                pagados = Participante.objects.filter(
                    junta=junta,
                    pago_colateral=True
                ).count()
                print(f"📊 Pagados: {pagados} / {junta.numero_participantes}")

                if pagados >= junta.numero_participantes:
                    junta.estado = "ACTIVA"
                    junta.mes_actual = 1
                    junta.fecha_inicio_activa = timezone.now()
                    junta.participantes.update(pago_aporte_mes_actual=False)
                    junta.save()
                    print("🚀 Junta activada!")

                return JsonResponse({
                    "status": "ok",
                    "message": "Colateral confirmado desde blockchain.",
                    "junta_estado": junta.estado
                })

            # ✅ VALIDACIÓN 2 — Ya marcado como pagado en Django
            ya_pago_colateral = Participante.objects.filter(
                junta=junta,
                direccion=wallet_addr,
                pago_colateral=True
            ).exists()
            print(f"🔍 ya_pago_colateral en Django: {ya_pago_colateral}")

            if ya_pago_colateral:
                return JsonResponse({
                    "status": "ok",
                    "message": "Colateral ya registrado.",
                    "junta_estado": junta.estado
                })

            # ✅ VALIDACIÓN 3 — El mes ya está ocupado por otro participante
            mes_ocupado = Participante.objects.filter(
                junta=junta,
                mes_elegido=mes_deseado
            ).exclude(direccion=wallet_addr).exists()
            print(f"🔍 mes_ocupado: {mes_ocupado}")

            if mes_ocupado:
                return JsonResponse({
                    "status": "error",
                    "message": "Este turno ya ha sido tomado por otro participante."
                }, status=400)

            # ✅ VALIDACIÓN 4 — La junta debe estar abierta
            print(f"🔍 Estado junta: {junta.estado}")
            if junta.estado not in ["ABIERTA", "DESCANSO"]:
                return JsonResponse({
                    "status": "error",
                    "message": f"La junta no está abierta. Estado: {junta.estado}"
                }, status=400)

            # Registro del participante
            participante, created = Participante.objects.update_or_create(
                junta=junta,
                direccion=wallet_addr,
                defaults={
                    'mes_elegido': mes_deseado,
                    'pago_colateral': True,
                    'elegible_interes': True,
                    'fue_compensado_este_mes': False
                }
            )
            print(f"✅ Participante {'creado' if created else 'actualizado'}: {wallet_addr}")

            # Conteo para activar la junta
            pagados = Participante.objects.filter(
                junta=junta,
                pago_colateral=True
            ).count()
            print(f"📊 Pagados: {pagados} / {junta.numero_participantes}")

            if pagados >= junta.numero_participantes:
                junta.estado = "ACTIVA"
                junta.mes_actual = 1
                junta.fecha_inicio_activa = timezone.now()
                junta.participantes.update(pago_aporte_mes_actual=False)
                junta.save()
                print("🚀 Junta activada!")

            return JsonResponse({
                "status": "ok",
                "message": "Participación y colateral confirmados",
                "junta_estado": junta.estado
            })

    except Junta.DoesNotExist:
        return JsonResponse({"status": "error", "message": "Junta no encontrada."}, status=404)
    except Exception as e:
        logger.error(f"Error en confirmar_pago_colateral: {str(e)}")
        print(f"❌ Error crítico: {str(e)}")
        return JsonResponse({"status": "error", "message": str(e)}, status=500)

@csrf_exempt
def confirmar_pago_aporte(request):
    if request.method != "POST":
        return JsonResponse({"status": "error", "message": "Método no permitido"}, status=405)
    try:
        data = json.loads(request.body)
        junta_id = data.get('junta_id')
        wallet_addr = data.get('wallet', '').upper().strip()

        if not junta_id or not wallet_addr:
            return JsonResponse({"status": "error", "message": "Datos incompletos."}, status=400)

        with transaction.atomic():
            junta = get_object_or_404(Junta.objects.select_for_update(), id=junta_id)
            participante = get_object_or_404(Participante, junta=junta, direccion=wallet_addr)

            # ✅ VALIDACIÓN 1 — Ya marcado como pagado en Django
            if participante.pago_aporte_mes_actual:
                return JsonResponse({
                    "status": "error",
                    "message": "Ya realizaste el aporte de este mes."
                }, status=400)

            # ✅ VALIDACIÓN 2 — Verificar estado en Soroban
            try:
                if junta.blockchain_id:
                    client = get_stellar_client()
                    estado_p = client.get_participant(
                        int(junta.blockchain_id), participante.direccion
                    )
                    rounds_paid = int(estado_p.get("rounds_paid", 0)) if estado_p else 0
                    aporte_onchain = rounds_paid >= int(junta.mes_actual)
                else:
                    aporte_onchain = False
            except Exception as e:
                logger.error(f"Error verificando aporte on-chain: {str(e)}")
                aporte_onchain = False

            if aporte_onchain:
                if not participante.pago_aporte_mes_actual:
                    participante.cuotas_pagadas += 1
                participante.pago_aporte_mes_actual = True
                participante.fecha_ultimo_aporte = timezone.now()
                participante.save()
                return JsonResponse({
                    "status": "ok",
                    "message": "Aporte verificado on-chain y confirmado.",
                })

            # ✅ VALIDACIÓN 3 — Junta debe estar activa
            if junta.estado != "ACTIVA":
                return JsonResponse({
                    "status": "error",
                    "message": f"La junta no está activa. Estado: {junta.estado}"
                }, status=400)

            # Registrar pago
            if not participante.pago_aporte_mes_actual:
                participante.cuotas_pagadas += 1
            participante.pago_aporte_mes_actual = True
            participante.fecha_ultimo_aporte = timezone.now()
            participante.save()

            return JsonResponse({"status": "ok", "message": "Aporte confirmado correctamente."})

    except Exception as e:
        logger.error(f"Error confirmando aporte: {str(e)}")
        return JsonResponse({"status": "error", "message": str(e)}, status=400)

@csrf_exempt
def api_liquidar_ronda(request, codigo):
    if request.method != "POST":
        return JsonResponse({"status": "error", "message": "Método no permitido"}, status=405)
    
    try:
        with transaction.atomic():
            # 1. BLOQUEO Y VALIDACIÓN
            try:
                # El nowait=True evita que el request se quede colgado esperando el lock
                junta = Junta.objects.select_for_update(nowait=True).get(codigo=codigo.upper())
            except (Junta.DoesNotExist):
                return JsonResponse({"status": "error", "message": "Junta no encontrada"}, status=404)
            except Exception: # DatabaseError si la fila está bloqueada
                return JsonResponse({"status": "error", "message": "La liquidación ya está siendo procesada por otro nodo."}, status=409)
            
            if junta.estado != "ACTIVA":
                return JsonResponse({"status": "error", "message": f"Estado inválido: {junta.estado}"}, status=400)

            # 2. IDENTIFICAR GANADOR DEL MES
            ganador = junta.participantes.filter(mes_elegido=junta.mes_actual).first()
            if not ganador:
                return JsonResponse({"status": "error", "message": "No hay un participante asignado para el mes actual."}, status=400)

            if ganador.pool_cobrado:
                return JsonResponse({"status": "error", "message": "El pago de este mes ya fue realizado."}, status=400)

            # 3. EJECUCIÓN EN BLOCKCHAIN (Paso Crítico)
            # Nota: procesar_pago_blockchain debe aplicar el descuento regresivo si ganador == organizador
            # según la instrucción de que el descuento llega a cero en el mes 10.
            exito, resultado_tx = procesar_pago_blockchain(junta, ganador)

            if not exito:
                # No lanzamos excepción para no revertir la DB si queremos loguear el error, 
                # pero aquí la transacción atómica se mantendrá intacta si salimos con error.
                return JsonResponse({"status": "error", "message": f"Error en Blockchain: {resultado_tx}"}, status=500)

            # 4. ACTUALIZACIÓN DE ESTADOS POST-ÉXITO
            ganador.pool_cobrado = True
            ganador.save()
            
            resumen_cierre = []
            
            # Lógica de transición de meses o finalización
            if junta.mes_actual < junta.numero_participantes:
                junta.estado = "DESCANSO"
                # El descanso permite que los usuarios paguen el siguiente aporte con calma
                junta.fecha_inicio_activa = timezone.now() + timedelta(minutes=5) 
                junta.mes_actual += 1
            else:
                # --- CIERRE DE JUNTA (MES 10 O FINAL) ---
                junta.estado = "FINALIZADA"
                junta.fecha_inicio_activa = None
                
                # Regla V2.6: Devolución de colaterales + Bono TREA (Intereses acumulados)
                resumen_cierre = liquidar_todos_los_colaterales(junta)
                

            junta.save()

            return JsonResponse({
                "status": "ok",
                "tx_hash": resultado_tx,
                "nuevo_estado": junta.estado,
                "mes_completado": junta.mes_actual - 1 if junta.estado == "DESCANSO" else junta.mes_actual,
                "resumen": resumen_cierre
            })

    except Exception as e:
        logger.error(f"Fallo catastrófico en liquidación: {str(e)}")
        return JsonResponse({"status": "error", "message": "Error interno al procesar liquidación"}, status=500)

@csrf_exempt
def api_mi_historial(request):
    wallet = request.GET.get('wallet', '').upper().strip()
    
    if not wallet:
        return JsonResponse({"status": "ok", "juntas": []})

    try:
        # Filtramos participaciones del usuario
        participaciones = Participante.objects.filter(direccion__iexact=wallet).select_related('junta')
        
        historial = []
        for p in participaciones:
            # Determinamos si recibió el pozo (ganador) basándonos en pool_cobrado
            # o si es el organizador en su mes asignado
            es_ganador = p.pool_cobrado or (
                p.direccion.upper() == p.junta.direccion_organizador.upper() and
                p.junta.mes_actual == p.junta.mes_ganador_organizador
            )

            historial.append({
                "codigo": p.junta.codigo,
                "junta_id": p.junta.blockchain_id,
                "estado": p.junta.estado,
                "mes_elegido": p.mes_elegido,
                "es_ganador": es_ganador,
                "monto_base": str(p.junta.cantidad_aporte),
                # Usamos monto_total_liquidado que ya existe en tu modelo Participante
                "monto_real": str(p.monto_total_liquidado) if p.colateral_devuelto else "0"
            })

        return JsonResponse({"status": "ok", "juntas": historial})

    except Exception as e:
        # Esto imprimirá el error real en tu consola para que lo veas
        import traceback
        print(traceback.format_exc())
        return JsonResponse({"status": "error", "message": "Error interno del servidor"}, status=500)

@csrf_exempt
def cron_liquidar_ronda(request):
    """
    Endpoint protegido para disparar 'liquidar_ronda' vía cron externo
    (GitHub Actions). Reemplaza al antiguo monitor.sh de Railway.
    """
    secret = request.headers.get("X-Cron-Secret")
    if not secret or secret != os.environ.get("CRON_SECRET"):
        return HttpResponseForbidden("No autorizado")

    call_command("liquidar_ronda")
    return JsonResponse({"status": "ok"})


@csrf_exempt
@require_POST
def api_stellar_preparar_tx(request):
    try:
        data = json.loads(request.body or "{}")
        tipo = (data.get("tipo") or "").upper()
        blockchain_id = int(data.get("blockchain_id"))
        wallet = (data.get("wallet") or "").strip().upper()

        if not wallet.startswith("G"):
            return JsonResponse({"status": "error", "message": "Dirección Stellar inválida."}, status=400)

        from .utils import get_stellar_client
        client = get_stellar_client()

        if tipo == "COLATERAL":
            xdr = client.build_join_junta_xdr(blockchain_id, wallet)
        elif tipo == "APORTE":
            xdr = client.build_pay_round_xdr(blockchain_id, wallet)
        else:
            return JsonResponse({"status": "error", "message": f"Tipo inválido: {tipo}"}, status=400)

        return JsonResponse({"status": "ok", "xdr": xdr})
    except Exception as e:
        logger.error(f"❌ Error en api_stellar_preparar_tx: {e}")
        return JsonResponse({"status": "error", "message": str(e)}, status=500)


@csrf_exempt
@require_POST
def api_stellar_enviar_tx(request):
    try:
        data = json.loads(request.body or "{}")
        signed_xdr = (data.get("signed_xdr") or "").strip()
        if not signed_xdr:
            return JsonResponse({"status": "error", "message": "Falta signed_xdr."}, status=400)

        from .utils import get_stellar_client
        client = get_stellar_client()
        tx_hash, _ = client.submit_signed_xdr(signed_xdr)
        return JsonResponse({"status": "ok", "tx_hash": tx_hash})
    except Exception as e:
        logger.error(f"❌ Error en api_stellar_enviar_tx: {e}")
        return JsonResponse({"status": "error", "message": str(e)}, status=500)
