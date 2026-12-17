use crate::errors::Error;

pub const MIN_PARTICIPANTS: u32 = 3;
pub const MAX_PARTICIPANTS: u32 = 10;

pub const BPS_DENOMINATOR: i128 = 10_000;
pub const COLLATERAL_MULTIPLIER_BPS: i128 = 10_100; // 101% (100% + 1% fee)
pub const INITIAL_SPREAD_BPS: i128 = 540;           // 5.4% en ronda 1
pub const SPREAD_STEP_BPS: i128 = 60;               // -0.6% por ronda
pub const BONUS_NUMERATOR: i128 = 125;              // 0.125% = 125 / 100_000
pub const BONUS_DENOMINATOR: i128 = 100_000;

pub fn validate_junta_params(contribution_amount: i128, n: u32) -> Result<(), Error> {
    if !(MIN_PARTICIPANTS..=MAX_PARTICIPANTS).contains(&n) {
        return Err(Error::InvalidParticipantsCount);
    }
    if contribution_amount <= 0 {
        return Err(Error::InvalidAmount);
    }
    Ok(())
}

/// Pozo bruto por ronda = aporte * n
pub fn calc_gross_pot(contribution_amount: i128, n: u32) -> Result<i128, Error> {
    validate_junta_params(contribution_amount, n)?;
    contribution_amount
        .checked_mul(n as i128)
        .ok_or(Error::MathOverflow)
}

/// Colateral inicial por participante = (aporte * n * 10_100) / 10_000
pub fn calc_initial_collateral(contribution_amount: i128, n: u32) -> Result<i128, Error> {
    let gross_pot = calc_gross_pot(contribution_amount, n)?;
    gross_pot
        .checked_mul(COLLATERAL_MULTIPLIER_BPS)
        .ok_or(Error::MathOverflow)?
        .checked_div(BPS_DENOMINATOR)
        .ok_or(Error::MathOverflow)
}

/// Tasa de descuento al ganador en puntos básicos (bps) para la ronda `round` (1-indexed)
/// Ronda 1 = 540 bps (5.4%), baja 60 bps por ronda hasta mínimo 0 bps (Ronda 10).
pub fn calc_winner_spread_bps(round: u32) -> Result<i128, Error> {
    if round == 0 {
        return Err(Error::InvalidRound);
    }
    let reduction = ((round - 1) as i128)
        .checked_mul(SPREAD_STEP_BPS)
        .ok_or(Error::MathOverflow)?;
    if reduction >= INITIAL_SPREAD_BPS {
        Ok(0)
    } else {
        Ok(INITIAL_SPREAD_BPS - reduction)
    }
}

/// Devuelve (payout_ganador, spread_retenido) garantizando payout + spread == pozo_bruto.
pub fn calc_winner_payout_and_spread(
    contribution_amount: i128,
    n: u32,
    round: u32,
) -> Result<(i128, i128), Error> {
    if round == 0 || round > n {
        return Err(Error::InvalidRound);
    }
    let gross_pot = calc_gross_pot(contribution_amount, n)?;
    let spread_bps = calc_winner_spread_bps(round)?;
    let payout_bps = BPS_DENOMINATOR - spread_bps;

    let payout = gross_pot
        .checked_mul(payout_bps)
        .ok_or(Error::MathOverflow)?
        .checked_div(BPS_DENOMINATOR)
        .ok_or(Error::MathOverflow)?;

    let spread = gross_pot
        .checked_sub(payout)
        .ok_or(Error::MathOverflow)?;

    Ok((payout, spread))
}

/// Compensación por morosidad en una ronda:
/// Devuelve (total_descontado_colateral, fee_protocolo)
/// donde total = (aporte * 10_100) / 10_000 y fee = total - aporte.
pub fn calc_default_compensation(contribution_amount: i128) -> Result<(i128, i128), Error> {
    if contribution_amount <= 0 {
        return Err(Error::InvalidAmount);
    }
    let total = contribution_amount
        .checked_mul(COLLATERAL_MULTIPLIER_BPS)
        .ok_or(Error::MathOverflow)?
        .checked_div(BPS_DENOMINATOR)
        .ok_or(Error::MathOverflow)?;
    let fee = total
        .checked_sub(contribution_amount)
        .ok_or(Error::MathOverflow)?;
    Ok((total, fee))
}

/// Bono por cumplimiento perfecto (0 morosidad) = (aporte * n * 125) / 100_000
pub fn calc_compliance_bonus(contribution_amount: i128, n: u32) -> Result<i128, Error> {
    let gross_pot = calc_gross_pot(contribution_amount, n)?;
    gross_pot
        .checked_mul(BONUS_NUMERATOR)
        .ok_or(Error::MathOverflow)?
        .checked_div(BONUS_DENOMINATOR)
        .ok_or(Error::MathOverflow)
}

#[cfg(test)]
mod tests {
    use super::*;

    const USDC: i128 = 10_000_000; // 7 decimales en Stellar

    #[test]
    fn test_example_n3_50_usdc() {
        let aporte = 50 * USDC;
        let n = 3;

        // Colateral: 151.50 USDC
        assert_eq!(calc_initial_collateral(aporte, n).unwrap(), 151_5000000);

        // Pozo bruto: 150.00 USDC
        assert_eq!(calc_gross_pot(aporte, n).unwrap(), 150 * USDC);

        // Rondas 1..=3
        let (p1, s1) = calc_winner_payout_and_spread(aporte, n, 1).unwrap();
        let (p2, s2) = calc_winner_payout_and_spread(aporte, n, 2).unwrap();
        let (p3, s3) = calc_winner_payout_and_spread(aporte, n, 3).unwrap();

        assert_eq!(p1, 141_9000000);
        assert_eq!(s1, 8_1000000);
        assert_eq!(p2, 142_8000000);
        assert_eq!(s2, 7_2000000);
        assert_eq!(p3, 143_7000000);
        assert_eq!(s3, 6_3000000);

        // Spread acumulado = 21.60 USDC
        let total_spread = s1 + s2 + s3;
        assert_eq!(total_spread, 21_6000000);

        // Compensación moroso = 50.50 USDC (50 pozo + 0.50 fee)
        let (comp_total, comp_fee) = calc_default_compensation(aporte).unwrap();
        assert_eq!(comp_total, 50_5000000);
        assert_eq!(comp_fee, 5000000);
        assert_eq!(comp_total * (n as i128), 151_5000000);

        // Bono cumplidor = 0.1875 USDC; total 3 bonos = 0.5625 USDC
        let bonus = calc_compliance_bonus(aporte, n).unwrap();
        assert_eq!(bonus, 1875000);
        assert!(total_spread > bonus * (n as i128));
    }

    #[test]
    fn test_solvency_all_valid_sizes() {
        let aporte = 50 * USDC;
        for n in MIN_PARTICIPANTS..=MAX_PARTICIPANTS {
            let mut total_spread: i128 = 0;
            for r in 1..=n {
                let (payout, spread) = calc_winner_payout_and_spread(aporte, n, r).unwrap();
                assert_eq!(payout + spread, aporte * (n as i128));
                total_spread += spread;
            }
            let total_bonuses = calc_compliance_bonus(aporte, n).unwrap() * (n as i128);
            assert!(
                total_spread > total_bonuses,
                "Insolvencia detectada para n={}",
                n
            );
        }
        // En n = 10, ronda 10 debe tener 0% descuento
        assert_eq!(calc_winner_spread_bps(10).unwrap(), 0);
    }

    #[test]
    fn test_invalid_inputs() {
        let aporte = 50 * USDC;
        assert_eq!(calc_gross_pot(aporte, 2), Err(Error::InvalidParticipantsCount));
        assert_eq!(calc_gross_pot(aporte, 11), Err(Error::InvalidParticipantsCount));
        assert_eq!(calc_gross_pot(0, 3), Err(Error::InvalidAmount));
        assert_eq!(calc_gross_pot(-10, 3), Err(Error::InvalidAmount));
        assert_eq!(calc_winner_payout_and_spread(aporte, 3, 0), Err(Error::InvalidRound));
        assert_eq!(calc_winner_payout_and_spread(aporte, 3, 4), Err(Error::InvalidRound));
    }
}