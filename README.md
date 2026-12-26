# JuntaChain (Stellar / Soroban)

A **Django** web application integrated with **Soroban smart contracts (Stellar Testnet)** to manage rotating savings groups (ROSCAs / *juntas*) with mandatory collateral, automated default protection, transparent fees, and real-time verification on Stellar Expert.

*Note: The UI is in Spanish, tailored for Latin American rotating savings groups.*

## Who Is It For?
Communities, families, and savings groups in Latin America and emerging markets that already run traditional *juntas* / *tandas* but face the risk of participant default. JuntaChain replaces blind trust with programmable on-chain collateral.

## Smart Contract & On-Chain Evidence (Testnet)
- **Contract ID:** `CAUPOFJVPBB6CJ2HVWSQVUETE3LUQWQAAY7JZLR7HQIECW3VW2WSV54O`
- **Contract Explorer:** https://stellar.expert/explorer/testnet/contract/CAUPOFJVPBB6CJ2HVWSQVUETE3LUQWQAAY7JZLR7HQIECW3VW2WSV54O
- **Token:** USDC (Testnet)
- **Protocol Fee:** 1% on every `pay_round` and `compensate_default` operation (accumulated in `protocol_fees`).

### Verifiable Transactions (Demo Junta `PLGMYY`)
Complete 3-participant cycle (`3.00 USDC` base contribution, `9.09 USDC` collateral), including a real default by **P3** in Round 3:
- **P1 — Final Settlement (`9.101 USDC`, includes `+0.011 USDC` bonus):**  
  https://stellar.expert/explorer/testnet/tx/c7f024f463b4a3a0ed1f21638883226f5e07a19f9062ff7ac4c6080c54a270a2
- **P2 — Final Settlement (`9.101 USDC`, includes `+0.011 USDC` bonus):**  
  https://stellar.expert/explorer/testnet/tx/d954ba27b533eb8a0e8c429f7b19df50afc10aa29897808d31f21135e4c62d04
- **P3 — Final Settlement (`6.060 USDC`, `-3.03` default deduction, no bonus):**  
  https://stellar.expert/explorer/testnet/tx/60e3c56d620e5fcd643553a692eb41fb5d66131bc79ec7f7722cc5f56095a609

## What Is Implemented
- **Soroban Smart Contract (`contracts/soroban/`):** `create_junta`, `join_junta`, `pay_round`, `compensate_default`, `distribute_pot`, `return_collateral`, and `withdraw_treasury`.
- **Rust Unit Tests:** verified snapshots covering the full lifecycle with a default and protection against double collateral claims.
- **Django Backend + UI:** on-chain state synchronization, operations panel, final settlement table (defaults, bonuses, total returned), and direct links to Stellar Expert.
- **Current Scope:** deployed and tested on **Stellar Testnet**.

## How to Run

1. **Clone the repository and create a virtual environment:**
   ```bash
   git clone [https://github.com/YisusCode1/JuntaChain_Orbit.git](https://github.com/YisusCode1/JuntaChain_Orbit.git)
   cd JuntaChain_Orbit
   python3 -m venv env
   source env/bin/activate
   pip install -r requirements.txt