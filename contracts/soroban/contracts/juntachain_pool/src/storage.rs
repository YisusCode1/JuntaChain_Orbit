use soroban_sdk::{Address, Env, Vec};

use crate::errors::Error;
use crate::types::{DataKey, Junta, ParticipantState};

const DAY_IN_LEDGERS: u32 = 17_280; // ~5s por ledger
const INSTANCE_BUMP_AMOUNT: u32 = 30 * DAY_IN_LEDGERS;
const INSTANCE_LIFETIME_THRESHOLD: u32 = 7 * DAY_IN_LEDGERS;
const PERSISTENT_BUMP_AMOUNT: u32 = 60 * DAY_IN_LEDGERS;
const PERSISTENT_LIFETIME_THRESHOLD: u32 = 15 * DAY_IN_LEDGERS;

pub fn bump_instance(env: &Env) {
    env.storage()
        .instance()
        .extend_ttl(INSTANCE_LIFETIME_THRESHOLD, INSTANCE_BUMP_AMOUNT);
}

fn bump_persistent(env: &Env, key: &DataKey) {
    env.storage().persistent().extend_ttl(
        key,
        PERSISTENT_LIFETIME_THRESHOLD,
        PERSISTENT_BUMP_AMOUNT,
    );
}

pub fn has_admin(env: &Env) -> bool {
    env.storage().instance().has(&DataKey::Admin)
}

pub fn set_admin(env: &Env, admin: &Address) {
    env.storage().instance().set(&DataKey::Admin, admin);
    bump_instance(env);
}

pub fn get_admin(env: &Env) -> Result<Address, Error> {
    let admin = env
        .storage()
        .instance()
        .get(&DataKey::Admin)
        .ok_or(Error::NotInitialized)?;
    bump_instance(env);
    Ok(admin)
}

pub fn set_treasury(env: &Env, treasury: &Address) {
    env.storage().instance().set(&DataKey::Treasury, treasury);
    bump_instance(env);
}

pub fn get_treasury(env: &Env) -> Result<Address, Error> {
    let treasury = env
        .storage()
        .instance()
        .get(&DataKey::Treasury)
        .ok_or(Error::NotInitialized)?;
    bump_instance(env);
    Ok(treasury)
}

pub fn next_junta_id(env: &Env) -> Result<u64, Error> {
    let current: u64 = env
        .storage()
        .instance()
        .get(&DataKey::NextJuntaId)
        .unwrap_or(1);
    let next = current.checked_add(1).ok_or(Error::MathOverflow)?;
    env.storage().instance().set(&DataKey::NextJuntaId, &next);
    bump_instance(env);
    Ok(current)
}

pub fn save_junta(env: &Env, junta: &Junta) {
    let key = DataKey::Junta(junta.id);
    env.storage().persistent().set(&key, junta);
    bump_persistent(env, &key);
}

pub fn get_junta(env: &Env, junta_id: u64) -> Result<Junta, Error> {
    let key = DataKey::Junta(junta_id);
    let junta = env
        .storage()
        .persistent()
        .get(&key)
        .ok_or(Error::JuntaNotFound)?;
    bump_persistent(env, &key);
    Ok(junta)
}

pub fn save_participants(env: &Env, junta_id: u64, participants: &Vec<Address>) {
    let key = DataKey::Participants(junta_id);
    env.storage().persistent().set(&key, participants);
    bump_persistent(env, &key);
}

pub fn get_participants(env: &Env, junta_id: u64) -> Vec<Address> {
    let key = DataKey::Participants(junta_id);
    match env.storage().persistent().get(&key) {
        Some(list) => {
            bump_persistent(env, &key);
            list
        }
        None => Vec::new(env),
    }
}

pub fn has_participant(env: &Env, junta_id: u64, participant: &Address) -> bool {
    let key = DataKey::Participant(junta_id, participant.clone());
    env.storage().persistent().has(&key)
}

pub fn save_participant(
    env: &Env,
    junta_id: u64,
    participant: &Address,
    state: &ParticipantState,
) {
    let key = DataKey::Participant(junta_id, participant.clone());
    env.storage().persistent().set(&key, state);
    bump_persistent(env, &key);
}

pub fn get_participant(
    env: &Env,
    junta_id: u64,
    participant: &Address,
) -> Result<ParticipantState, Error> {
    let key = DataKey::Participant(junta_id, participant.clone());
    let state = env
        .storage()
        .persistent()
        .get(&key)
        .ok_or(Error::NotParticipant)?;
    bump_persistent(env, &key);
    Ok(state)
}

pub fn set_round_paid(env: &Env, junta_id: u64, round: u32, participant: &Address) {
    let key = DataKey::RoundPaid(junta_id, round, participant.clone());
    env.storage().persistent().set(&key, &true);
    bump_persistent(env, &key);
}

pub fn is_round_paid(env: &Env, junta_id: u64, round: u32, participant: &Address) -> bool {
    let key = DataKey::RoundPaid(junta_id, round, participant.clone());
    env.storage().persistent().get(&key).unwrap_or(false)
}