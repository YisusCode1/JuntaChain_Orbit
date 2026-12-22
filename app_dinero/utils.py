import logging
from decimal import Decimal, ROUND_DOWN

from django.conf import settings

from app_dinero.stellar.client import JuntaChainClient, from_stroops

logger = logging.getLogger("pagos_juntas")


def get_stellar_client() -> JuntaChainClient:
    return JuntaChainClient(
        rpc_url=settings.STELLAR_RPC_URL,
        network_passphrase=settings.STELLAR_NETWORK_PASSPHRASE,
        contract_id=settings.STELLAR_CONTRACT_ID,
        token_id=settings.STELLAR_TOKEN_ID,
        admin_secret=settings.STELLAR_ADMIN_SECRET,
    )


def obtener_saldo_usdc(wallet_address: str) -> Decimal:
    try:
        return get_stellar_client().get_token_balance(wallet_address)
    except Exception as e:
        logger.error(f"Error consultando saldo USDC Stellar: {e}")
        return Decimal("0")


def calcular_cuota_con_descuento_usdc(junta) -> Decimal:
    mes = int(junta.mes_actual)
    cuota_base = Decimal(str(junta.cantidad_aporte))
    factor_descuento = max(
        Decimal("0"), Decimal("0.10") - (Decimal("0.01") * Decimal(str(mes)))
    )
    cuota_final = cuota_base * (Decimal("1") - factor_descuento)
    return cuota_final.quantize(Decimal("1.00"))


def calcular_monto_ganador_con_descuento(junta) -> Decimal:
    n = Decimal(str(junta.numero_participantes))
    mes = Decimal(str(junta.mes_actual))

    pozo_bruto = Decimal(str(junta.cantidad_aporte)) * n
    tasa_actual = max(
        Decimal("0.054") - (Decimal("0.006") * (mes - Decimal("1"))),
        Decimal("0"),
    )
    monto_payout = pozo_bruto * (Decimal("1") - tasa_actual)
    return monto_payout.quantize(Decimal("1.000000"), rounding=ROUND_DOWN)


def _junta_onchain_id(junta) -> int:
    if not junta.blockchain_id:
        raise ValueError(f"La junta {junta.codigo} no tiene blockchain_id asignado.")
    return int(junta.blockchain_id)


def crear_junta_blockchain(junta) -> tuple[bool, int | str]:
    """Registra la junta en Soroban y guarda su blockchain_id."""
    try:
        client = get_stellar_client()
        tx_hash, junta_id = client.create_junta(
            contribution_amount=junta.cantidad_aporte,
            max_participants=int(junta.numero_participantes),
        )
        junta.blockchain_id = int(junta_id)
        junta.save(update_fields=["blockchain_id"])
        logger.info(
            f"✅ Junta {junta.codigo} creada en Soroban | ID={junta_id} | tx={tx_hash}"
        )
        return True, int(junta_id)
    except Exception as e:
        logger.error(f"❌ Error creando junta en Soroban: {e}")
        return False, str(e)


def compensar_impagos_blockchain(junta, morosos):
    client = get_stellar_client()
    junta_id = _junta_onchain_id(junta)
    errores = []

    for moroso in morosos:
        try:
            tx_hash, _ = client.compensate_default(junta_id, moroso.direccion)
            moroso.conteo_morosidad += 1
            moroso.elegible_interes = False
            moroso.fue_compensado_este_mes = True
            moroso.save()
            logger.info(f"⚠️ Moroso compensado {moroso.direccion} | tx={tx_hash}")
        except Exception as e:
            logger.error(f"❌ Fallo compensación para {moroso.direccion}: {e}")
            errores.append(str(e))

    return not bool(errores), errores


def procesar_pago_blockchain(junta, ganador):
    """Compensa morosos pendientes de la ronda y paga el pozo al ganador en Soroban."""
    try:
        client = get_stellar_client()
        junta_id = _junta_onchain_id(junta)

        morosos = list(
            junta.participantes.filter(
                pago_aporte_mes_actual=False, pago_colateral=True
            )
        )

        for moroso in morosos:
            moroso.elegible_interes = False
            moroso.save(update_fields=["elegible_interes"])

            logger.info(f"⚠️ Compensando moroso {moroso.direccion} (junta {junta_id})")
            tx_comp, _ = client.compensate_default(junta_id, moroso.direccion)
            moroso.conteo_morosidad += 1
            moroso.fue_compensado_este_mes = True
            moroso.save()
            logger.info(f"✅ Compensación confirmada: {tx_comp}")

        logger.info(
            f"🏆 Ejecutando distribute_pot Mes {junta.mes_actual} para {ganador.direccion}"
        )
        tx_pago, payout_real = client.distribute_pot(junta_id, ganador.direccion)
        logger.info(
            f"✅ Payout confirmado: {payout_real} USDC | tx={tx_pago}"
        )

        for p in junta.participantes.filter(pago_aporte_mes_actual=True):
            p.cuotas_pagadas += 1
            p.save(update_fields=["cuotas_pagadas"])

        for m in morosos:
            m.cuotas_pagadas += 1
            m.save(update_fields=["cuotas_pagadas"])

        return True, tx_pago

    except Exception as e:
        logger.error(f"❌ Error en procesar_pago_blockchain: {e}")
        return False, str(e)


def procesar_devolucion_colateral(junta, participante, nonce=None):
    """Devuelve colateral (+ bono cumplidor si aplica) usando return_collateral en Soroban."""
    try:
        participante.refresh_from_db()
        if participante.colateral_devuelto:
            logger.warning(
                f"⚠️ Colateral ya devuelto para {participante.direccion}, saltando..."
            )
            return True, "Ya procesado"

        client = get_stellar_client()
        junta_id = _junta_onchain_id(junta)

        # Leemos el colateral restante antes de liquidar para calcular el bono exacto en BD
        estado_onchain = client.get_participant(junta_id, participante.direccion)
        colateral_antes = from_stroops(int(estado_onchain["collateral_balance"]))

        tx_hash, monto_total = client.return_collateral(junta_id, participante.direccion)
        interes_ganado = max(monto_total - colateral_antes, Decimal("0"))

        participante.colateral_devuelto = True
        participante.monto_total_liquidado = monto_total
        participante.interes_ganado_final = interes_ganado
        participante.tx_hash_liquidacion = tx_hash
        if participante.conteo_morosidad > 0:
            participante.elegible_interes = False
        participante.save()

        logger.info(
            f"✅ Colateral devuelto a {participante.direccion}: {monto_total} USDC "
            f"(bono: {interes_ganado}) | tx={tx_hash}"
        )
        return True, tx_hash

    except Exception as e:
        logger.error(f"❌ Error crítico en liquidación: {e}")
        return False, str(e)


def cobrar_ganancias_admin(junta=None):
    """Retira spread + fees de protocolo de una junta completada hacia treasury."""
    if junta is None:
        return False, "Se requiere especificar la junta para retirar treasury en Soroban."
    try:
        client = get_stellar_client()
        junta_id = _junta_onchain_id(junta)
        tx_hash, monto = client.withdraw_treasury(junta_id)
        logger.info(f"✅ Treasury retirado (junta {junta_id}): {monto} USDC | tx={tx_hash}")
        return True, tx_hash
    except Exception as e:
        logger.error(f"❌ Error al retirar ganancias en Soroban: {e}")
        return False, str(e)


def liquidar_todos_los_colaterales(junta):
    logger.info(f"🏁 INICIANDO CIERRE FINAL EN SOROBAN: {junta.codigo}")

    participantes = junta.participantes.filter(
        pago_colateral=True,
        colateral_devuelto=False,
    ).order_by("mes_elegido")

    if not participantes.exists():
        logger.info("No hay colaterales pendientes por devolver.")
        return []

    resumen = []
    for p in participantes:
        exito, resultado = procesar_devolucion_colateral(junta, p)
        if exito:
            resumen.append(
                {
                    "wallet": p.direccion,
                    "exito": True,
                    "tx": resultado,
                    "monto": str(p.monto_total_liquidado),
                }
            )
        else:
            resumen.append(
                {
                    "wallet": p.direccion,
                    "exito": False,
                    "error": resultado,
                }
            )

    if any(r["exito"] for r in resumen):
        junta.estado = "FINALIZADA"
        junta.save(update_fields=["estado"])
        logger.info(f"🏆 Cierre completado para {junta.codigo}")

        if not junta.participantes.filter(
            pago_colateral=True, colateral_devuelto=False
        ).exists():
            logger.info("💰 Retirando ganancias al treasury...")
            exito_retiro, res_retiro = cobrar_ganancias_admin(junta)
            if exito_retiro:
                logger.info(f"✅ Ganancias retiradas: {res_retiro}")
            else:
                logger.warning(f"⚠️ Sin ganancias o error: {res_retiro}")

    return resumen


def privy_context(request):
    return {
        "privy_app_id": settings.PRIVY_APP_ID,
        "privy_client_id": settings.PRIVY_CLIENT_ID,
        "stellar_contract_id": settings.STELLAR_CONTRACT_ID,
        "stellar_token_id": settings.STELLAR_TOKEN_ID,
        "stellar_rpc_url": settings.STELLAR_RPC_URL,
        "stellar_network_passphrase": settings.STELLAR_NETWORK_PASSPHRASE,
    }