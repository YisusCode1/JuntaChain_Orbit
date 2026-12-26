#![no_std]

pub mod errors;
pub mod math;
pub mod storage;
pub mod types;

use soroban_sdk::{contract, contractimpl, token, Address, Env, Vec};

use crate::errors::Error;
use crate::types::{Junta, JuntaStatus, ParticipantState};

fn settle_collateral(env: &Env, junta_id: u64, participant: &Address) -> Result<i128, Error> {
    let mut junta = storage::get_junta(env, junta_id)?;
    if junta.status != JuntaStatus::Completed {
        return Err(Error::InvalidStatus);
    }

    let mut state = storage::get_participant(env, junta_id, participant)?;
    if state.collateral_returned {
        return Err(Error::CollateralAlreadyReturned);
    }

    let mut total_return = state.collateral_balance;
    if state.default_count == 0 && state.rounds_paid == junta.max_participants {
        let bonus = math::calc_compliance_bonus(
            junta.contribution_amount,
            junta.max_participants,
        )?;
        junta.spread_pool = junta
            .spread_pool
            .checked_sub(bonus)
            .ok_or(Error::MathOverflow)?;
        total_return = total_return
            .checked_add(bonus)
            .ok_or(Error::MathOverflow)?;
    }

    state.collateral_balance = 0;
    state.collateral_returned = true;

    if total_return > 0 {
        let token_client = token::Client::new(env, &junta.token);
        token_client.transfer(&env.current_contract_address(), participant, &total_return);
    }

    storage::save_participant(env, junta_id, participant, &state);
    storage::save_junta(env, &junta);
    Ok(total_return)
}

#[contract]
pub struct JuntaChainPool;

#[contractimpl]
impl JuntaChainPool {
    pub fn version(_env: Env) -> u32 {
        2
    }

    pub fn initialize(env: Env, admin: Address, treasury: Address) -> Result<(), Error> {
        if storage::has_admin(&env) {
            return Err(Error::AlreadyInitialized);
        }
        admin.require_auth();
        storage::set_admin(&env, &admin);
        storage::set_treasury(&env, &treasury);
        Ok(())
    }

    pub fn create_junta(
        env: Env,
        organizer: Address,
        token: Address,
        contribution_amount: i128,
        max_participants: u32,
    ) -> Result<u64, Error> {
        if !storage::has_admin(&env) {
            return Err(Error::NotInitialized);
        }
        organizer.require_auth();

        let collateral_amount =
            math::calc_initial_collateral(contribution_amount, max_participants)?;
        let id = storage::next_junta_id(&env)?;

        let junta = Junta {
            id,
            organizer,
            token,
            contribution_amount,
            collateral_amount,
            max_participants,
            current_participants: 0,
            current_round: 0,
            status: JuntaStatus::Open,
            spread_pool: 0,
            protocol_fees: 0,
        };

        storage::save_junta(&env, &junta);
        storage::save_participants(&env, id, &Vec::new(&env));
        Ok(id)
    }

    pub fn join_junta(env: Env, junta_id: u64, participant: Address) -> Result<(), Error> {
        participant.require_auth();

        let mut junta = storage::get_junta(&env, junta_id)?;
        if junta.status != JuntaStatus::Open {
            return Err(Error::InvalidStatus);
        }
        if storage::has_participant(&env, junta_id, &participant) {
            return Err(Error::AlreadyJoined);
        }
        if junta.current_participants >= junta.max_participants {
            return Err(Error::JuntaFull);
        }

        let token_client = token::Client::new(&env, &junta.token);
        token_client.transfer(
            &participant,
            &env.current_contract_address(),
            &junta.collateral_amount,
        );

        let state = ParticipantState {
            collateral_balance: junta.collateral_amount,
            rounds_paid: 0,
            default_count: 0,
            has_won: false,
            collateral_returned: false,
        };
        storage::save_participant(&env, junta_id, &participant, &state);

        let mut participants = storage::get_participants(&env, junta_id);
        participants.push_back(participant);
        storage::save_participants(&env, junta_id, &participants);

        junta.current_participants += 1;
        if junta.current_participants == junta.max_participants {
            junta.status = JuntaStatus::Active;
            junta.current_round = 1;
        }
        storage::save_junta(&env, &junta);

        Ok(())
    }

    pub fn pay_round(env: Env, junta_id: u64, participant: Address) -> Result<(), Error> {
        participant.require_auth();

        let mut junta = storage::get_junta(&env, junta_id)?;
        if junta.status != JuntaStatus::Active {
            return Err(Error::InvalidStatus);
        }

        let mut state = storage::get_participant(&env, junta_id, &participant)?;
        if storage::is_round_paid(&env, junta_id, junta.current_round, &participant) {
            return Err(Error::AlreadyPaidRound);
        }

        let (total_to_pay, fee) = math::calc_default_compensation(junta.contribution_amount)?;

        let token_client = token::Client::new(&env, &junta.token);
        token_client.transfer(
            &participant,
            &env.current_contract_address(),
            &total_to_pay,
        );

        junta.protocol_fees = junta
            .protocol_fees
            .checked_add(fee)
            .ok_or(Error::MathOverflow)?;
        storage::save_junta(&env, &junta);

        state.rounds_paid += 1;
        storage::save_participant(&env, junta_id, &participant, &state);
        storage::set_round_paid(&env, junta_id, junta.current_round, &participant);
        Ok(())
    }

    pub fn compensate_default(env: Env, junta_id: u64, defaulter: Address) -> Result<(), Error> {
        let admin = storage::get_admin(&env)?;
        admin.require_auth();

        let mut junta = storage::get_junta(&env, junta_id)?;
        if junta.status != JuntaStatus::Active {
            return Err(Error::InvalidStatus);
        }

        let mut state = storage::get_participant(&env, junta_id, &defaulter)?;
        if storage::is_round_paid(&env, junta_id, junta.current_round, &defaulter) {
            return Err(Error::AlreadyPaidRound);
        }

        let (total_deduct, fee) = math::calc_default_compensation(junta.contribution_amount)?;
        if state.collateral_balance < total_deduct {
            return Err(Error::InsufficientCollateral);
        }

        state.collateral_balance = state
            .collateral_balance
            .checked_sub(total_deduct)
            .ok_or(Error::MathOverflow)?;
        state.default_count += 1;

        junta.protocol_fees = junta
            .protocol_fees
            .checked_add(fee)
            .ok_or(Error::MathOverflow)?;

        storage::save_participant(&env, junta_id, &defaulter, &state);
        storage::set_round_paid(&env, junta_id, junta.current_round, &defaulter);
        storage::save_junta(&env, &junta);
        Ok(())
    }

    pub fn distribute_pot(env: Env, junta_id: u64, winner: Address) -> Result<i128, Error> {
        let admin = storage::get_admin(&env)?;
        admin.require_auth();

        let mut junta = storage::get_junta(&env, junta_id)?;
        if junta.status != JuntaStatus::Active {
            return Err(Error::InvalidStatus);
        }

        let participants = storage::get_participants(&env, junta_id);
        for p in participants.iter() {
            if !storage::is_round_paid(&env, junta_id, junta.current_round, &p) {
                return Err(Error::RoundNotComplete);
            }
        }

        let mut winner_state = storage::get_participant(&env, junta_id, &winner)?;
        if winner_state.has_won {
            return Err(Error::AlreadyWon);
        }

        let (payout, spread) = math::calc_winner_payout_and_spread(
            junta.contribution_amount,
            junta.max_participants,
            junta.current_round,
        )?;

        let token_client = token::Client::new(&env, &junta.token);
        token_client.transfer(&env.current_contract_address(), &winner, &payout);

        winner_state.has_won = true;
        storage::save_participant(&env, junta_id, &winner, &winner_state);

        junta.spread_pool = junta
            .spread_pool
            .checked_add(spread)
            .ok_or(Error::MathOverflow)?;

        if junta.current_round >= junta.max_participants {
            junta.status = JuntaStatus::Completed;
        } else {
            junta.current_round += 1;
        }
        storage::save_junta(&env, &junta);

        Ok(payout)
    }

    pub fn claim_collateral(env: Env, junta_id: u64, participant: Address) -> Result<i128, Error> {
        participant.require_auth();
        settle_collateral(&env, junta_id, &participant)
    }

    pub fn return_collateral(env: Env, junta_id: u64, participant: Address) -> Result<i128, Error> {
        let admin = storage::get_admin(&env)?;
        admin.require_auth();
        settle_collateral(&env, junta_id, &participant)
    }

    pub fn withdraw_treasury(env: Env, junta_id: u64) -> Result<i128, Error> {
        let admin = storage::get_admin(&env)?;
        admin.require_auth();

        let mut junta = storage::get_junta(&env, junta_id)?;
        if junta.status != JuntaStatus::Completed {
            return Err(Error::InvalidStatus);
        }

        let participants = storage::get_participants(&env, junta_id);
        for p in participants.iter() {
            let st = storage::get_participant(&env, junta_id, &p)?;
            if !st.collateral_returned {
                return Err(Error::InvalidStatus);
            }
        }

        let amount = junta
            .spread_pool
            .checked_add(junta.protocol_fees)
            .ok_or(Error::MathOverflow)?;

        junta.spread_pool = 0;
        junta.protocol_fees = 0;
        storage::save_junta(&env, &junta);

        if amount > 0 {
            let treasury = storage::get_treasury(&env)?;
            let token_client = token::Client::new(&env, &junta.token);
            token_client.transfer(&env.current_contract_address(), &treasury, &amount);
        }

        Ok(amount)
    }

    pub fn get_junta(env: Env, junta_id: u64) -> Result<Junta, Error> {
        storage::get_junta(&env, junta_id)
    }

    pub fn get_participant(
        env: Env,
        junta_id: u64,
        participant: Address,
    ) -> Result<ParticipantState, Error> {
        storage::get_participant(&env, junta_id, &participant)
    }

    pub fn get_participants(env: Env, junta_id: u64) -> Vec<Address> {
        storage::get_participants(&env, junta_id)
    }
}

#[cfg(test)]
mod test {
    use super::*;
    use soroban_sdk::testutils::Address as _;
    use soroban_sdk::{token, Env};

    const USDC: i128 = 10_000_000;

    fn setup_env() -> (
        Env,
        JuntaChainPoolClient<'static>,
        Address,
        Address,
        Address,
        token::StellarAssetClient<'static>,
        token::Client<'static>,
    ) {
        let env = Env::default();
        env.mock_all_auths();

        let admin = Address::generate(&env);
        let treasury = Address::generate(&env);
        let token_admin = Address::generate(&env);

        let sac = env.register_stellar_asset_contract_v2(token_admin);
        let token_id = sac.address();
        let token_admin_client = token::StellarAssetClient::new(&env, &token_id);
        let token_client = token::Client::new(&env, &token_id);

        let contract_id = env.register(JuntaChainPool, ());
        let client = JuntaChainPoolClient::new(&env, &contract_id);
        client.initialize(&admin, &treasury);

        (
            env,
            client,
            admin,
            treasury,
            token_id,
            token_admin_client,
            token_client,
        )
    }

    #[test]
    fn test_version() {
        let env = Env::default();
        let id = env.register(JuntaChainPool, ());
        assert_eq!(JuntaChainPoolClient::new(&env, &id).version(), 2);
    }

    #[test]
    fn test_create_and_join_junta_activates_on_full() {
        let (env, client, _admin, _treasury, token_id, token_admin, token_client) = setup_env();

        let organizer = Address::generate(&env);
        let p1 = Address::generate(&env);
        let p2 = Address::generate(&env);
        let p3 = Address::generate(&env);

        let aporte = 50 * USDC;
        let expected_collateral = 151_5000000;

        for p in [&p1, &p2, &p3] {
            token_admin.mint(p, &(200 * USDC));
        }

        let junta_id = client.create_junta(&organizer, &token_id, &aporte, &3);
        client.join_junta(&junta_id, &p1);
        client.join_junta(&junta_id, &p2);
        assert_eq!(client.get_junta(&junta_id).status, JuntaStatus::Open);

        client.join_junta(&junta_id, &p3);
        let active_junta = client.get_junta(&junta_id);
        assert_eq!(active_junta.status, JuntaStatus::Active);
        assert_eq!(active_junta.current_round, 1);
        assert_eq!(token_client.balance(&client.address), expected_collateral * 3);
    }

    #[test]
    fn test_cannot_join_twice_or_when_active() {
        let (env, client, _admin, _treasury, token_id, token_admin, _token_client) = setup_env();
        let organizer = Address::generate(&env);
        let p1 = Address::generate(&env);
        let p2 = Address::generate(&env);
        let p3 = Address::generate(&env);
        let p4 = Address::generate(&env);

        for p in [&p1, &p2, &p3, &p4] {
            token_admin.mint(p, &(200 * USDC));
        }

        let junta_id = client.create_junta(&organizer, &token_id, &(50 * USDC), &3);
        client.join_junta(&junta_id, &p1);
        assert_eq!(
            client.try_join_junta(&junta_id, &p1),
            Err(Ok(Error::AlreadyJoined))
        );

        client.join_junta(&junta_id, &p2);
        client.join_junta(&junta_id, &p3);
        assert_eq!(
            client.try_join_junta(&junta_id, &p4),
            Err(Ok(Error::InvalidStatus))
        );
    }

    #[test]
    fn test_full_lifecycle_with_default_and_zero_dust() {
        let (env, client, _admin, treasury, token_id, token_admin, token_client) = setup_env();
        let organizer = Address::generate(&env);
        let p1 = Address::generate(&env);
        let p2 = Address::generate(&env);
        let p3 = Address::generate(&env);

        let aporte = 50 * USDC;
        for p in [&p1, &p2, &p3] {
            token_admin.mint(p, &(400 * USDC));
        }

        let junta_id = client.create_junta(&organizer, &token_id, &aporte, &3);
        client.join_junta(&junta_id, &p1);
        client.join_junta(&junta_id, &p2);
        client.join_junta(&junta_id, &p3);

        // Ronda 1
        client.pay_round(&junta_id, &p1);
        client.pay_round(&junta_id, &p2);
        assert_eq!(
            client.try_distribute_pot(&junta_id, &p1),
            Err(Ok(Error::RoundNotComplete))
        );
        client.pay_round(&junta_id, &p3);
        assert_eq!(client.distribute_pot(&junta_id, &p1), 141_9000000);

        // Ronda 2 (p3 moroso)
        client.pay_round(&junta_id, &p1);
        client.pay_round(&junta_id, &p2);
        client.compensate_default(&junta_id, &p3);
        assert_eq!(
            client.try_distribute_pot(&junta_id, &p1),
            Err(Ok(Error::AlreadyWon))
        );
        assert_eq!(client.distribute_pot(&junta_id, &p2), 142_8000000);

        // Ronda 3
        client.pay_round(&junta_id, &p1);
        client.pay_round(&junta_id, &p2);
        client.pay_round(&junta_id, &p3);
        assert_eq!(client.distribute_pot(&junta_id, &p3), 143_7000000);
        assert_eq!(client.get_junta(&junta_id).status, JuntaStatus::Completed);

        assert_eq!(
            client.try_withdraw_treasury(&junta_id),
            Err(Ok(Error::InvalidStatus))
        );

        assert_eq!(client.claim_collateral(&junta_id, &p1), 151_6875000);
        assert_eq!(client.claim_collateral(&junta_id, &p2), 151_6875000);
        assert_eq!(client.claim_collateral(&junta_id, &p3), 101_0000000);

        assert_eq!(client.withdraw_treasury(&junta_id), 25_7250000);
        assert_eq!(token_client.balance(&treasury), 25_7250000);
        assert_eq!(token_client.balance(&client.address), 0);
    }

    #[test]
    fn test_admin_return_collateral_and_prevents_double_claim() {
        let (env, client, _admin, treasury, token_id, token_admin, token_client) = setup_env();
        let organizer = Address::generate(&env);
        let p1 = Address::generate(&env);
        let p2 = Address::generate(&env);
        let p3 = Address::generate(&env);

        for p in [&p1, &p2, &p3] {
            token_admin.mint(p, &(400 * USDC));
        }

        let junta_id = client.create_junta(&organizer, &token_id, &(50 * USDC), &3);
        client.join_junta(&junta_id, &p1);
        client.join_junta(&junta_id, &p2);
        client.join_junta(&junta_id, &p3);

        for winner in [&p1, &p2, &p3] {
            client.pay_round(&junta_id, &p1);
            client.pay_round(&junta_id, &p2);
            client.pay_round(&junta_id, &p3);
            client.distribute_pot(&junta_id, winner);
        }

        // Admin empuja los 3 colaterales (paridad con devolver_colateral.py)
        assert_eq!(client.return_collateral(&junta_id, &p1), 151_6875000);
        assert_eq!(client.return_collateral(&junta_id, &p2), 151_6875000);
        assert_eq!(client.return_collateral(&junta_id, &p3), 151_6875000);

        // Ni el participante ni el admin pueden volver a cobrar/devolver
        assert_eq!(
            client.try_claim_collateral(&junta_id, &p1),
            Err(Ok(Error::CollateralAlreadyReturned))
        );
        assert_eq!(
            client.try_return_collateral(&junta_id, &p1),
            Err(Ok(Error::CollateralAlreadyReturned))
        );

        // Treasury recibe el spread neto (21.60 - 3*0.1875 = 21.0375 USDC) y cierra en 0
        assert_eq!(client.withdraw_treasury(&junta_id), 25_5375000);
        assert_eq!(token_client.balance(&treasury), 25_5375000);
        assert_eq!(token_client.balance(&client.address), 0);
    }
}