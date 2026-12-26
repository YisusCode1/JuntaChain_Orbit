cat <<'EOF' > README.md
# JuntaChain (Stellar / Soroban)

Plataforma web en **Django** integrada con contratos inteligentes en **Soroban (Stellar Testnet)** para gestionar juntas de ahorro rotativo (ROSCA) con colateral obligatorio, control de mora, comisiones transparentes y verificación en tiempo real en Stellar Expert.

## ¿Para quién es?
Para comunidades, familias y grupos de ahorro en Latinoamérica y economías emergentes que ya organizan juntas/tandas tradicionales pero enfrentan el riesgo de impago. JuntaChain reemplaza la confianza ciega por garantías programables on-chain.

## Contrato y evidencia on-chain (Testnet)
- **Contract ID:** `CAUPOFJVPBB6CJ2HVWSQVUETE3LUQWQAAY7JZLR7HQIECW3VW2WSV54O`
- **Explorador del contrato:** https://stellar.expert/explorer/testnet/contract/CAUPOFJVPBB6CJ2HVWSQVUETE3LUQWQAAY7JZLR7HQIECW3VW2WSV54O
- **Token:** USDC (Testnet)
- **Comisión del protocolo:** 1% en cada operación `pay_round` y `compensate_default` (acumulado en `protocol_fees`).

### Transacciones verificables (Junta demo `PLGMYY`)
Ciclo completo de 3 participantes (aporte base `3.00 USDC`, colateral `9.09 USDC`), incluyendo mora real de **P3** en la Ronda 3:
- **P1 — Liquidación (`9.101 USDC`, incluye `+0.011 USDC` bono):**
  https://stellar.expert/explorer/testnet/tx/c7f024f463b4a3a0ed1f21638883226f5e07a19f9062ff7ac4c6080c54a270a2
- **P2 — Liquidación (`9.101 USDC`, incluye `+0.011 USDC` bono):**
  https://stellar.expert/explorer/testnet/tx/d954ba27b533eb8a0e8c429f7b19df50afc10aa29897808d31f21135e4c62d04
- **P3 — Liquidación (`6.060 USDC`, descuento `-3.03` por mora, sin bono):**
  https://stellar.expert/explorer/testnet/tx/60e3c56d620e5fcd643553a692eb41fb5d66131bc79ec7f7722cc5f56095a609

## Qué está implementado
- **Smart Contract Soroban (`contracts/soroban/`):** `create_junta`, `join_junta`, `pay_round`, `compensate_default`, `distribute_pot`, `return_collateral` y `withdraw_treasury`.
- **Tests unitarios en Rust:** snapshots verificados para ciclo completo con mora y protección contra doble reclamo de colateral.
- **Backend Django + UI:** sincronización de estados on-chain, panel de operaciones, tabla final de liquidación (moras, bonos, total devuelto) y enlaces directos a Stellar Expert.
- **Alcance actual:** desplegado y probado en **Stellar Testnet**.

## Cómo ejecutar

1. **Clonar el repositorio y crear el entorno virtual:**
   ```bash
   git clone [https://github.com/YisusCode1/JuntaChain_Orbit.git]
   cd JuntaChain_Stellar
   python3 -m venv env
   source env/bin/activate
   pip install -r requirements.txt