# JuntaChain (Stellar / Soroban)

Django web application integrated with Soroban smart contracts (Stellar Testnet) to manage rotating savings groups (**ROSCAs / juntas**) with mandatory collateral, automatic default protection, transparent fees, and real-time verification on Stellar Expert.

> **Note:** The user interface is in Spanish and tailored for Latin American rotating savings groups.

## Live Demo

[![Live Demo](https://img.shields.io/badge/Demo-Render-46E3B7?style=for-the-badge&logo=render&logoColor=white)](https://juntachain-orbit.onrender.com/)

- **URL:** [https://juntachain-orbit.onrender.com/](https://juntachain-orbit.onrender.com/)
- **Network:** Stellar Soroban Testnet
- **Note:** As this is hosted on Render's free tier, the initial load may take a few seconds while the server spins up.

## Wallet Requirements

Currently, JuntaChain is **only compatible with MetaMask using the Stellar Snap**.

- Other Stellar wallets (such as Freighter, Albedo, or xBull) are **not supported** in this version.
- Make sure you have the MetaMask browser extension installed and configured for **Stellar Testnet** with test USDC.

## Who Is It For?

Communities, families, and savings groups in Latin America and emerging markets that already operate traditional **juntas / tandas**, yet face the risk of participant default. JuntaChain replaces blind trust with programmable on-chain collateral.

## Smart Contract & On-Chain Evidence (Testnet)

- **Contract ID:** `CAUPOFJVPBB6CJ2HVWSQVUETE3LUQWQAAY7JZLR7HQIECW3VW2WSV54O`
- **Contract Explorer:** [https://stellar.expert/explorer/testnet/contract/CAUPOFJVPBB6CJ2HVWSQVUETE3LUQWQAAY7JZLR7HQIECW3VW2WSV54O](https://stellar.expert/explorer/testnet/contract/CAUPOFJVPBB6CJ2HVWSQVUETE3LUQWQAAY7JZLR7HQIECW3VW2WSV54O)
- **Token:** USDC (Testnet)
- **Protocol Fee:** 1% on each `pay_round` and `compensate_default` operation (accumulated in `protocol_fees`).

## Verifiable Transactions (Demo Junta `PLGMYY`)

Full cycle of 3 participants (`3.00 USDC` base contribution, `9.09 USDC` collateral), including an actual default by P3 in Round 3:

- **P1 — Final Settlement** (`9.101 USDC`, includes `+0.011 USDC` bonus):
  - [https://stellar.expert/explorer/testnet/tx/c7f024f463b4a3a0ed1f21638883226f5e07a19f9062ff7ac4c6080c54a270a2](https://stellar.expert/explorer/testnet/tx/c7f024f463b4a3a0ed1f21638883226f5e07a19f9062ff7ac4c6080c54a270a2)
- **P2 — Final Settlement** (`9.101 USDC`, includes `+0.011 USDC` bonus):
  - [https://stellar.expert/explorer/testnet/tx/d954ba27b533eb8a0e8c429f7b19df50afc10aa29897808d31f21135e4c62d04](https://stellar.expert/explorer/testnet/tx/d954ba27b533eb8a0e8c429f7b19df50afc10aa29897808d31f21135e4c62d04)
- **P3 — Final Settlement** (`6.060 USDC`, `-3.03 USDC` default deduction, no bonus):
  - [https://stellar.expert/explorer/testnet/tx/60e3c56d620e5fcd643553a692eb41fb5d66131bc79ec7f7722cc5f56095a609](https://stellar.expert/explorer/testnet/tx/60e3c56d620e5fcd643553a692eb41fb5d66131bc79ec7f7722cc5f56095a609)

## What Is Implemented

- **Soroban Smart Contract (`contracts/soroban/`):** `create_junta`, `join_junta`, `pay_round`, `compensate_default`, `distribute_pot`, `return_collateral`, and `withdraw_treasury`.
- **Rust Unit Tests:** Verified snapshots covering the full lifecycle with default protection and safeguards against double collateral claims.
- **Django Backend & UI:** On-chain state synchronization, operations dashboard, final settlement table (defaults, bonuses, total returned), and direct links to Stellar Expert.
- **Current Scope:** Deployed and tested on **Stellar Testnet**.

## How to Run Locally

1. Clone the repository and navigate into the directory:
   ```bash
   git clone https://github.com/YisusCode1/JuntaChain_Orbit.git
   cd JuntaChain_Orbit
   ```

2. Create and activate a virtual environment:
   ```bash
   python3 -m venv env
   source env/bin/activate
   ```

3. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```

4. Configure your environment variables (`.env`) and start the server:
   ```bash
   python manage.py migrate
   python manage.py runserver
   ```