use soroban_sdk::{contracttype, Address};

#[contracttype]
#[derive(Copy, Clone, Debug, Eq, PartialEq)]
pub enum JuntaStatus {
    Open = 0,
    Active = 1,
    Completed = 2,
    Cancelled = 3,
}

#[contracttype]
#[derive(Clone, Debug, Eq, PartialEq)]
pub struct Junta {
    pub id: u64,
    pub organizer: Address,
    pub token: Address,
    pub contribution_amount: i128,
    pub collateral_amount: i128,
    pub max_participants: u32,
    pub current_participants: u32,
    pub current_round: u32,
    pub status: JuntaStatus,
    pub spread_pool: i128,
    pub protocol_fees: i128,
}

#[contracttype]
#[derive(Clone, Debug, Eq, PartialEq)]
pub struct ParticipantState {
    pub collateral_balance: i128,
    pub rounds_paid: u32,
    pub default_count: u32,
    pub has_won: bool,
    pub collateral_returned: bool,
}

#[contracttype]
#[derive(Clone, Debug, Eq, PartialEq)]
pub enum DataKey {
    Admin,
    Treasury,
    YieldRouter,
    NextJuntaId,
    Junta(u64),
    Participants(u64),
    Participant(u64, Address),
    RoundPaid(u64, u32, Address),
}