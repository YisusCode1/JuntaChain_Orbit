import os
import time
from decimal import Decimal
from typing import Any, Optional

from stellar_sdk import (
    Account,
    Keypair,
    Network,
    SorobanServer,
    TransactionBuilder,
    scval,
    xdr as stellar_xdr,
)
from stellar_sdk.soroban_rpc import GetTransactionStatus, SendTransactionStatus

STROOPS_PER_UNIT = Decimal("10000000")  # 7 decimales en Stellar (USDC / XLM)

DEFAULT_RPC_URL = "https://soroban-testnet.stellar.org"
DEFAULT_PASSPHRASE = Network.TESTNET_NETWORK_PASSPHRASE
DEFAULT_CONTRACT_ID = "CAFFK7FJXNO73FKYIMZRRU6IER6F7DQ7SEK3FWQYYDM7N33FAGSM3TGU"
DEFAULT_TOKEN_ID = "CDLZFC3SYJYDZT7K67VZ75HPJVIEUVNIXF47ZG2FB2RMQQVU2HHGCYSC"  # SAC native testnet


def to_stroops(amount: Decimal | int | float | str) -> int:
    return int((Decimal(str(amount)) * STROOPS_PER_UNIT).to_integral_value())


def from_stroops(stroops: int) -> Decimal:
    return Decimal(str(stroops)) / STROOPS_PER_UNIT


def _addr_str(value: Any) -> str:
    return value.address if hasattr(value, "address") else str(value)


class JuntaChainClient:
    """Cliente Python (Soroban RPC) para operar JuntaChainPool desde Django."""

    def __init__(
        self,
        rpc_url: Optional[str] = None,
        network_passphrase: Optional[str] = None,
        contract_id: Optional[str] = None,
        token_id: Optional[str] = None,
        admin_secret: Optional[str] = None,
    ):
        self.rpc_url = rpc_url or os.getenv("STELLAR_RPC_URL", DEFAULT_RPC_URL)
        self.network_passphrase = network_passphrase or os.getenv(
            "STELLAR_NETWORK_PASSPHRASE", DEFAULT_PASSPHRASE
        )
        self.contract_id = contract_id or os.getenv(
            "STELLAR_CONTRACT_ID", DEFAULT_CONTRACT_ID
        )
        self.token_id = token_id or os.getenv("STELLAR_TOKEN_ID", DEFAULT_TOKEN_ID)
        self.admin_secret = admin_secret or os.getenv("STELLAR_ADMIN_SECRET", "")
        self.server = SorobanServer(self.rpc_url)

    def _admin_keypair(self) -> Keypair:
        if not self.admin_secret:
            raise ValueError("STELLAR_ADMIN_SECRET no está configurada.")
        return Keypair.from_secret(self.admin_secret)

    # --- Llamadas genéricas (lectura y escritura) ---

    def _simulate_read(
        self,
        contract_id: str,
        function_name: str,
        parameters: list,
        source_public: Optional[str] = None,
    ) -> Any:
        # Cuenta dummy válida solo para simulación read-only
        pub = source_public or "GAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAWHF"
        source = Account(pub, 0)
        tx = (
            TransactionBuilder(source, self.network_passphrase, base_fee=100)
            .append_invoke_contract_function_op(
                contract_id=contract_id,
                function_name=function_name,
                parameters=parameters,
            )
            .set_timeout(30)
            .build()
        )
        sim = self.server.simulate_transaction(tx)
        if sim.error:
            raise RuntimeError(f"Error simulando {function_name}: {sim.error}")
        if not sim.results or not sim.results[0].xdr:
            return None
        val = stellar_xdr.SCVal.from_xdr(sim.results[0].xdr)
        return scval.to_native(val)

    def _invoke_admin(
        self,
        function_name: str,
        parameters: list,
        timeout_seconds: int = 30,
    ) -> tuple[str, Any]:
        kp = self._admin_keypair()
        source = self.server.load_account(kp.public_key)
        tx = (
            TransactionBuilder(source, self.network_passphrase, base_fee=100)
            .append_invoke_contract_function_op(
                contract_id=self.contract_id,
                function_name=function_name,
                parameters=parameters,
            )
            .set_timeout(timeout_seconds)
            .build()
        )
        prepared = self.server.prepare_transaction(tx)
        prepared.sign(kp)

        send_resp = self.server.send_transaction(prepared)
        if send_resp.status == SendTransactionStatus.ERROR:
            raise RuntimeError(
                f"Error enviando {function_name}: {send_resp.error_result_xdr}"
            )

        tx_hash = send_resp.hash
        deadline = time.time() + timeout_seconds
        while time.time() < deadline:
            res = self.server.get_transaction(tx_hash)
            if res.status == GetTransactionStatus.SUCCESS:
                ret_val = None
                if res.result_meta_xdr:
                    meta = stellar_xdr.TransactionMeta.from_xdr(res.result_meta_xdr)
                    soroban_meta = None
                    if getattr(meta, "v4", None) and getattr(meta.v4, "soroban_meta", None):
                        soroban_meta = meta.v4.soroban_meta
                    elif getattr(meta, "v3", None) and getattr(meta.v3, "soroban_meta", None):
                        soroban_meta = meta.v3.soroban_meta
                    if soroban_meta and getattr(soroban_meta, "return_value", None) is not None:
                        ret_val = scval.to_native(soroban_meta.return_value)
                return tx_hash, ret_val
            if res.status == GetTransactionStatus.FAILED:
                raise RuntimeError(f"Transacción {tx_hash} falló on-chain.")
            time.sleep(1.5)

        raise TimeoutError(f"Timeout esperando confirmación de {tx_hash}")

    # --- Lecturas del contrato JuntaChainPool ---

    def version(self) -> int:
        return self._simulate_read(self.contract_id, "version", [])

    def get_junta(self, junta_id: int) -> dict:
        data = self._simulate_read(
            self.contract_id, "get_junta", [scval.to_uint64(int(junta_id))]
        )
        if isinstance(data, dict):
            if "organizer" in data:
                data["organizer"] = _addr_str(data["organizer"])
            if "token" in data:
                data["token"] = _addr_str(data["token"])
        return data

    def get_participant(self, junta_id: int, participant_address: str) -> dict:
        return self._simulate_read(
            self.contract_id,
            "get_participant",
            [scval.to_uint64(int(junta_id)), scval.to_address(participant_address)],
        )

    def get_participants(self, junta_id: int) -> list[str]:
        raw = self._simulate_read(
            self.contract_id, "get_participants", [scval.to_uint64(int(junta_id))]
        )
        return [_addr_str(a) for a in (raw or [])]

    def get_token_balance(self, wallet_address: str) -> Decimal:
        raw = self._simulate_read(
            self.token_id, "balance", [scval.to_address(wallet_address)]
        )
        return from_stroops(int(raw))

    # --- Escrituras del backend (Admin) ---

    def create_junta(
        self,
        contribution_amount: Decimal | int | str,
        max_participants: int,
        organizer_address: Optional[str] = None,
        token_id: Optional[str] = None,
    ) -> tuple[str, int]:
        org = organizer_address or self._admin_keypair().public_key
        tok = token_id or self.token_id
        return self._invoke_admin(
            "create_junta",
            [
                scval.to_address(org),
                scval.to_address(tok),
                scval.to_int128(to_stroops(contribution_amount)),
                scval.to_uint32(int(max_participants)),
            ],
        )

    def compensate_default(self, junta_id: int, defaulter_address: str) -> tuple[str, Any]:
        return self._invoke_admin(
            "compensate_default",
            [scval.to_uint64(int(junta_id)), scval.to_address(defaulter_address)],
        )

    def distribute_pot(self, junta_id: int, winner_address: str) -> tuple[str, Decimal]:
        tx_hash, raw_payout = self._invoke_admin(
            "distribute_pot",
            [scval.to_uint64(int(junta_id)), scval.to_address(winner_address)],
        )
        payout = from_stroops(int(raw_payout)) if raw_payout is not None else Decimal("0")
        return tx_hash, payout

    def return_collateral(
        self, junta_id: int, participant_address: str
    ) -> tuple[str, Decimal]:
        tx_hash, raw_amount = self._invoke_admin(
            "return_collateral",
            [scval.to_uint64(int(junta_id)), scval.to_address(participant_address)],
        )
        amount = from_stroops(int(raw_amount)) if raw_amount is not None else Decimal("0")
        return tx_hash, amount

    def withdraw_treasury(self, junta_id: int) -> tuple[str, Decimal]:
        tx_hash, raw_amount = self._invoke_admin(
            "withdraw_treasury",
            [scval.to_uint64(int(junta_id))],
        )
        amount = from_stroops(int(raw_amount)) if raw_amount is not None else Decimal("0")
        return tx_hash, amount

    def build_tx_xdr(
        self,
        source_address: str,
        function_name: str,
        parameters: list,
        timeout_seconds: int = 120,
    ) -> str:
        source = self.server.load_account(source_address.strip().upper())
        tx = (
            TransactionBuilder(source, self.network_passphrase, base_fee=100)
            .append_invoke_contract_function_op(
                contract_id=self.contract_id,
                function_name=function_name,
                parameters=parameters,
            )
            .set_timeout(timeout_seconds)
            .build()
        )
        prepared = self.server.prepare_transaction(tx)
        return prepared.to_xdr()

    def build_join_junta_xdr(self, junta_id: int, participant_address: str) -> str:
        addr = participant_address.strip().upper()
        return self.build_tx_xdr(
            addr,
            "join_junta",
            [scval.to_uint64(int(junta_id)), scval.to_address(addr)],
        )

    def build_pay_round_xdr(self, junta_id: int, participant_address: str) -> str:
        addr = participant_address.strip().upper()
        return self.build_tx_xdr(
            addr,
            "pay_round",
            [scval.to_uint64(int(junta_id)), scval.to_address(addr)],
        )

    def submit_signed_xdr(self, signed_xdr: str, timeout_seconds: int = 30) -> tuple[str, Any]:
        send_resp = self.server.send_transaction(signed_xdr)
        if send_resp.status == SendTransactionStatus.ERROR:
            raise RuntimeError(
                f"Error enviando transacción firmada: {send_resp.error_result_xdr}"
            )

        tx_hash = send_resp.hash
        deadline = time.time() + timeout_seconds
        while time.time() < deadline:
            res = self.server.get_transaction(tx_hash)
            if res.status == GetTransactionStatus.SUCCESS:
                ret_val = None
                if res.result_meta_xdr:
                    meta = stellar_xdr.TransactionMeta.from_xdr(res.result_meta_xdr)
                    soroban_meta = None
                    if getattr(meta, "v4", None) and getattr(meta.v4, "soroban_meta", None):
                        soroban_meta = meta.v4.soroban_meta
                    elif getattr(meta, "v3", None) and getattr(meta.v3, "soroban_meta", None):
                        soroban_meta = meta.v3.soroban_meta
                    if soroban_meta and getattr(soroban_meta, "return_value", None) is not None:
                        ret_val = scval.to_native(soroban_meta.return_value)
                return tx_hash, ret_val
            if res.status == GetTransactionStatus.FAILED:
                raise RuntimeError(f"Transacción {tx_hash} falló on-chain.")
            time.sleep(1.5)
        raise TimeoutError(f"Tiempo agotado esperando confirmación de {tx_hash}.")

    def build_tx_xdr(
        self,
        source_address: str,
        function_name: str,
        parameters: list,
        timeout_seconds: int = 120,
    ) -> str:
        source = self.server.load_account(source_address.strip().upper())
        tx = (
            TransactionBuilder(source, self.network_passphrase, base_fee=100)
            .append_invoke_contract_function_op(
                contract_id=self.contract_id,
                function_name=function_name,
                parameters=parameters,
            )
            .set_timeout(timeout_seconds)
            .build()
        )
        prepared = self.server.prepare_transaction(tx)
        return prepared.to_xdr()

    def build_join_junta_xdr(self, junta_id: int, participant_address: str) -> str:
        addr = participant_address.strip().upper()
        return self.build_tx_xdr(
            addr,
            "join_junta",
            [scval.to_uint64(int(junta_id)), scval.to_address(addr)],
        )

    def build_pay_round_xdr(self, junta_id: int, participant_address: str) -> str:
        addr = participant_address.strip().upper()
        return self.build_tx_xdr(
            addr,
            "pay_round",
            [scval.to_uint64(int(junta_id)), scval.to_address(addr)],
        )

    def submit_signed_xdr(self, signed_xdr: str, timeout_seconds: int = 30) -> tuple[str, Any]:
        send_resp = self.server.send_transaction(signed_xdr)
        if send_resp.status == SendTransactionStatus.ERROR:
            raise RuntimeError(
                f"Error enviando transacción firmada: {send_resp.error_result_xdr}"
            )

        tx_hash = send_resp.hash
        deadline = time.time() + timeout_seconds
        while time.time() < deadline:
            res = self.server.get_transaction(tx_hash)
            if res.status == GetTransactionStatus.SUCCESS:
                ret_val = None
                if res.result_meta_xdr:
                    meta = stellar_xdr.TransactionMeta.from_xdr(res.result_meta_xdr)
                    soroban_meta = None
                    if getattr(meta, "v4", None) and getattr(meta.v4, "soroban_meta", None):
                        soroban_meta = meta.v4.soroban_meta
                    elif getattr(meta, "v3", None) and getattr(meta.v3, "soroban_meta", None):
                        soroban_meta = meta.v3.soroban_meta
                    if soroban_meta and getattr(soroban_meta, "return_value", None) is not None:
                        ret_val = scval.to_native(soroban_meta.return_value)
                return tx_hash, ret_val
            if res.status == GetTransactionStatus.FAILED:
                raise RuntimeError(f"Transacción {tx_hash} falló on-chain.")
            time.sleep(1.5)
        raise TimeoutError(f"Tiempo agotado esperando confirmación de {tx_hash}.")

