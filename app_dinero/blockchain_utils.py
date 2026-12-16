# app_dinero/blockchain_utils.py
from web3 import Web3
from django.conf import settings
from decimal import Decimal


def get_blockchain_connection():
    """Establece conexión con el RPC de Scroll Sepolia."""
    w3 = Web3(Web3.HTTPProvider(settings.RPC_URL))
    if not w3.is_connected():
        raise Exception("Error: No se pudo conectar al nodo RPC de Scroll")
    return w3


def get_private_key():
    """Obtiene la clave privada con el prefijo 0x que Web3 necesita."""
    key = settings.ADMIN_PRIVATE_KEY
    if not key:
        raise ValueError("❌ ADMIN_PRIVATE_KEY no está configurada en las variables de entorno")
    if not key.startswith('0x'):
        key = '0x' + key
    if len(key) != 66:  # 0x + 64 chars
        raise ValueError(f"❌ Clave privada inválida: tiene {len(key)} chars, necesita 66 (con 0x)")
    return key


def get_admin_account(w3):
    """Obtiene la cuenta admin desde la clave privada."""
    return w3.eth.account.from_key(get_private_key())


def ejecutar_pago_ganador(junta_id, wallet_ganador, monto_usdc, mes):
    """
    Ejecuta la función payWinner en el Smart Contract.
    monto_usdc: Viene de Django como Decimal (ej: 100.00)
    """
    try:
        w3 = get_blockchain_connection()
        admin_account = get_admin_account(w3)

        # Cargar contrato
        contract = w3.eth.contract(
            address=settings.ADMINPOOL_ADDRESS,
            abi=settings.ADMINPOOL_ABI
        )

        # 1. Conversión de Decimal a Unidades de Token (6 decimales para USDC)
        monto_unidades = int(Decimal(str(monto_usdc)) * Decimal("1000000"))

        # 2. Dirección con Checksum
        wallet_ganador_clean = w3.to_checksum_address(wallet_ganador)

        # 3. Construir transacción
        tx = contract.functions.payWinner(
            int(junta_id),
            wallet_ganador_clean,
            monto_unidades,
            int(mes)
        ).build_transaction({
            'from': admin_account.address,
            'nonce': w3.eth.get_transaction_count(admin_account.address),
            'gas': 300000,
            'gasPrice': w3.eth.gas_price,
            'chainId': 534351  # Scroll Sepolia
        })

        # 4. Firmar y enviar
        signed_tx = w3.eth.account.sign_transaction(tx, get_private_key())
        tx_hash = w3.eth.send_raw_transaction(signed_tx.raw_transaction)

        return w3.to_hex(tx_hash)

    except Exception as e:
        print(f"❌ Error en Blockchain: {str(e)}")
        raise Exception(f"Fallo en la transacción: {str(e)}")