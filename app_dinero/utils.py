import logging
from decimal import Decimal, ROUND_DOWN
from web3 import Web3
from django.conf import settings

# Configuración del log
logger = logging.getLogger('pagos_juntas')

# Inicialización de Web3 global
W3 = Web3(Web3.HTTPProvider(settings.RPC_URL))

USDC_ABI = [
    {"inputs":[],"name":"decimals","outputs":[{"internalType":"uint8","name":"","type":"uint8"}],"stateMutability":"view","type":"function"},
    {"inputs":[{"internalType":"address","name":"account","type":"address"}],"name":"balanceOf","outputs":[{"internalType":"uint256","name":"","type":"uint256"}],"stateMutability":"view","type":"function"},
    {"inputs":[{"internalType":"address","name":"to","type":"address"},{"internalType":"uint256","name":"value","type":"uint256"}],"name":"transfer","outputs":[{"internalType":"bool","name":"","type":"bool"}],"stateMutability":"nonpayable","type":"function"}
]

def obtener_contrato():
    try:
        return W3.eth.contract(
            address=W3.to_checksum_address(settings.ADMINPOOL_ADDRESS),
            abi=settings.ADMINPOOL_ABI
        )
    except Exception as e:
        logger.error(f"Error cargando contrato: {e}")
        return None

def obtener_contrato_usdc():
    if not hasattr(settings, 'USDC_ADDRESS') or not settings.USDC_ADDRESS:
        logger.error("❌ ERROR: USDC_ADDRESS no configurada")
        return None
    try:
        return W3.eth.contract(
            address=W3.to_checksum_address(settings.USDC_ADDRESS),
            abi=USDC_ABI
        )
    except Exception as e:
        logger.error(f"❌ Error cargando contrato USDC: {e}")
        return None

def obtener_saldo_usdc(wallet_address):
    contrato = obtener_contrato_usdc()
    if not contrato:
        return Decimal("0")
    try:
        balance_unidades = contrato.functions.balanceOf(W3.to_checksum_address(wallet_address)).call()
        return Decimal(balance_unidades) / Decimal("1000000")
    except Exception as e:
        logger.error(f"Error consultando saldo USDC: {e}")
        return Decimal("0")

def calcular_cuota_con_descuento_usdc(junta):
    mes = int(junta.mes_actual)
    cuota_base = Decimal(str(junta.cantidad_aporte))
    factor_descuento = max(Decimal("0"), Decimal("0.10") - (Decimal("0.01") * Decimal(str(mes))))
    cuota_final = cuota_base * (Decimal("1") - factor_descuento)
    return cuota_final.quantize(Decimal("1.00"))

def calcular_monto_ganador_con_descuento(junta):
    n = Decimal(str(junta.numero_participantes))
    mes = Decimal(str(junta.mes_actual))

    pozo_bruto = Decimal(str(junta.cantidad_aporte)) * n

    tasa_inicial = Decimal("0.054")
    reduccion_mensual = Decimal("0.006")

    tasa_actual = tasa_inicial - (reduccion_mensual * (mes - Decimal("1")))
    tasa_actual = max(tasa_actual, Decimal("0"))

    monto_payout = pozo_bruto * (Decimal("1") - tasa_actual)

    return monto_payout.quantize(Decimal("1.000000"), rounding=ROUND_DOWN)

def ejecutar_tx_contrato(funcion_contrato, motivo, codigo_junta, manual_nonce=None):
    try:
        admin_wallet = W3.to_checksum_address(settings.ADMIN_WALLET)
        nonce = manual_nonce if manual_nonce is not None else W3.eth.get_transaction_count(admin_wallet, 'pending')
        precio_gas_actual = int(W3.eth.gas_price * 1.20)

        try:
            gas_limit = int(funcion_contrato.estimate_gas({'from': admin_wallet}) * 1.70)
        except:
            gas_limit = 400000

        tx_dict = funcion_contrato.build_transaction({
            'from': admin_wallet,
            'chainId': 534351,
            'nonce': nonce,
            'gas': gas_limit,
            'gasPrice': precio_gas_actual,
        })

        # ✅ Fix: prefijo 0x para Web3
        private_key = settings.ADMIN_PRIVATE_KEY
        if not private_key.startswith('0x'):
            private_key = '0x' + private_key

        signed_tx = W3.eth.account.sign_transaction(tx_dict, private_key)
        tx_hash = W3.eth.send_raw_transaction(signed_tx.raw_transaction)
        receipt = W3.eth.wait_for_transaction_receipt(tx_hash, timeout=300)

        if receipt['status'] == 0:
            return False, f"Revertida: {tx_hash.hex()}"

        return True, tx_hash.hex()
    except Exception as e:
        logger.error(f"❌ FALLO BLOCKCHAIN ({motivo}) [{codigo_junta}]: {str(e)}")
        return False, str(e)

def procesar_pago_blockchain(junta, ganador):
    contrato_logica = obtener_contrato()

    try:
        from eth_account import Account
        private_key = settings.ADMIN_PRIVATE_KEY
        if not private_key.startswith('0x'):
            private_key = '0x' + private_key

        admin_account = Account.from_key(private_key)
        current_nonce = W3.eth.get_transaction_count(admin_account.address, 'pending')

        morosos = junta.participantes.filter(pago_aporte_mes_actual=False, pago_colateral=True)

        monto_comp_usd = (Decimal(str(junta.cantidad_aporte)) * Decimal("1.01")).quantize(Decimal("1.000000"), rounding=ROUND_DOWN)
        monto_comp_unidades = int(monto_comp_usd * 10**6)

        for moroso in morosos:
            moroso.elegible_interes = False
            moroso.save()

            logger.info(f"⚠️ Compensando moroso {moroso.direccion}")

            funcion_comp = contrato_logica.functions.compensarImpago(
                int(junta.id),
                W3.to_checksum_address(moroso.direccion),
                monto_comp_unidades
            )

            exito_comp, res = ejecutar_tx_contrato(funcion_comp, "COMPENSAR", junta.codigo, manual_nonce=current_nonce)

            if exito_comp:
                moroso.conteo_morosidad += 1
                moroso.fue_compensado_este_mes = True
                moroso.save()
                current_nonce += 1
            else:
                logger.error(f"❌ Fallo compensación para {moroso.direccion}: {res}")
                return False, f"Fallo compensación: {res}"

        monto_ganador_usd = calcular_monto_ganador_con_descuento(junta)
        monto_ganador_unidades = int(monto_ganador_usd * 10**6)

        logger.info(f"🏆 Payout Mes {junta.mes_actual} para {ganador.direccion}: ${monto_ganador_usd}")

        funcion_pago = contrato_logica.functions.payWinner(
            int(junta.id),
            W3.to_checksum_address(ganador.direccion),
            monto_ganador_unidades,
            int(junta.mes_actual)
        )

        exito_pago, res_pago = ejecutar_tx_contrato(funcion_pago, "PAGO_GANADOR", junta.codigo, manual_nonce=current_nonce)

        if exito_pago:
            participantes_cumplidores = junta.participantes.filter(pago_aporte_mes_actual=True)
            for p in participantes_cumplidores:
                p.cuotas_pagadas += 1
                p.save()

            for m in morosos:
                m.cuotas_pagadas += 1
                m.save()

            logger.info(f"✅ Ronda {junta.mes_actual} finalizada exitosamente.")

        return exito_pago, res_pago

    except Exception as e:
        logger.error(f"❌ Error en procesar_pago_blockchain: {e}")
        return False, str(e)

def procesar_devolucion_colateral(junta, participante, nonce=None):
    contrato = obtener_contrato()

    try:
        # ✅ Fix: Verificar que no se haya devuelto ya
        participante.refresh_from_db()
        if participante.colateral_devuelto:
            logger.warning(f"⚠️ Colateral ya devuelto para {participante.direccion}, saltando...")
            return True, "Ya procesado"

        colateral_real_unidades = contrato.functions.colateralOf(
            int(junta.id),
            W3.to_checksum_address(participante.direccion)
        ).call()
        colateral_neto = Decimal(colateral_real_unidades) / Decimal("1000000")

        n = Decimal(str(junta.numero_participantes))
        aporte_base = Decimal(str(junta.cantidad_aporte))
        interes_ganado = Decimal("0")

        # ✅ Fix: verificar elegible_interes Y conteo_morosidad == 0
        if participante.elegible_interes and participante.conteo_morosidad == 0:
            # TREA 1.5% anual = 0.125% mensual × n meses
            interes_ganado = (aporte_base * n * Decimal("0.00125")).quantize(Decimal("1.00"), rounding=ROUND_DOWN)
            monto_total = colateral_neto + interes_ganado
            motivo = "DEVOLUCION_CUMPLIDOR_CON_BONO"
            logger.info(f"✅ Cumplidor: {participante.direccion} | Bono TREA: {interes_ganado} USDC")
        else:
            # ✅ Fix: forzar elegible_interes=False si tiene morosidad
            if participante.conteo_morosidad > 0 and participante.elegible_interes:
                participante.elegible_interes = False
                participante.save()
                logger.warning(f"⚠️ Corrigiendo elegible_interes para moroso: {participante.direccion}")

            cuotas_netas = n - Decimal("1")
            monto_teorico_moroso = (aporte_base * cuotas_netas * Decimal("1.01")).quantize(Decimal("1.00"), rounding=ROUND_DOWN)

            if colateral_neto > monto_teorico_moroso:
                logger.warning(f"⚠️ EXCEDENTE: Ajustando {colateral_neto} → {monto_teorico_moroso}")
                monto_total = monto_teorico_moroso
            else:
                monto_total = colateral_neto

            motivo = "DEVOLUCION_MOROSO_SIN_BONO"
            logger.info(f"⚠️ Moroso: {participante.direccion} | Devolviendo: {monto_total} USDC")

        monto_total = max(monto_total, Decimal("0")).quantize(Decimal("1.00"), rounding=ROUND_DOWN)
        monto_para_contrato = int(monto_total * 10**6)

        logger.info(f"💰 [TX PREPARADA] {participante.direccion}: {monto_total} USDC | Motivo: {motivo}")

        funcion = contrato.functions.devolverColateral(
            int(junta.id),
            W3.to_checksum_address(participante.direccion),
            monto_para_contrato
        )

        exito, tx_res = ejecutar_tx_contrato(funcion, motivo, junta.codigo, manual_nonce=nonce)

        if exito:
            participante.colateral_devuelto = True
            participante.monto_total_liquidado = monto_total
            participante.interes_ganado_final = interes_ganado
            participante.tx_hash_liquidacion = tx_res
            participante.save()

        return exito, tx_res

    except Exception as e:
        logger.error(f"❌ Error crítico en liquidación: {e}")
        return False, str(e)

def liquidar_todos_los_colaterales(junta):
    logger.info(f"🏁 INICIANDO CIERRE FINAL: {junta.codigo}")

    participantes = junta.participantes.filter(
        pago_colateral=True,
        colateral_devuelto=False
    ).order_by('mes_elegido')

    if not participantes.exists():
        logger.info("No hay colaterales pendientes por devolver.")
        return []

    try:
        from eth_account import Account
        private_key = settings.ADMIN_PRIVATE_KEY
        if not private_key.startswith('0x'):
            private_key = '0x' + private_key

        admin_account = Account.from_key(private_key)

        # ✅ Fix: usar 'pending' para evitar duplicados
        current_nonce = W3.eth.get_transaction_count(admin_account.address, 'pending')
        logger.info(f"🔢 Nonce inicial: {current_nonce} para {admin_account.address}")
    except Exception as e:
        logger.error(f"Error crítico obteniendo cuenta/nonce: {e}")
        return []

    resumen = []

    for p in participantes:
        logger.info(f"➡️ Procesando: {p.direccion} | Nonce: {current_nonce}")

        exito, resultado = procesar_devolucion_colateral(junta, p, nonce=current_nonce)

        if exito:
            current_nonce += 1
            resumen.append({
                "wallet": p.direccion,
                "exito": True,
                "tx": resultado,
                "monto": str(p.monto_total_liquidado)
            })
        else:
            logger.error(f"❌ Falló liquidación para {p.direccion}: {resultado}")
            resumen.append({
                "wallet": p.direccion,
                "exito": False,
                "error": resultado
            })

    if any(r['exito'] for r in resumen):
        junta.estado = "FINALIZADA"
        junta.save()
        logger.info(f"🏆 Cierre completado para {junta.codigo}")

        # ← RETIRO AUTOMÁTICO DE GANANCIAS AL OWNER
        logger.info("💰 Retirando ganancias del admin...")
        exito_retiro, res_retiro = cobrar_ganancias_admin()
        if exito_retiro:
            logger.info(f"✅ Ganancias retiradas exitosamente: {res_retiro}")
        else:
            logger.warning(f"⚠️ Sin ganancias disponibles o error: {res_retiro}")

    return resumen

def cobrar_ganancias_admin():
    contrato_logica = obtener_contrato()
    contrato_usdc = obtener_contrato_usdc()

    try:
        total_bloqueado = contrato_logica.functions.totalColateralBloqueado().call()
        balance_total_usdc = contrato_usdc.functions.balanceOf(
            W3.to_checksum_address(settings.ADMINPOOL_ADDRESS)
        ).call()

        if balance_total_usdc <= total_bloqueado:
            logger.info("No hay ganancias en USDC disponibles.")
            return False, "Sin excedentes"

        excedente_unidades = balance_total_usdc - total_bloqueado
        excedente_usd = Decimal(excedente_unidades) / Decimal("1000000")

        if excedente_usd < Decimal("1.00"):
            logger.info(f"Excedente de {excedente_usd} USDC es muy bajo.")
            return False, "Excedente bajo umbral"

        logger.info(f"🚀 Retirando {excedente_usd} USDC de ganancias...")

        funcion = contrato_logica.functions.withdrawFees()
        current_nonce = W3.eth.get_transaction_count(settings.ADMIN_WALLET, 'pending')

        return ejecutar_tx_contrato(funcion, "RETIRO_GANANCIAS", "ADMIN", manual_nonce=current_nonce)

    except Exception as e:
        logger.error(f"❌ Error al retirar ganancias USDC: {e}")
        return False, str(e)

def compensar_impagos_blockchain(junta, morosos):
    contrato = obtener_contrato()
    exitos = []
    errores = []

    current_nonce = W3.eth.get_transaction_count(settings.ADMIN_WALLET, 'pending')

    monto_comp_usd = (junta.cantidad_aporte * Decimal("1.01")).quantize(Decimal("1.00"))
    monto_comp_unidades = int(monto_comp_usd * 10**6)

    for moroso in morosos:
        funcion_comp = contrato.functions.compensarImpago(
            int(junta.id),
            W3.to_checksum_address(moroso.direccion),
            monto_comp_unidades
        )

        exito, res = ejecutar_tx_contrato(funcion_comp, "COMPENSAR", junta.codigo, manual_nonce=current_nonce)

        if exito:
            moroso.conteo_morosidad += 1
            moroso.elegible_interes = False
            moroso.fue_compensado_este_mes = True
            moroso.save()
            exitos.append(moroso.direccion)
            current_nonce += 1
        else:
            errores.append(res)

    return not bool(errores), errores

def depositar_aporte_blockchain(junta, participante, monto_usd):
    contrato = obtener_contrato()
    monto_unidades = int(Decimal(str(monto_usd)) * 10**6)
    logger.info(f"📥 Depositando aporte: {participante.direccion} | {monto_usd} USDC")
    funcion = contrato.functions.depositarAporte(int(junta.id), monto_unidades)
    return ejecutar_tx_contrato(funcion, "DEPOSITO_APORTE", junta.codigo)

def depositar_colateral_blockchain(junta, participante, monto_usd):
    contrato = obtener_contrato()
    monto_unidades = int(Decimal(str(monto_usd)) * 10**6)
    logger.info(f"🔒 Bloqueando colateral: {participante.direccion} | {monto_usd} USDC")
    funcion = contrato.functions.depositarColateral(int(junta.id), monto_unidades)
    return ejecutar_tx_contrato(funcion, "DEPOSITO_COLATERAL", junta.codigo)

def otorgar_permiso_adminpool(private_key_usuario, monto_usd):
    contrato_usdc = obtener_contrato_usdc()
    adminpool_address = W3.to_checksum_address(settings.ADMINPOOL_ADDRESS)
    monto_unidades = int(Decimal(str(monto_usd)) * 10**6)
    funcion = contrato_usdc.functions.approve(adminpool_address, monto_unidades)

def privy_context(request):
    from django.conf import settings
    return {
        "privy_app_id": settings.PRIVY_APP_ID,
        "privy_client_id": settings.PRIVY_CLIENT_ID,
    }