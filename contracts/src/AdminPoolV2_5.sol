// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

/**
 * @dev Interfaz mínima necesaria para interactuar con jUSDC (ERC20)
 */
interface IERC20 {
    function transferFrom(address from, address to, uint256 amount) external returns (bool);
    function transfer(address to, uint256 amount) external returns (bool);
    function balanceOf(address account) external view returns (uint256);
}

contract AdminPoolV2_5 {
    address public owner;
    address public admin;
    address public immutable usdcToken; // Dirección del token jUSDC
    bool private locked;

    uint256 public totalColateralBloqueado;
    mapping(uint256 => uint256) public fondoAportes;
    mapping(uint256 => mapping(address => uint256)) public colateralOf;

    event PagoGanador(uint256 indexed juntaId, address indexed ganador, uint256 amount, uint8 mes);
    event ImpagoCompensado(uint256 indexed juntaId, address indexed moroso, uint256 amount);
    event ColateralDevuelto(uint256 indexed juntaId, address indexed participante, uint256 amount);
    event ExcedenteRetirado(address indexed to, uint256 amount);

    modifier onlyOwner() { require(msg.sender == owner, "Solo owner"); _; }
    modifier onlyAdmin() { require(msg.sender == admin, "Solo admin"); _; }
    modifier nonReentrant() {
        require(!locked, "Reentrancy guard");
        locked = true;
        _;
        locked = false;
    }

    constructor(address _admin, address _usdcToken) {
        owner = msg.sender;
        admin = _admin;
        usdcToken = _usdcToken;
    }

    // --- DEPÓSITOS (Actualizados para jUSDC) ---

    function depositarColateral(uint256 juntaId, uint256 amount) external nonReentrant {
        require(amount > 0, "Colateral nulo");
        // El contrato "jala" los jUSDC del usuario
        require(IERC20(usdcToken).transferFrom(msg.sender, address(this), amount), "Fallo transfer jUSDC");
        
        colateralOf[juntaId][msg.sender] += amount;
        totalColateralBloqueado += amount;
    }

    function depositarAporte(uint256 juntaId, uint256 amount) external nonReentrant {
        require(amount > 0, "Aporte nulo");
        require(IERC20(usdcToken).transferFrom(msg.sender, address(this), amount), "Fallo transfer jUSDC");
        
        fondoAportes[juntaId] += amount;
    }

    // --- LÓGICA DE COMPENSACIÓN (Calculada en Python) ---

    function compensarImpago(uint256 juntaId, address moroso, uint256 amount) 
        external onlyAdmin nonReentrant 
    {
        require(colateralOf[juntaId][moroso] >= amount, "Colateral insuficiente");
        
        colateralOf[juntaId][moroso] -= amount;
        totalColateralBloqueado -= amount;
        fondoAportes[juntaId] += amount;

        emit ImpagoCompensado(juntaId, moroso, amount);
    }

    function payWinner(uint256 juntaId, address payable ganador, uint256 amount, uint8 mes) 
        external onlyAdmin nonReentrant 
    {
        require(fondoAportes[juntaId] >= amount, "Pozo insuficiente");
        fondoAportes[juntaId] -= amount;

        // Se envía el monto calculado por Python en jUSDC
        require(IERC20(usdcToken).transfer(ganador, amount), "Fallo pago jUSDC");

        emit PagoGanador(juntaId, ganador, amount, mes);
    }

    // --- LIQUIDACIÓN FINAL ---

    function devolverColateral(uint256 juntaId, address payable participante, uint256 amount) 
        external onlyAdmin nonReentrant 
    {
        uint256 saldoRegistrado = colateralOf[juntaId][participante];
        
        if (amount >= saldoRegistrado) {
            totalColateralBloqueado -= saldoRegistrado;
            colateralOf[juntaId][participante] = 0;
        } else {
            totalColateralBloqueado -= amount;
            colateralOf[juntaId][participante] -= amount;
        }

        require(IERC20(usdcToken).transfer(participante, amount), "Fallo devolucion jUSDC");
        emit ColateralDevuelto(juntaId, participante, amount);
    }

    // --- GESTIÓN DE GANANCIAS ---

    function withdrawFees() external onlyOwner nonReentrant {
        uint256 totalBalance = IERC20(usdcToken).balanceOf(address(this));
        require(totalBalance > totalColateralBloqueado, "No hay excedentes");
        
        uint256 excedente = totalBalance - totalColateralBloqueado;
        require(IERC20(usdcToken).transfer(owner, excedente), "Fallo retiro jUSDC");
        
        emit ExcedenteRetirado(owner, excedente);
    }

    // Emergencia: Retira jUSDC del contrato
    function emergencyWithdraw() external onlyOwner nonReentrant {
        uint256 fullBalance = IERC20(usdcToken).balanceOf(address(this));
        require(IERC20(usdcToken).transfer(owner, fullBalance), "Fallo retiro total");
    }
}