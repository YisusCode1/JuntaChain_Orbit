#![no_std]
pub mod errors;
pub mod math;
pub mod types;

use soroban_sdk::{contract, contractimpl, Env};

#[contract]
pub struct JuntaChainPool;

#[contractimpl]
impl JuntaChainPool {
    pub fn version(_env: Env) -> u32 { 1 }
}

#[cfg(test)]
mod test {
    use super::*;
    #[test]
    fn test_version() {
        let env = Env::default();
        let id = env.register(JuntaChainPool, ());
        assert_eq!(JuntaChainPoolClient::new(&env, &id).version(), 1);
    }
}
