use soroban_sdk::contracterror;

#[contracterror]
#[derive(Copy, Clone, Debug, Eq, PartialEq, PartialOrd, Ord)]
#[repr(u32)]
pub enum Error {
    AlreadyInitialized = 1,
    NotInitialized = 2,
    Unauthorized = 3,
    InvalidParticipantsCount = 4,
    InvalidAmount = 5,
    InvalidRound = 6,
    MathOverflow = 7,
    JuntaNotFound = 8,
    InvalidStatus = 9,
    JuntaFull = 10,
    AlreadyJoined = 11,
    NotParticipant = 12,
    AlreadyPaidRound = 13,
    RoundNotComplete = 14,
    InsufficientCollateral = 15,
    CollateralAlreadyReturned = 16,
    AlreadyWon = 17,
}
